"""RAG endpoints: index a report or medicine, then answer from retrieved evidence."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.config import settings

from app.core.deps import get_current_user
from app.database import get_db
from app.models import Medicine, Report, User
from app.schemas.rag import (
    RagChatRequest,
    RagChatResponse,
    RagIndexResponse,
    RagSource,
)
from services import rag_service
from services.ai.llm_provider import get_provider
from services.rag_chat import RAG_LANGUAGES, generate_answer, is_unsafe_question, refusal

logger = logging.getLogger(__name__)

def require_rag_enabled() -> None:
    if not settings.rag_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "The retrieval service is disabled. Set RAG_ENABLED=true in "
                "backend/.env to use the RAG chatbot."
            ),
        )


router = APIRouter(
    prefix="/api/v1/rag",
    tags=["rag"],
    dependencies=[Depends(require_rag_enabled)],
)


def _load_report(db: Session, user_id: int, report_id: int) -> Report:
    report = db.scalar(
        select(Report)
        .where(Report.id == report_id, Report.user_id == user_id)
        .options(selectinload(Report.results))
    )
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Report not found."
        )
    return report


def _load_medicine(db: Session, medicine_id: int) -> Medicine:
    medicine = db.get(Medicine, medicine_id)
    if medicine is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Medicine not found."
        )
    return medicine


def _check_language(language: str) -> str:
    language = language.strip().lower()
    if language not in RAG_LANGUAGES:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported language. Use one of: {', '.join(RAG_LANGUAGES)}.",
        )
    return language


def _unavailable(exc: Exception) -> HTTPException:
    logger.warning("RAG unavailable: %s", exc)
    return HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail=(
            "The retrieval service is not available. Start Qdrant with "
            "`docker compose up -d qdrant`, then try again. On the first run, "
            "allow the embedding model to finish downloading."
        ),
    )


@router.post("/index-report/{report_id}", response_model=RagIndexResponse)
def index_report(
    report_id: int,
    force: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> RagIndexResponse:
    report = _load_report(db, current_user.id, report_id)
    if report.status != "completed":
        raise HTTPException(
            status_code=400, detail="Only completed reports can be indexed."
        )
    if not report.results:
        raise HTTPException(status_code=400, detail="This report has no extracted results.")

    try:
        result = rag_service.index_report(report, force=force)
    except rag_service.RagUnavailableError as exc:
        raise _unavailable(exc) from exc

    return RagIndexResponse(
        id=report.id,
        kind="report",
        collection=result.collection,
        chunks=result.chunks,
        skipped=result.skipped,
        message=result.message,
    )


@router.post("/index-medicine/{medicine_id}", response_model=RagIndexResponse)
def index_medicine(
    medicine_id: int,
    force: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> RagIndexResponse:
    medicine = _load_medicine(db, medicine_id)
    try:
        result = rag_service.index_medicine(medicine, force=force)
    except rag_service.RagUnavailableError as exc:
        raise _unavailable(exc) from exc

    return RagIndexResponse(
        id=medicine.id,
        kind="medicine",
        collection=result.collection,
        chunks=result.chunks,
        skipped=result.skipped,
        message=result.message,
    )


@router.post("/chat", response_model=RagChatResponse)
def rag_chat(
    payload: RagChatRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> RagChatResponse:
    language = _check_language(payload.language)

    report = None
    medicine = None
    if payload.report_id is not None:
        report = _load_report(db, current_user.id, payload.report_id)
        if report.status != "completed" or not report.results:
            raise HTTPException(
                status_code=400,
                detail="Only a completed report with extracted results can be discussed.",
            )
    if payload.medicine_id is not None:
        medicine = _load_medicine(db, payload.medicine_id)

    provider = get_provider()

    # Safety is enforced before retrieval or generation.
    if is_unsafe_question(payload.message):
        answer = refusal(language)
        return RagChatResponse(
            language=language,
            answer=answer.text,
            provider="template",
            model="template",
            sources=[],
            used_report_id=report.id if report else None,
            used_medicine_id=medicine.id if medicine else None,
        )

    try:
        if report is not None:
            rag_service.index_report(report)
        if medicine is not None:
            rag_service.index_medicine(medicine)
        chunks = rag_service.retrieve(
            payload.message,
            user_id=current_user.id,
            report_id=report.id if report else None,
            medicine_id=medicine.id if medicine else None,
        )
    except rag_service.RagUnavailableError as exc:
        raise _unavailable(exc) from exc

    answer = generate_answer(
        payload.message,
        chunks,
        language,
        provider,
        history=[(turn.role, turn.content) for turn in payload.history],
    )

    sources = [
        RagSource(
            ref=chunk.ref,
            kind=chunk.kind,
            title=chunk.title,
            snippet=chunk.text[:600],
            page=chunk.page,
            score=round(chunk.score, 4),
            report_id=chunk.payload.get("report_id"),
            medicine_id=chunk.payload.get("medicine_id"),
            url=chunk.payload.get("external_url")
            or chunk.payload.get("source_url")
            or "",
        )
        for chunk in chunks
    ]

    return RagChatResponse(
        language=language,
        answer=answer.text,
        provider=answer.source,
        model=answer.model,
        sources=sources,
        used_report_id=report.id if report else None,
        used_medicine_id=medicine.id if medicine else None,
    )
