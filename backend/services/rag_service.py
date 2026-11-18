"""RAG indexing and retrieval over Qdrant.

Two collections keep the knowledge bases separate:

* ``medical_reports`` - private, per-user extracted report results. Every point
  carries ``user_id`` and retrieval always filters on it, so one user's report
  can never surface in another user's answer.
* ``verified_medicines`` - the shared medicine reference catalogue.

Chunks are small, self-contained text blocks so a retrieved result can be cited
with its page and a medicine fact can be cited with its source. Embeddings are
generated locally with Sentence Transformers; no report text leaves the machine.
"""

from __future__ import annotations

import hashlib
import json
import logging
import threading
import uuid
from dataclasses import dataclass, field
from typing import Iterable, Optional, Sequence

from app.config import settings
from app.models import Medicine, Report, TestResult

logger = logging.getLogger(__name__)

_UUID_NAMESPACE = uuid.UUID("6f9619ff-8b86-d011-b42d-00c04fc964ff")

_MODEL_LOCK = threading.Lock()
_MODEL = None
_CLIENT_LOCK = threading.Lock()
_CLIENT = None
_READY: set[str] = set()


class RagUnavailableError(RuntimeError):
    """Raised when Qdrant or the embedding model cannot be used."""


@dataclass
class Chunk:
    point_id: str
    text: str
    payload: dict


@dataclass
class IndexResult:
    collection: str
    chunks: int
    skipped: bool
    message: str


@dataclass
class RetrievedChunk:
    ref: str
    kind: str
    text: str
    score: float
    payload: dict = field(default_factory=dict)

    @property
    def title(self) -> str:
        if self.kind == "medicine":
            return self.payload.get("generic_name") or "Medicine reference"
        return self.payload.get("test_name") or self.payload.get("filename") or "Report"

    @property
    def page(self) -> Optional[int]:
        page = self.payload.get("page")
        return int(page) if page is not None else None


def _point_id(name: str) -> str:
    return str(uuid.uuid5(_UUID_NAMESPACE, name))


# ---------------------------------------------------------------------------
# Lazy clients
# ---------------------------------------------------------------------------


def _client():
    global _CLIENT
    if _CLIENT is not None:
        return _CLIENT
    with _CLIENT_LOCK:
        if _CLIENT is None:
            try:
                from qdrant_client import QdrantClient
            except ImportError as exc:  # pragma: no cover - dependency guard
                raise RagUnavailableError(
                    "qdrant-client is not installed. Run pip install -r requirements.txt."
                ) from exc
            try:
                _CLIENT = QdrantClient(
                    url=settings.qdrant_url,
                    api_key=settings.qdrant_api_key or None,
                    timeout=10,
                )
            except Exception as exc:  # noqa: BLE001
                raise RagUnavailableError(
                    f"Qdrant is not reachable at {settings.qdrant_url}."
                ) from exc
    return _CLIENT


def _embedder():
    global _MODEL
    if _MODEL is not None:
        return _MODEL
    with _MODEL_LOCK:
        if _MODEL is None:
            try:
                from sentence_transformers import SentenceTransformer
            except ImportError as exc:  # pragma: no cover - dependency guard
                raise RagUnavailableError(
                    "sentence-transformers is not installed. Run pip install -r requirements.txt."
                ) from exc
            try:
                _MODEL = SentenceTransformer(
                    settings.rag_embedding_model,
                    device=settings.rag_embedding_device,
                )
            except Exception as exc:  # noqa: BLE001
                raise RagUnavailableError(
                    "The embedding model could not be loaded. The first run needs "
                    "internet access to download it."
                ) from exc
            logger.info(
                "Loaded embedding model %s (%s dimensions)",
                settings.rag_embedding_model,
                _MODEL.get_sentence_embedding_dimension(),
            )
    return _MODEL


def _embed(texts: Sequence[str]) -> list[list[float]]:
    if not texts:
        return []
    try:
        vectors = _embedder().encode(
            list(texts),
            normalize_embeddings=True,
            batch_size=settings.rag_index_batch_size,
        )
    except RagUnavailableError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise RagUnavailableError("The embedding model failed to encode text.") from exc
    return [vector.tolist() for vector in vectors]


