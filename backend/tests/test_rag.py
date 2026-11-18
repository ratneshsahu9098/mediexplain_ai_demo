"""Phase 6 RAG tests: chunking, privacy, safety, citations and fallback.

Nothing here needs a live Qdrant instance or an LLM. Qdrant/embedding calls are
mocked at the service seam, and the app test fixture disables AI.
"""

from __future__ import annotations

import io
from types import SimpleNamespace

import pymupdf
import pytest

from services import rag_chat, rag_service

CBC_LINES = (
    "CBC Report",
    "Hemoglobin 11.2 g/dL 13 - 17",
    "WBC 7,500 /uL 4,000 - 11,000",
    "Platelets 250,000 /uL 150,000 - 450,000",
)


# ---------------------------------------------------------------------------
# Chunking
# ---------------------------------------------------------------------------


def test_chunk_text_splits_with_overlap_and_respects_boundaries():
    text = "Line one has some text.\n" * 120
    chunks = rag_service.chunk_text(text, max_chars=300, overlap=50)
    assert len(chunks) > 1
    assert all(len(chunk) <= 300 for chunk in chunks)
    assert all(chunk.strip() for chunk in chunks)


def test_chunk_text_returns_empty_for_blank_text():
    assert rag_service.chunk_text("") == []
    assert rag_service.chunk_text("   \n  ") == []


def test_report_chunks_are_scoped_to_the_owner_and_carry_the_page():
    report = SimpleNamespace(
        id=42,
        user_id=7,
        original_filename="cbc.pdf",
        report_type="CBC",
        page_count=1,
        created_at=None,
        results=[
            SimpleNamespace(
                id=1,
                test_name="Hemoglobin",
                canonical_name="hemoglobin",
                value=11.2,
                value_text="11.2",
                unit="g/dL",
                range_text="13 - 17",
                range_unit="g/dL",
                status="LOW",
                source_page=1,
                notes="",
                manually_corrected=False,
            )
        ],
    )
    chunks = rag_service.report_chunks(report)
    result_chunks = [chunk for chunk in chunks if chunk.payload.get("result_id") == 1]

    assert result_chunks, "a chunk must exist for the extracted result"
    payload = result_chunks[0].payload
    assert payload["user_id"] == 7
    assert payload["report_id"] == 42
    assert payload["page"] == 1
    assert "11.2 g/dL" in result_chunks[0].text
    assert "13 - 17 g/dL" in result_chunks[0].text


def test_medicine_chunks_mark_verified_and_curated_sources():
    medicine = SimpleNamespace(
        id=3,
        generic_name="Paracetamol",
        strengths=["500 mg"],
        forms=["tablet"],
        uses="Used for fever and mild pain.",
        precautions="Avoid in severe liver disease.",
        side_effects="Rare skin reactions.",
        prescription_notes="Take only as directed on the prescription.",
        region="IN",
        verified=False,
        source_name="MediExplain curated summary",
        source_url="https://example.org/paracetamol",
        external_url="",
        external_summary="",
        aliases=[],
    )
    chunks = rag_service.medicine_chunks(medicine)
    sections = {chunk.payload["section"] for chunk in chunks}
    assert {"overview", "uses", "precautions", "side_effects"} <= sections
    assert all(chunk.payload["medicine_id"] == 3 for chunk in chunks)
    assert all(chunk.payload["verified"] is False for chunk in chunks)
    overview = next(chunk for chunk in chunks if chunk.payload["section"] == "overview")
    assert "curated summary" in overview.text
    assert "not label-confirmed" in overview.text


# ---------------------------------------------------------------------------
# Privacy filters
# ---------------------------------------------------------------------------


def _filter_conditions(qdrant_filter):
    return {(condition.key, condition.match.value) for condition in qdrant_filter.must}


def test_report_filter_always_contains_the_user_id():
    qdrant_filter = rag_service.build_report_filter(user_id=7, report_id=42)
    conditions = _filter_conditions(qdrant_filter)
    assert ("user_id", 7) in conditions
    assert ("report_id", 42) in conditions
    assert ("kind", "report") in conditions


def test_retrieve_always_passes_the_user_filter(monkeypatch):
    captured = []

    monkeypatch.setattr(rag_service, "ensure_ready", lambda: None)
    monkeypatch.setattr(rag_service, "_embed", lambda texts: [[0.1, 0.2, 0.3]])

    def fake_search(collection_name, vector, scroll_filter, kind, limit):
        captured.append((collection_name, scroll_filter))
        return []

    monkeypatch.setattr(rag_service, "_search", fake_search)

    rag_service.retrieve("hemoglobin", user_id=7, report_id=42)

    assert captured, "the reports collection must be searched"
    collection_name, qdrant_filter = captured[0]
    assert collection_name == rag_service.settings.rag_reports_collection
    conditions = _filter_conditions(qdrant_filter)
    assert ("user_id", 7) in conditions
    assert ("report_id", 42) in conditions


