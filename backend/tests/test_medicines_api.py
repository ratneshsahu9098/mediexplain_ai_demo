"""API tests for the medicine intelligence engine."""

from __future__ import annotations

import io

import pytest
from PIL import Image, ImageDraw, ImageFont

from services import ocr_engine
from services.medicines import external


def register(client, email: str) -> str:
    register_response = client.post(
        "/api/auth/register",
        json={"name": "Medicine Tester", "email": email, "password": "medicine123"},
    )
    assert register_response.status_code == 201, register_response.text
    login = client.post(
        "/api/auth/login", json={"email": email, "password": "medicine123"}
    )
    assert login.status_code == 200
    return login.json()["access_token"]


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def medicine_id(client, token: str, query: str) -> int:
    results = client.get(
        "/api/medicines/search", params={"q": query}, headers=auth(token)
    )
    assert results.status_code == 200, results.text
    items = results.json()["results"]
    assert items, f"no medicine matched {query!r}"
    return items[0]["id"]


def make_pack_image() -> bytes:
    image = Image.new("RGB", (1400, 500), "white")
    draw = ImageDraw.Draw(image)
    title = ImageFont.truetype(r"C:\Windows\Fonts\arialbd.ttf", 56)
    body = ImageFont.truetype(r"C:\Windows\Fonts\arial.ttf", 46)
    draw.text((40, 40), "CROCIN ADVANCE", fill="black", font=title)
    draw.text((40, 160), "Paracetamol 500 mg", fill="black", font=body)
    draw.text((40, 260), "10 tablets", fill="black", font=body)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def test_medicines_require_authentication(client):
    assert client.get("/api/medicines/search", params={"q": "crocin"}).status_code == 401
    assert client.get("/api/medicines").status_code == 401
    assert client.get("/api/medicines/1").status_code == 401


def test_search_returns_ranked_matches(client):
    token = register(client, "med-search@example.com")
    response = client.get(
        "/api/medicines/search", params={"q": "Crocin"}, headers=auth(token)
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["total"] >= 1
    top = payload["results"][0]
    assert top["generic_name"].startswith("Paracetamol")
    assert "Crocin" in top["brand_names"]
    assert top["confidence"] >= 0.9
    assert payload["disclaimer"]


def test_search_validation_and_empty_result(client):
    token = register(client, "med-search-2@example.com")
    assert client.get("/api/medicines/search", headers=auth(token)).status_code == 422

    none = client.get(
        "/api/medicines/search", params={"q": "zzzznotamedicine"}, headers=auth(token)
    )
    assert none.status_code == 200
    assert none.json()["total"] == 0


def test_detail_has_educational_fields_not_dosing(client):
    token = register(client, "med-detail@example.com")
    target = medicine_id(client, token, "metformin")
    response = client.get(f"/api/medicines/{target}", headers=auth(token))
    assert response.status_code == 200, response.text
    body = response.json()

    assert body["generic_name"] == "Metformin"
    assert "blood sugar" in body["uses"].lower()
    assert body["precautions"]
    assert body["side_effects"]
    assert body["prescription_notes"]
    assert body["aliases"]
    assert body["region"] == "IN"
    assert "not a prescription" in body["disclaimer"].lower()
    # No numeric dosing instruction is exposed anywhere.
    assert "dosage" not in body


def test_browse_lists_seeded_medicines(client):
    token = register(client, "med-browse@example.com")
    response = client.get("/api/medicines", headers=auth(token))
    assert response.status_code == 200
    items = response.json()["results"]
    assert len(items) >= 20
    assert any(item["slug"] == "paracetamol" for item in items)


def test_verify_endpoint_stores_and_caches_label(client, monkeypatch):
    token = register(client, "med-verify@example.com")
    target = medicine_id(client, token, "ondansetron")

    monkeypatch.setattr(
        external,
        "verify_medicine",
        lambda medicine: external.Verification(
            status=external.STATUS_VERIFIED,
            message="Verified against the openFDA drug label and RxNorm.",
            source_name="openFDA drug label",
            source_url="https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=test",
            summary={
                "indications": "Used to prevent nausea and vomiting.",
                "warnings": "May affect heart rhythm in some people.",
                "adverse_reactions": "Headache and constipation.",
                "related_names": ["Zofran"],
                "label_id": "test-label",
                "effective_time": "20240101",
            },
        ),
    )

    first = client.post(f"/api/medicines/{target}/verify", headers=auth(token))
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["verified"] is True
    assert body["external"]["indications"].startswith("Used to prevent nausea")
    assert body["external_source"] == "openFDA drug label"
    assert body["verification"]["status"] == "verified"

    cached = client.post(f"/api/medicines/{target}/verify", headers=auth(token))
    assert cached.status_code == 200
    assert cached.json()["verification"]["status"] == "cached"


def test_verify_reports_unavailable_without_network(client, monkeypatch):
    token = register(client, "med-verify-2@example.com")
    target = medicine_id(client, token, "cetirizine")

    monkeypatch.setattr(
        external,
        "verify_medicine",
        lambda medicine: external.Verification(
            status=external.STATUS_UNAVAILABLE,
            message="No external drug label could be retrieved right now.",
        ),
    )
    response = client.post(f"/api/medicines/{target}/verify", headers=auth(token))
    assert response.status_code == 200
    body = response.json()
    assert body["verification"]["status"] == "unavailable"
    assert body["verified"] is False
    assert body["uses"]  # curated summary is still served


@pytest.mark.skipif(not ocr_engine.is_available(), reason="Tesseract OCR not installed")
def test_scan_recognises_packaging_photo(client):
    token = register(client, "med-scan@example.com")
    image = make_pack_image()
    response = client.post(
        "/api/medicines/scan",
        headers=auth(token),
        files={"file": ("packet.png", io.BytesIO(image), "image/png")},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["candidates"], body["ocr_text"]
    assert body["candidates"][0]["generic_name"].startswith("Paracetamol")
    assert "crocin" in body["ocr_text"].lower()
    assert body["candidates"][0]["detected_strength"] == "500 mg"
    assert body["ocr_confidence"] > 0


def test_scan_rejects_pdf_and_bad_file(client):
    token = register(client, "med-scan-bad@example.com")
    pdf = client.post(
        "/api/medicines/scan",
        headers=auth(token),
        files={"file": ("packet.pdf", io.BytesIO(b"%PDF-1.4 fake"), "application/pdf")},
    )
    assert pdf.status_code == 415

    junk = client.post(
        "/api/medicines/scan",
        headers=auth(token),
        files={"file": ("packet.png", io.BytesIO(b"not an image"), "image/png")},
    )
    assert junk.status_code in {415, 422}


def test_unknown_medicine_id_is_404(client):
    token = register(client, "med-404@example.com")
    assert client.get("/api/medicines/999999", headers=auth(token)).status_code == 404
    assert (
        client.post("/api/medicines/999999/verify", headers=auth(token)).status_code
        == 404
    )