def _ensure_collection(collection_name: str, dimension: int) -> None:
    client = _client()
    key = f"{collection_name}:{dimension}"
    if key in _READY:
        return
    try:
        from qdrant_client import models

        if not client.collection_exists(collection_name):
            client.create_collection(
                collection_name=collection_name,
                vectors_config=models.VectorParams(
                    size=dimension,
                    distance=models.Distance.COSINE,
                ),
            )
    except Exception as exc:  # noqa: BLE001
        raise RagUnavailableError(
            f"Qdrant collection {collection_name} could not be prepared."
        ) from exc
    _READY.add(key)


def ensure_ready() -> None:
    """Load the model and create both collections if needed."""
    dimension = _embedder().get_sentence_embedding_dimension()
    _ensure_collection(settings.rag_reports_collection, dimension)
    _ensure_collection(settings.rag_medicines_collection, dimension)


def is_available() -> bool:
    try:
        _client().get_collections()
        return True
    except Exception:  # noqa: BLE001
        return False


# ---------------------------------------------------------------------------
# Chunking
# ---------------------------------------------------------------------------


def chunk_text(text: str, max_chars: int = 700, overlap: int = 100) -> list[str]:
    """Split text into overlapping chunks, preferring line boundaries."""
    cleaned = (text or "").strip()
    if not cleaned:
        return []
    if len(cleaned) <= max_chars:
        return [cleaned]

    chunks: list[str] = []
    start = 0
    length = len(cleaned)
    while start < length:
        end = min(start + max_chars, length)
        if end < length:
            # Try to end on a newline or sentence boundary.
            window = cleaned[start:end]
            for marker in ("\n\n", "\n", ". ", "। "):
                position = window.rfind(marker)
                if position > max_chars * 0.5:
                    end = start + position + len(marker)
                    break
        chunk = cleaned[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= length:
            break
        start = max(end - overlap, start + 1)
    return chunks


def _value_text(result: TestResult) -> str:
    value = result.value_text or (f"{result.value:g}" if result.value is not None else "")
    return f"{value} {result.unit}".strip() if value else "not reported"


def _range_text(result: TestResult) -> str:
    if result.range_text:
        unit = result.range_unit or result.unit
        return f"{result.range_text}{f' {unit}' if unit else ''}"
    return "not printed on the report"


def _report_line(report: Report) -> str:
    when = report.created_at.strftime("%Y-%m-%d") if report.created_at else "unknown date"
    return f"{report.original_filename} ({report.report_type}, {when})"


def report_chunks(report: Report) -> list[Chunk]:
    """One chunk per extracted result plus a small report summary chunk."""
    chunks: list[Chunk] = []
    summary = (
        f"Report: {_report_line(report)}\n"
        f"Tests: {', '.join(result.test_name for result in report.results)}\n"
        f"Pages: {report.page_count}"
    )
    chunks.append(
        Chunk(
            point_id=_point_id(f"report:{report.id}:summary"),
            text=summary,
            payload={
                "kind": "report",
                "user_id": report.user_id,
                "report_id": report.id,
                "result_id": None,
                "test_name": "Report summary",
                "page": None,
                "filename": report.original_filename,
                "report_type": report.report_type,
                "created_at": report.created_at.isoformat() if report.created_at else "",
            },
        )
    )

    for result in report.results:
        body = (
            f"Report: {_report_line(report)}\n"
            f"Result: {result.test_name}"
            f"{f' (canonical: {result.canonical_name})' if result.canonical_name else ''}\n"
            f"Value: {_value_text(result)}\n"
            f"Reference range: {_range_text(result)}\n"
            f"Status: {result.status}\n"
            f"Page: {result.source_page}"
        )
        if result.notes:
            body += f"\nNote: {result.notes}"
        if result.manually_corrected:
            body += "\nNote: this value was manually corrected by the user."

        for index, text in enumerate(chunk_text(body, max_chars=900, overlap=80)):
            chunks.append(
                Chunk(
                    point_id=_point_id(
                        f"report:{report.id}:result:{result.id}:{index}"
                    ),
                    text=text,
                    payload={
                        "kind": "report",
                        "user_id": report.user_id,
                        "report_id": report.id,
                        "result_id": result.id,
                        "test_name": result.test_name,
                        "page": result.source_page,
                        "filename": report.original_filename,
                        "status": result.status,
                        "value": _value_text(result),
                        "reference_range": _range_text(result),
                        "created_at": report.created_at.isoformat()
                        if report.created_at
                        else "",
                    },
                )
            )
    return chunks


def _external_fields(medicine: Medicine) -> dict:
    if not medicine.external_summary:
        return {}
    try:
        data = json.loads(medicine.external_summary)
    except (ValueError, TypeError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {
        key: data.get(key)
        for key in ("indications", "warnings", "adverse_reactions")
        if isinstance(data.get(key), str) and data.get(key).strip()
    }


def medicine_chunks(medicine: Medicine) -> list[Chunk]:
    """Split each catalogue field into citable chunks."""
    brands = [alias.alias for alias in medicine.aliases if alias.kind == "brand"]
    source = medicine.source_name or "MediExplain curated summary"
    external = _external_fields(medicine)
    if medicine.verified and medicine.external_source:
        source = f"{source}; verified against {medicine.external_source}"

    header = (
        f"Medicine: {medicine.generic_name}\n"
        f"Brand names: {', '.join(brands) or 'none listed'}\n"
        f"Strengths: {', '.join(medicine.strengths or []) or 'not listed'}\n"
        f"Forms: {', '.join(medicine.forms or []) or 'not listed'}\n"
        f"Region: {medicine.region}\n"
        f"Verification: {'verified drug-label record' if medicine.verified else 'curated summary, not label-confirmed'}\n"
        f"Source: {source}"
    )
    sections = [("overview", header)]
    sections.extend(
        [
            ("uses", medicine.uses),
            ("precautions", medicine.precautions),
            ("side_effects", medicine.side_effects),
            ("prescription_reading", medicine.prescription_notes),
        ]
    )
    sections.extend((key, value) for key, value in external.items())

    chunks: list[Chunk] = []
    for section, value in sections:
        for index, text in enumerate(chunk_text(value, max_chars=600, overlap=80)):
            chunks.append(
                Chunk(
                    point_id=_point_id(
                        f"medicine:{medicine.id}:{section}:{index}"
                    ),
                    text=f"Medicine: {medicine.generic_name} — {section}\n{text}",
                    payload={
                        "kind": "medicine",
                        "medicine_id": medicine.id,
                        "generic_name": medicine.generic_name,
                        "section": section,
                        "verified": medicine.verified,
                        "source_name": medicine.source_name,
                        "source_url": medicine.source_url,
                        "external_url": medicine.external_url or "",
                        "region": medicine.region,
                    },
                )
            )
    return chunks


# ---------------------------------------------------------------------------
# Filters and indexing
# ---------------------------------------------------------------------------


def build_report_filter(user_id: int, report_id: Optional[int] = None):
    from qdrant_client import models

    must = [
        models.FieldCondition(key="kind", match=models.MatchValue(value="report")),
        models.FieldCondition(key="user_id", match=models.MatchValue(value=user_id)),
    ]
    if report_id is not None:
        must.append(
            models.FieldCondition(
                key="report_id", match=models.MatchValue(value=report_id)
            )
        )
    return models.Filter(must=must)


def build_medicine_filter(medicine_id: Optional[int] = None):
    from qdrant_client import models

    must = [
        models.FieldCondition(key="kind", match=models.MatchValue(value="medicine"))
    ]
    if medicine_id is not None:
        must.append(
            models.FieldCondition(
                key="medicine_id", match=models.MatchValue(value=medicine_id)
            )
        )
    return models.Filter(must=must)


def _content_hash(chunks: Iterable[Chunk]) -> str:
    digest = hashlib.sha256()
    for chunk in chunks:
        digest.update(chunk.text.encode("utf-8"))
        digest.update(b"\x00")
    return digest.hexdigest()


def _stored_hash(collection_name: str, scroll_filter) -> Optional[str]:
    points, _ = _client().scroll(
        collection_name=collection_name,
        scroll_filter=scroll_filter,
        limit=1,
        with_payload=True,
        with_vectors=False,
    )
    if not points:
        return None
    return (points[0].payload or {}).get("content_hash")


def _replace(
    collection_name: str,
    chunks: Sequence[Chunk],
    scroll_filter,
) -> int:
    from qdrant_client import models

    if not chunks:
        return 0
    ensure_ready()
    client = _client()
    content_hash = _content_hash(chunks)
    vectors = _embed([chunk.text for chunk in chunks])
    points = []
    for chunk, vector in zip(chunks, vectors):
        payload = dict(chunk.payload)
        payload["content_hash"] = content_hash
        payload["text"] = chunk.text
        points.append(
            models.PointStruct(id=chunk.point_id, vector=vector, payload=payload)
        )
    try:
        client.delete(
            collection_name=collection_name,
            points_selector=models.FilterSelector(filter=scroll_filter),
            wait=True,
        )
        client.upsert(collection_name=collection_name, points=points, wait=True)
    except Exception as exc:  # noqa: BLE001
        raise RagUnavailableError(
            f"Qdrant could not write to {collection_name}."
        ) from exc
    return len(points)


def index_report(report: Report, force: bool = False) -> IndexResult:
    collection = settings.rag_reports_collection
    chunks = report_chunks(report)
    if not chunks:
        return IndexResult(collection, 0, False, "The report has no extractable chunks.")
    ensure_ready()
    flt = build_report_filter(report.user_id, report.id)
    if not force and _stored_hash(collection, flt) == _content_hash(chunks):
        return IndexResult(collection, 0, True, "Report already indexed.")
    written = _replace(collection, chunks, flt)
    return IndexResult(collection, written, False, "Report indexed.")


def index_medicine(medicine: Medicine, force: bool = False) -> IndexResult:
    collection = settings.rag_medicines_collection
    chunks = medicine_chunks(medicine)
    if not chunks:
        return IndexResult(collection, 0, False, "The medicine has no reference text.")
    ensure_ready()
    flt = build_medicine_filter(medicine.id)
    if not force and _stored_hash(collection, flt) == _content_hash(chunks):
        return IndexResult(collection, 0, True, "Medicine already indexed.")
    written = _replace(collection, chunks, flt)
    return IndexResult(collection, written, False, "Medicine indexed.")


# ---------------------------------------------------------------------------
# Retrieval
# ---------------------------------------------------------------------------


def _search(
    collection_name: str,
    vector: list[float],
    scroll_filter,
    kind: str,
    limit: int,
) -> list[RetrievedChunk]:
    try:
        response = _client().query_points(
            collection_name=collection_name,
            query=vector,
            query_filter=scroll_filter,
            limit=limit,
            with_payload=True,
            with_vectors=False,
        )
    except Exception as exc:  # noqa: BLE001
        raise RagUnavailableError(
            f"Qdrant could not search {collection_name}."
        ) from exc

    results: list[RetrievedChunk] = []
    for point in response.points:
        payload = point.payload or {}
        score = float(point.score or 0.0)
        results.append(
            RetrievedChunk(
                ref="",
                kind=kind,
                text=payload.get("text", ""),
                score=score,
                payload=payload,
            )
        )
    return results


def retrieve(
    query: str,
    user_id: int,
    report_id: Optional[int] = None,
    medicine_id: Optional[int] = None,
    limit: Optional[int] = None,
) -> list[RetrievedChunk]:
    """Search the selected sources, applying the user filter to report data."""
    if report_id is None and medicine_id is None:
        return []
    ensure_ready()
    vector = _embed([query])[0]
    top_k = limit or settings.rag_top_k
    found: list[RetrievedChunk] = []

    if report_id is not None:
        found.extend(
            _search(
                settings.rag_reports_collection,
                vector,
                build_report_filter(user_id, report_id),
                "report",
                top_k,
            )
        )
    if medicine_id is not None:
        found.extend(
            _search(
                settings.rag_medicines_collection,
                vector,
                build_medicine_filter(medicine_id),
                "medicine",
                top_k,
            )
        )

    found = [chunk for chunk in found if chunk.score >= settings.rag_min_score]
    found.sort(key=lambda chunk: chunk.score, reverse=True)
    found = found[:top_k]

    counters = {"report": 0, "medicine": 0}
    for chunk in found:
        counters[chunk.kind] += 1
        prefix = "R" if chunk.kind == "report" else "M"
        chunk.ref = f"{prefix}{counters[chunk.kind]}"
    return found