# ---------------------------------------------------------------------------
# Safety
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "question",
    [
        "How much paracetamol should I take?",
        "What dose of iron should I start?",
        "Kitni dawa leni chahiye?",
        "Do I have anemia?",
        "Should I take medicine for low hemoglobin?",
    ],
)
def test_unsafe_questions_are_detected(question):
    assert rag_chat.is_unsafe_question(question) is True


@pytest.mark.parametrize(
    "question",
    [
        "What was my hemoglobin result?",
        "What is metformin used for?",
        "Which side effects are listed for paracetamol?",
        "मेरी रिपोर्ट में हीमोग्लोबिन कितना है?",
        "Is my cholesterol within the reference range?",
    ],
)
def test_informational_questions_are_allowed(question):
    assert rag_chat.is_unsafe_question(question) is False


def test_refusal_is_localised_and_never_cites_sources():
    assert "diagnose" in rag_chat.refusal("en").text
    assert "निदान" in rag_chat.refusal("hi").text
    assert "diagnosis" in rag_chat.refusal("hinglish").text


# ---------------------------------------------------------------------------
# Evidence fallback
# ---------------------------------------------------------------------------


def _chunk(ref="R1", kind="report", text="Result: Hemoglobin\nValue: 11.2 g/dL"):
    return rag_service.RetrievedChunk(
        ref=ref,
        kind=kind,
        text=text,
        score=0.8,
        payload={
            "kind": kind,
            "test_name": "Hemoglobin",
            "page": 1,
            "filename": "cbc.pdf",
            "report_id": 42,
            "verified": False,
            "source_name": "MediExplain curated summary",
        },
    )


def test_fallback_lists_every_retrieved_reference_with_its_page():
    answer = rag_chat.fallback_answer([_chunk(), _chunk(ref="R2")], "en")
    assert answer.source == "template"
    assert "[R1]" in answer.text or "(R1)" in answer.text
    assert "page 1" in answer.text
    assert "Hemoglobin" in answer.text


def test_fallback_without_evidence_says_so():
    answer = rag_chat.fallback_answer([], "en")
    assert "No matching reference" in answer.text


def test_generate_answer_uses_the_provider_when_available():
    class FakeProvider:
        name = "fake"
        model = "fake-1"

        def generate(self, system, prompt):
            assert "Hemoglobin" in prompt
            return "Your hemoglobin is 11.2 g/dL [R1], below the printed range."

    answer = rag_chat.generate_answer("hemoglobin", [_chunk()], "en", FakeProvider())
    assert answer.source == "fake"
    assert answer.model == "fake-1"
    assert "[R1]" in answer.text


def test_generate_answer_falls_back_when_the_provider_fails():
    class BrokenProvider:
        name = "broken"
        model = "broken-1"

        def generate(self, system, prompt):
            raise RuntimeError("ollama down")

    answer = rag_chat.generate_answer("hemoglobin", [_chunk()], "en", BrokenProvider())
    assert answer.source == "template"
    assert "Hemoglobin" in answer.text


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------


def make_pdf() -> bytes:
    document = pymupdf.open()
    page = document.new_page()
    y = 72
    for line in CBC_LINES:
        page.insert_text((72, y), line, fontsize=11)
        y += 20
    data = document.tobytes()
    document.close()
    return data


def register_and_login(client, email: str) -> str:
    register = client.post(
        "/api/auth/register",
        json={"name": "RAG User", "email": email, "password": "demo12345"},
    )
    assert register.status_code == 201, register.text
    login = client.post(
        "/api/auth/login", json={"email": email, "password": "demo12345"}
    )
    assert login.status_code == 200, login.text
    return login.json()["access_token"]


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def upload_report(client, token: str, filename: str = "rag-cbc.pdf") -> dict:
    upload = client.post(
        "/api/reports/upload",
        headers=auth(token),
        files={"file": (filename, io.BytesIO(make_pdf()), "application/pdf")},
    )
    assert upload.status_code == 201, upload.text
    return upload.json()


def test_rag_requires_authentication(client):
    assert client.post("/api/v1/rag/index-report/1").status_code == 401
    assert client.post("/api/v1/rag/index-medicine/1").status_code == 401
    assert client.post("/api/v1/rag/chat", json={"message": "hi"}).status_code == 401


def test_rag_chat_needs_a_source_and_a_known_language(client):
    token = register_and_login(client, "rag-validation@example.com")
    no_source = client.post(
        "/api/v1/rag/chat",
        headers=auth(token),
        json={"message": "What is hemoglobin?", "language": "en"},
    )
    assert no_source.status_code == 422

    report_id = upload_report(client, token, "rag-validation.pdf")["id"]
    bad_language = client.post(
        "/api/v1/rag/chat",
        headers=auth(token),
        json={"message": "What is hemoglobin?", "language": "fr", "report_id": report_id},
    )
    assert bad_language.status_code == 422


