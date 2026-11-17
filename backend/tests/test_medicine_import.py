"""Tests for the CSV medicine catalogue importer."""

from __future__ import annotations

import csv
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.models import Medicine
from services.medicines import search
from services.medicines.importer import (
    COLUMNS,
    CatalogueError,
    import_catalogue,
    import_catalogue_file,
    parse_catalogue,
)


@pytest.fixture(scope="module")
def db(client):
    """Session bound to the same test database the app lifespan seeded."""
    from app.database import SessionLocal

    session = SessionLocal()
    yield session
    session.close()


@pytest.fixture
def cleanup(db):
    """Delete medicines created by a test so runs stay independent."""
    slugs: list[str] = []
    yield slugs
    for slug in slugs:
        medicine = db.scalar(select(Medicine).where(Medicine.slug == slug))
        if medicine is not None:
            db.delete(medicine)
    db.commit()


def write_csv(tmp_path: Path, rows: list[dict], columns: list[str] | None = None) -> Path:
    path = tmp_path / "catalogue.csv"
    fieldnames = columns or list(COLUMNS)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    return path


def make_row(**overrides: str) -> dict:
    row = {
        "slug": "csv-test-doxycycline",
        "generic_name": "Doxycycline",
        "brand_names": "Doxt|Doxy-1",
        "strengths": "100 mg",
        "forms": "Capsule",
        "uses": "An antibiotic for certain bacterial infections.",
        "precautions": "Take with water and stay upright for half an hour.",
        "side_effects": "Nausea and sensitivity to sunlight.",
        "prescription_notes": "Complete the prescribed course.",
        "source_name": "MedlinePlus",
        "source_url": "https://medlineplus.gov/druginfo/meds/a682101.html",
        "region": "US",
        "verified": "true",
    }
    row.update(overrides)
    return row


def test_bundled_template_header_matches_the_importer():
    template = Path(__file__).resolve().parents[1] / "data" / "medicines" / "catalogue_template.csv"
    header = template.read_text(encoding="utf-8-sig").splitlines()[0]
    assert header.split(",") == list(COLUMNS)


def test_import_creates_a_searchable_verified_entry(db, tmp_path, cleanup):
    path = write_csv(tmp_path, [make_row()])
    summary = import_catalogue_file(db, path)
    cleanup.append("csv-test-doxycycline")

    assert summary.created == 1 and summary.updated == 0
    assert summary.total == 1

    medicine = db.scalar(select(Medicine).where(Medicine.slug == "csv-test-doxycycline"))
    assert medicine is not None
    assert medicine.verified is True
    assert medicine.source_name == "MedlinePlus"
    assert medicine.source_url.startswith("https://medlineplus.gov/")
    assert medicine.strengths == ["100 mg"]
    assert {alias.alias for alias in medicine.aliases} == {"Doxycycline", "Doxt", "Doxy-1"}

    matches = search.search_medicines(db, "Doxt")
    assert matches and matches[0].medicine.slug == "csv-test-doxycycline"
    assert matches[0].match_type == "exact"

    compact = search.search_medicines(db, "doxy1")
    assert compact and compact[0].medicine.slug == "csv-test-doxycycline"


def test_reimport_updates_in_place(db, tmp_path, cleanup):
    cleanup.append("csv-test-doxycycline")
    import_catalogue_file(db, write_csv(tmp_path, [make_row()]))

    updated = write_csv(
        tmp_path,
        [make_row(uses="An updated description from the same source.")],
    )
    summary = import_catalogue_file(db, updated)

    assert summary.created == 0 and summary.updated == 1
    count = db.scalar(
        select(func.count()).select_from(Medicine).where(Medicine.slug == "csv-test-doxycycline")
    )
    assert count == 1
    assert "updated description" in db.scalar(
        select(Medicine).where(Medicine.slug == "csv-test-doxycycline")
    ).uses


def test_missing_source_is_rejected(tmp_path):
    path = write_csv(tmp_path, [make_row(source_name="")])
    with pytest.raises(CatalogueError, match="source_name"):
        parse_catalogue(path)


def test_verified_row_requires_a_url(tmp_path):
    path = write_csv(tmp_path, [make_row(source_url="")])
    with pytest.raises(CatalogueError, match="source_url"):
        parse_catalogue(path)


def test_dosing_instruction_is_rejected(tmp_path):
    path = write_csv(
        tmp_path,
        [make_row(prescription_notes="Take 100 mg twice daily after meals.")],
    )
    with pytest.raises(CatalogueError, match="dosing instruction"):
        parse_catalogue(path)


def test_strength_is_not_mistaken_for_a_dose_instruction(tmp_path):
    # "100 mg" as a strength is allowed; only an instruction is rejected.
    entries = parse_catalogue(write_csv(tmp_path, [make_row()]))
    assert entries[0]["strengths"] == ["100 mg"]


def test_dosage_column_is_rejected(tmp_path):
    columns = [*COLUMNS, "dosage"]
    rows = [{**make_row(), "dosage": "100 mg twice daily"}]
    path = write_csv(tmp_path, rows, columns=columns)
    with pytest.raises(CatalogueError, match="dose-related column"):
        parse_catalogue(path)


def test_invalid_slug_is_rejected(tmp_path):
    path = write_csv(tmp_path, [make_row(slug="Doxy Test")])
    with pytest.raises(CatalogueError, match="slug"):
        parse_catalogue(path)


def test_duplicate_slug_in_file_is_rejected(tmp_path):
    path = write_csv(tmp_path, [make_row(), make_row()])
    with pytest.raises(CatalogueError, match="duplicate slug"):
        parse_catalogue(path)


def test_dry_run_saves_nothing(db, tmp_path):
    path = write_csv(tmp_path, [make_row()])
    summary = import_catalogue_file(db, path, dry_run=True)

    assert summary.total == 1 and summary.dry_run is True
    assert (
        db.scalar(select(Medicine).where(Medicine.slug == "csv-test-doxycycline"))
        is None
    )


def test_entries_can_be_imported_directly(db, cleanup):
    cleanup.append("csv-test-direct")
    entry = {
        "slug": "csv-test-direct",
        "generic_name": "Direct Entry",
        "uses": "A test-only medicine.",
        "source_name": "Unit test",
        "verified": False,
    }
    summary = import_catalogue(db, [entry])
    assert summary.created == 1
    medicine = db.scalar(select(Medicine).where(Medicine.slug == "csv-test-direct"))
    assert medicine.verified is False
    assert [alias.alias for alias in medicine.aliases] == ["Direct Entry"]
