"""Tests for medicine matching and external verification parsing."""

from __future__ import annotations

import pytest

from services.medicines import external, search


@pytest.fixture(scope="module")
def db(client):
    """Session bound to the same test database the app lifespan seeded."""
    from app.database import SessionLocal

    session = SessionLocal()
    yield session
    session.close()


def test_normalize_key_folds_case_and_punctuation():
    assert search.normalize_key("  Dolo-650  ") == "dolo 650"
    assert search.normalize_key("Pan 40 (Pantoprazole)") == "pan 40 pantoprazole"
    assert search.normalize_key("") == ""


def test_brand_name_resolves_to_generic(db):
    matches = search.search_medicines(db, "Dolo 650")
    assert matches
    assert matches[0].medicine.generic_name.startswith("Paracetamol")
    assert matches[0].confidence >= 0.95
    assert matches[0].match_type == "exact"


def test_generic_name_finds_the_same_medicine(db):
    matches = search.search_medicines(db, "paracetamol")
    assert matches
    assert matches[0].medicine.slug == "paracetamol"


def test_prefix_and_typo_queries_are_ranked(db):
    prefix = search.search_medicines(db, "metfor")
    assert prefix and prefix[0].medicine.slug == "metformin"

    typo = search.search_medicines(db, "metformn")
    assert typo and typo[0].medicine.slug == "metformin"
    assert typo[0].confidence < prefix[0].confidence


def test_unknown_text_returns_no_matches(db):
    assert search.search_medicines(db, "zzzznotamedicine") == []


def test_scan_text_detects_name_and_strength(db):
    text = "Rx\nCrocin Advance 500 mg\nTake as directed"
    matches = search.scan_ocr_text(db, text)
    assert matches
    top = matches[0]
    assert top.medicine.slug == "paracetamol"
    assert top.detected_strength == "500 mg"
    assert top.confidence >= 0.8


def test_scan_text_handles_ocr_noise(db):
    # A plausible OCR misread of "Metformin" plus a phonetic brand line.
    matches = search.scan_ocr_text(db, "Melformin 500mg\nGlycomnet 500 mg")
    slugs = {match.medicine.slug for match in matches}
    assert "metformin" in slugs


def test_scan_text_reads_strength_from_adjacent_line(db):
    text = "GLYCOMET 500\nMetformin Hydrochloride\nTablets 500 mg"
    matches = search.scan_ocr_text(db, text)
    assert matches
    assert matches[0].medicine.slug == "metformin"
    assert matches[0].detected_strength == "500 mg"


def test_scan_empty_text_is_safe(db):
    assert search.scan_ocr_text(db, "") == []
    assert search.scan_ocr_text(db, "   \n  \n") == []


def test_verify_medicine_builds_summary_without_network(monkeypatch, db):
    medicine = search.search_medicines(db, "metformin")[0].medicine
    monkeypatch.setattr(
        external,
        "_fetch_openfda",
        lambda name: {
            "indications_and_usage": ["Used to treat type 2 diabetes."],
            "warnings": ["Lactic acidosis is rare but serious."],
            "adverse_reactions": ["Diarrhoea and nausea."],
            "openfda": {
                "brand_name": ["Glucophage"],
                "spl_id": ["abc-123"],
                "id": ["label-1"],
            },
            "effective_time": "20240101",
        },
    )
    monkeypatch.setattr(
        external, "_fetch_rxnorm_names", lambda name: ["Glucophage", "Fortamet"]
    )

    result = external.verify_medicine(medicine)
    assert result.status == external.STATUS_VERIFIED
    assert "type 2 diabetes" in result.summary["indications"]
    assert result.summary["related_names"] == ["Glucophage", "Fortamet"]
    assert "dailymed" in result.source_url
    # No dosing section is imported from the label.
    assert "dosage" not in result.summary


def test_verify_medicine_reports_unavailable(monkeypatch, db):
    medicine = search.search_medicines(db, "metformin")[0].medicine
    monkeypatch.setattr(external, "_fetch_openfda", lambda name: None)

    result = external.verify_medicine(medicine)
    assert result.status == external.STATUS_UNAVAILABLE
    assert result.summary == {}