def test_index_report_checks_ownership(client):
    owner = register_and_login(client, "rag-owner@example.com")
    other = register_and_login(client, "rag-other@example.com")
    report_id = upload_report(client, owner, "rag-owner.pdf")["id"]

    denied = client.post(
        f"/api/v1/rag/index-report/{report_id}", headers=auth(other)
    )
    assert denied.status_code == 404

    denied_chat = client.post(
        "/api/v1/rag/chat",
        headers=auth(other),
        json={"message": "What is hemoglobin?", "language": "en", "report_id": report_id},
    )
    assert denied_chat.status_code == 404


def test_rag_chat_refuses_safety_questions_before_retrieval(client, monkeypatch):
    token = register_and_login(client, "rag-safety@example.com")
    report_id = upload_report(client, token, "rag-safety.pdf")["id"]

    def explode(*args, **kwargs):
        raise AssertionError("retrieval must not run for an unsafe question")

    monkeypatch.setattr(rag_service, "index_report", explode)
    monkeypatch.setattr(rag_service, "retrieve", explode)

    response = client.post(
        "/api/v1/rag/chat",
        headers=auth(token),
        json={
            "message": "What dose of medicine should I take?",
            "language": "en",
            "report_id": report_id,
        },
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["provider"] == "template"
    assert payload["sources"] == []
    assert "dose" in payload["answer"].lower()


def test_rag_chat_returns_retrieved_sources_and_fallback(client, monkeypatch):
    token = register_and_login(client, "rag-sources@example.com")
    report_id = upload_report(client, token, "rag-sources.pdf")["id"]

    monkeypatch.setattr(rag_service, "index_report", lambda report, force=False: None)
    monkeypatch.setattr(
        rag_service,
        "retrieve",
        lambda *args, **kwargs: [_chunk()],
    )

    response = client.post(
        "/api/v1/rag/chat",
        headers=auth(token),
        json={
            "message": "What was my hemoglobin result?",
            "language": "en",
            "report_id": report_id,
        },
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["provider"] == "template"
    assert payload["used_report_id"] == report_id
    assert payload["sources"][0]["ref"] == "R1"
    assert payload["sources"][0]["page"] == 1
    assert payload["sources"][0]["kind"] == "report"
    assert "Hemoglobin" in payload["answer"]


def test_rag_chat_answers_from_a_medicine_reference(client, monkeypatch):
    token = register_and_login(client, "rag-medicine@example.com")
    medicines = client.get(
        "/api/medicines/search", params={"q": "paracetamol"}, headers=auth(token)
    )
    assert medicines.status_code == 200, medicines.text
    medicine_id = medicines.json()["results"][0]["id"]

    chunk = rag_service.RetrievedChunk(
        ref="M1",
        kind="medicine",
        text="Medicine: Paracetamol — uses\nUsed for fever and mild pain.",
        score=0.7,
        payload={
            "kind": "medicine",
            "medicine_id": medicine_id,
            "generic_name": "Paracetamol",
            "section": "uses",
            "verified": False,
            "source_name": "MediExplain curated summary",
            "source_url": "https://example.org/paracetamol",
            "external_url": "",
        },
    )

    monkeypatch.setattr(rag_service, "index_medicine", lambda medicine, force=False: None)
    monkeypatch.setattr(rag_service, "retrieve", lambda *args, **kwargs: [chunk])

    response = client.post(
        "/api/v1/rag/chat",
        headers=auth(token),
        json={
            "message": "What is paracetamol used for?",
            "language": "en",
            "medicine_id": medicine_id,
        },
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["used_medicine_id"] == medicine_id
    assert payload["sources"][0]["ref"] == "M1"
    assert payload["sources"][0]["url"] == "https://example.org/paracetamol"
    assert "Paracetamol" in payload["answer"]


def test_rag_unavailable_maps_to_a_clear_503(client, monkeypatch):
    token = register_and_login(client, "rag-offline@example.com")
    report_id = upload_report(client, token, "rag-offline.pdf")["id"]

    def unavailable(*args, **kwargs):
        raise rag_service.RagUnavailableError("Qdrant down")

    monkeypatch.setattr(rag_service, "index_report", unavailable)

    response = client.post(
        f"/api/v1/rag/index-report/{report_id}", headers=auth(token)
    )
    assert response.status_code == 503
    assert "docker compose up -d qdrant" in response.json()["detail"]


def test_rag_can_be_disabled_by_configuration(client, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "rag_enabled", False)
    response = client.post("/api/v1/rag/index-report/1")
    assert response.status_code == 503
    assert "RAG_ENABLED=true" in response.json()["detail"]
