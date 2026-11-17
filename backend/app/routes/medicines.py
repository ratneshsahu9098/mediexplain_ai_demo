"""Medicine search, photo identification and label verification routes."""

from __future__ import annotations

import json
import logging
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.config import settings
from app.core.deps import get_current_user
from app.database import get_db
from app.models import Medicine, User
from app.models.user import utcnow
from app.schemas.medicine import (
    MEDICINE_DISCLAIMER,
    MedicineAliasOut,
    MedicineDetail,
    MedicineExplainResponse,
    MedicineExplanationOut,
    MedicineExternalOut,
    MedicineMatchOut,
    MedicineScanCandidate,
    MedicineScanResponse,
    MedicineSearchResponse,
    MedicineSourceRef,
    MedicineSummary,
    MedicineVerificationOut,
)
from app.utils.files import validate_upload
from services import ocr_engine
from services.ai.llm_provider import get_provider
from services.errors import ProcessingError
from services.medicines import explain, external, search

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/medicines", tags=["medicines"])

MAX_OCR_TEXT = 4000


def _brand_names(medicine: Medicine) -> list[str]:
    return [alias.alias for alias in medicine.aliases if alias.kind == "brand"]


def _summary(medicine: Medicine) -> dict:
    return {
        "id": medicine.id,
        "slug": medicine.slug,
        "generic_name": medicine.generic_name,
        "brand_names": _brand_names(medicine),
        "strengths": list(medicine.strengths or []),
        "forms": list(medicine.forms or []),
        "verified": medicine.verified,
        "source_name": medicine.source_name,
        "region": medicine.region,
    }


def _load(db: Session, medicine_id: int) -> Medicine:
    medicine = db.scalar(
        select(Medicine)
        .where(Medicine.id == medicine_id)
        .options(selectinload(Medicine.aliases))
    )
    if medicine is None:
        raise HTTPException(status_code=404, detail="Medicine not found.")
    return medicine


def _external(medicine: Medicine) -> Optional[MedicineExternalOut]:
    if not medicine.external_summary:
        return None
    try:
        payload = json.loads(medicine.external_summary)
    except (TypeError, ValueError):
        return None
    if not isinstance(payload, dict):
        return None
    related = payload.get("related_names")
    return MedicineExternalOut(
        indications=str(payload.get("indications") or ""),
        warnings=str(payload.get("warnings") or ""),
        adverse_reactions=str(payload.get("adverse_reactions") or ""),
        related_names=[str(item) for item in related] if isinstance(related, list) else [],
        label_id=str(payload.get("label_id") or ""),
        effective_time=str(payload.get("effective_time") or ""),
    )


def _detail(
    medicine: Medicine,
    verification: Optional[MedicineVerificationOut] = None,
) -> MedicineDetail:
    return MedicineDetail(
        **_summary(medicine),
        uses=medicine.uses,
        precautions=medicine.precautions,
        side_effects=medicine.side_effects,
        prescription_notes=medicine.prescription_notes,
        aliases=[
            MedicineAliasOut(alias=alias.alias, kind=alias.kind)
            for alias in medicine.aliases
        ],
        source_url=medicine.source_url,
        external_source=medicine.external_source,
        external_url=medicine.external_url,
        external_fetched_at=medicine.external_fetched_at,
        external=_external(medicine),
        verification=verification,
        disclaimer=MEDICINE_DISCLAIMER,
    )


