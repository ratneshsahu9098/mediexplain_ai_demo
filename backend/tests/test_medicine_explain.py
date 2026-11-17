"""Medicine explanations: grounding, safety and language handling."""

from __future__ import annotations

import re

import pytest

from app.config import settings
from services.ai.llm_provider import LLMProvider
from services.medicines import explain

DOSE_CLAIM = re.compile(
    r"\btake\s+\d+(?:\.\d+)?\s*(?:mg|mcg|ml|iu)\b", re.IGNORECASE
)


def register(client, email: str) -> str:
    response = client.post(
        "/api/auth/register",
        json={"name": "Medicine Explain", "email": email, "password": "explain12345"},
    )
    assert response.status_code == 201, response.text
    login = client.post(
        "/api/auth/login", json={"email": email, "password": "explain12345"}
    )
    assert login.status_code == 200
    return login.json()["access_token"]


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def medicine_id(client, token: str, query: str) -> int:
    response = client.get(
        "/api/medicines/search", params={"q": query}, headers=auth(token)
    )
    assert response.status_code == 200
    return response.json()["results"][0]["id"]


class FakeProvider(LLMProvider):
    name = "ollama"
    model = "test-model"

    def __init__(self, reply: str = "Grounded answer.") -> None:
        self.reply = reply
        self.calls: list[tuple[str, str]] = []

    def generate(self, system: str, prompt: str) -> str:
        self.calls.append((system, prompt))
        return self.reply


def test_medicine_explain_requires_auth(client):
    assert (
        client.post("/api/medicines/1/explain", params={"language": "en"}).status_code
        == 401
    )


def test_template_explanation_is_catalogue_grounded(client):
    """With AI disabled the template still explains the stored row."""
    token = register(client, "med-explain-template@example.com")
    target = medicine_id(client, token, "metformin")

    response = client.post(
        f"/api/medicines/{target}/explain", params={"language": "en"}, headers=auth(token)
    )
    assert response.status_code == 200, response.text
    body = response.json()
    text = body["explanation"]["text"]

    assert body["explanation"]["source"] == "template"
    assert body["explanation"]["model"] == "template"
    assert "blood sugar" in text.lower()
    assert "prescription" in text.lower()
    assert not DOSE_CLAIM.search(text)
    assert body["explanation"]["sources"][0]["name"]
    assert body["explanation"]["sources"][0]["kind"] == "curated"
    assert body["medicine"]["slug"] == "metformin"
    assert "not a prescription" in body["explanation"]["disclaimer"].lower()


def test_hindi_template_uses_devanagari_headings(client):
    token = register(client, "med-explain-hi@example.com")
    target = medicine_id(client, token, "paracetamol")

    response = client.post(
        f"/api/medicines/{target}/explain", params={"language": "hi"}, headers=auth(token)
    )
    assert response.status_code == 200
    text = response.json()["explanation"]["text"]
    assert re.search(r"[\u0900-\u097F]", text)
    assert "नोट" in text  # clearly marks that the reference text is stored in English


def test_unsupported_language_is_rejected(client):
    token = register(client, "med-explain-lang@example.com")
    target = medicine_id(client, token, "metformin")
    response = client.post(
        f"/api/medicines/{target}/explain", params={"language": "fr"}, headers=auth(token)
    )
    assert response.status_code == 422


def test_explanation_uses_the_provider_and_keeps_its_label(client, monkeypatch):
    token = register(client, "med-explain-ai@example.com")
    target = medicine_id(client, token, "metformin")
    fake = FakeProvider("AI explanation of the stored row.")
    monkeypatch.setattr("app.routes.medicines.get_provider", lambda: fake)

    response = client.post(
        f"/api/medicines/{target}/explain", params={"language": "en"}, headers=auth(token)
    )
    assert response.status_code == 200, response.text
    explanation = response.json()["explanation"]
    assert explanation["text"] == "AI explanation of the stored row."
    assert explanation["source"] == "ollama"
    assert explanation["model"] == "test-model"

    system, prompt = fake.calls[0]
    assert "never" in system.lower() and "dose" in system.lower()
    assert "Metformin" in prompt
    assert "How to read your prescription" in prompt
    # The prompt is built from the catalogue row only.
    assert "blood sugar" in prompt.lower()


def test_provider_failure_falls_back_to_template(client, monkeypatch):
    token = register(client, "med-explain-fail@example.com")
    target = medicine_id(client, token, "cetirizine")

    class Broken(LLMProvider):
        name = "ollama"
        model = "broken"

        def generate(self, system: str, prompt: str) -> str:
            raise RuntimeError("model crashed")

    monkeypatch.setattr("app.routes.medicines.get_provider", lambda: Broken())
    response = client.post(
        f"/api/medicines/{target}/explain", params={"language": "en"}, headers=auth(token)
    )
    assert response.status_code == 200
    body = response.json()["explanation"]
    assert body["source"] == "template"
    assert "allergy" in body["text"].lower()


def test_provider_reply_that_is_too_short_is_replaced(client, monkeypatch):
    token = register(client, "med-explain-short@example.com")
    target = medicine_id(client, token, "metformin")
    monkeypatch.setattr(
        "app.routes.medicines.get_provider", lambda: FakeProvider("Too short.")
    )
    response = client.post(
        f"/api/medicines/{target}/explain", params={"language": "en"}, headers=auth(token)
    )
    assert response.status_code == 200
    assert response.json()["explanation"]["source"] == "template"


def test_unknown_medicine_is_404(client):
    token = register(client, "med-explain-404@example.com")
    response = client.post(
        "/api/medicines/999999/explain", params={"language": "en"}, headers=auth(token)
    )
    assert response.status_code == 404


def test_prompt_payload_has_no_dosing_field(client):
    """Belt and braces: the model never receives a dose, only pack strengths."""
    token = register(client, "med-explain-payload@example.com")
    target = medicine_id(client, token, "metformin")
    fake = FakeProvider("A sufficiently long grounded answer for the test.")
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr("app.routes.medicines.get_provider", lambda: fake)
    try:
        client.post(
            f"/api/medicines/{target}/explain",
            params={"language": "en"},
            headers=auth(token),
        )
    finally:
        monkeypatch.undo()

    _, prompt = fake.calls[-1]
    assert "dosage" not in prompt.lower()
    assert not DOSE_CLAIM.search(prompt)


def test_render_template_marks_verified_rows(client):
    """A verified row is described as label-confirmed, not as curated."""
    from app.database import SessionLocal
    from app.models import Medicine

    token = register(client, "med-explain-verified@example.com")
    target = medicine_id(client, token, "metformin")

    db = SessionLocal()
    try:
        medicine = db.get(Medicine, target)
        medicine.verified = True
        db.commit()
        text = explain.render_template(medicine, "en")
        assert "verified against the linked drug label" in text
        medicine.verified = False
        db.commit()
    finally:
        db.close()