@router.get("/search", response_model=MedicineSearchResponse)
def search_medicines(
    q: str = Query(min_length=1, max_length=120),
    limit: int = Query(default=10, ge=1, le=25),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MedicineSearchResponse:
    """Rank medicines by brand or generic name. Fully offline and deterministic."""
    matches = search.search_medicines(db, q, limit=limit)
    results = [
        MedicineMatchOut(
            **_summary(match.medicine),
            confidence=match.confidence,
            match_type=match.match_type,
            matched_text=match.matched_text,
        )
        for match in matches
    ]
    return MedicineSearchResponse(
        query=q,
        total=len(results),
        results=results,
        disclaimer=MEDICINE_DISCLAIMER,
    )


@router.get("", response_model=MedicineSearchResponse)
def list_medicines(
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MedicineSearchResponse:
    medicines = (
        db.execute(
            select(Medicine)
            .options(selectinload(Medicine.aliases))
            .order_by(Medicine.generic_name)
            .limit(limit)
        )
        .scalars()
        .all()
    )
    results = [
        MedicineMatchOut(
            **_summary(medicine),
            confidence=1.0,
            match_type="browse",
            matched_text=medicine.generic_name,
        )
        for medicine in medicines
    ]
    return MedicineSearchResponse(
        query="",
        total=len(results),
        results=results,
        disclaimer=MEDICINE_DISCLAIMER,
    )


@router.post("/scan", response_model=MedicineScanResponse)
async def scan_medicine_photo(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MedicineScanResponse:
    """OCR a photo of medicine packaging and return ranked candidate medicines."""
    data = await file.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds the {settings.max_upload_mb} MB limit.",
        )
    extension, _ = validate_upload(file.filename, data)
    if extension == ".pdf":
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Upload a photo of the medicine packaging (JPG or PNG), not a PDF.",
        )

    try:
        text, confidence = ocr_engine.image_bytes_to_text_and_confidence(data)
    except ProcessingError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - malformed image, OCR failure
        logger.info("Medicine photo OCR failed: %s", exc)
        raise HTTPException(
            status_code=422,
            detail="This image could not be read. Try a sharper, well-lit photo of the label.",
        ) from exc

    matches = search.scan_ocr_text(db, text)
    candidates = [
        MedicineScanCandidate(
            **_summary(match.medicine),
            confidence=match.confidence,
            matched_text=match.matched_text,
            detected_strength=match.detected_strength,
        )
        for match in matches
    ]
    warning = None
    if not candidates:
        warning = (
            "No medicine in the reference set was recognised. Type the name instead, "
            "or check the spelling on the packet."
        )
    elif candidates[0].confidence < 0.7:
        warning = (
            "The text was hard to read, so these matches are uncertain. Confirm the "
            "medicine name on the packet before relying on this result."
        )

    return MedicineScanResponse(
        ocr_text=text.strip()[:MAX_OCR_TEXT],
        ocr_confidence=round(confidence, 1),
        candidates=candidates,
        warning=warning,
        disclaimer=MEDICINE_DISCLAIMER,
    )


@router.get("/{medicine_id}", response_model=MedicineDetail)
def get_medicine(
    medicine_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MedicineDetail:
    return _detail(_load(db, medicine_id))


@router.post("/{medicine_id}/verify", response_model=MedicineDetail)
def verify_medicine(
    medicine_id: int,
    force: bool = Query(default=False),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MedicineDetail:
    """Confirm the summary against openFDA + RxNorm (cached in the database)."""
    medicine = _load(db, medicine_id)

    if medicine.external_fetched_at and not force:
        return _detail(
            medicine,
            MedicineVerificationOut(
                status=external.STATUS_CACHED,
                message=f"Previously verified on {medicine.external_fetched_at:%d %b %Y}.",
            ),
        )

    result = external.verify_medicine(medicine)
    if result.status == external.STATUS_VERIFIED:
        medicine.verified = True
        medicine.external_source = result.source_name
        medicine.external_url = result.source_url
        medicine.external_summary = json.dumps(result.summary, ensure_ascii=False)
        medicine.external_fetched_at = utcnow()
        db.commit()
        db.refresh(medicine)
        return _detail(
            medicine,
            MedicineVerificationOut(status=result.status, message=result.message),
        )

    return _detail(
        medicine,
        MedicineVerificationOut(status=result.status, message=result.message),
    )


@router.post("/{medicine_id}/explain", response_model=MedicineExplainResponse)
def explain_medicine(
    medicine_id: int,
    language: str = Query(default="en"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> MedicineExplainResponse:
    """Explain the stored reference information with the configured LLM.

    Grounded only in the catalogue row, so the model cannot add uses or effects
    that were never verified. Falls back to a template when AI is unavailable.
    """
    language = language.lower()
    if language not in explain.LANGUAGES:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported language. Use one of: {', '.join(explain.LANGUAGES)}.",
        )

    medicine = _load(db, medicine_id)
    generated = explain.explain_medicine(medicine, language, get_provider())

    sources = [
        MedicineSourceRef(
            name=medicine.source_name or "MediExplain curated summary",
            url=medicine.source_url,
            kind="curated",
        )
    ]
    if medicine.external_url:
        sources.append(
            MedicineSourceRef(
                name=medicine.external_source or "openFDA drug label",
                url=medicine.external_url,
                kind="label",
            )
        )

    return MedicineExplainResponse(
        medicine=MedicineSummary(**_summary(medicine)),
        explanation=MedicineExplanationOut(
            medicine_id=medicine.id,
            generic_name=medicine.generic_name,
            language=language,
            text=generated.text,
            model=generated.model,
            source=generated.source,
            sources=sources,
            disclaimer=MEDICINE_DISCLAIMER,
        ),
    )
