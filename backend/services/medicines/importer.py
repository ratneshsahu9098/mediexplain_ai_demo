"""Import a curated medicine catalogue from CSV.

This is the supported path for adding *professionally verified* medicine
information (for example from a CDSCO label, a pharmacy formulary or an openFDA
label set). The bundled seed JSON stays as demo data; anything imported here is
stored with an explicit source.

CSV columns (header row required)::

    slug,generic_name,brand_names,strengths,forms,uses,precautions,side_effects,prescription_notes,source_name,source_url,region,verified

* ``brand_names``, ``strengths`` and ``forms`` are pipe-separated (``A|B|C``).
* ``slug`` and ``generic_name`` and ``uses`` and ``source_name`` are required.
* ``verified`` accepts ``true``/``yes``/``1`` and then also requires
  ``source_url``.
* A ``dosage``/``dose`` column is rejected outright, and any row whose narrative
  fields contain a dosing instruction (for example "take 500 mg twice daily") is
  rejected. The engine explains prescriptions but never recommends a dose.

A row whose ``slug`` already exists is updated in place, so re-importing a
corrected CSV is safe.
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Medicine
from services.medicines.seed import _aliases_for, _apply  # noqa: PLC2701 - same package

COLUMNS = (
    "slug",
    "generic_name",
    "brand_names",
    "strengths",
    "forms",
    "uses",
    "precautions",
    "side_effects",
    "prescription_notes",
    "source_name",
    "source_url",
    "region",
    "verified",
)

REQUIRED = ("slug", "generic_name", "uses", "source_name")

# Columns that would turn the catalogue into a prescribing system.
FORBIDDEN_COLUMNS = frozenset({"dosage", "dose", "dosing", "dose_instructions"})

LIST_COLUMNS = ("brand_names", "strengths", "forms")

SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

# "Take 500 mg twice daily" is a prescription; "Tablets 500 mg" is a strength.
DOSE_INSTRUCTION_RE = re.compile(
    r"\b(?:take|takes|use|give|gives|administer|swallow)\b"
    r"[^.;\n]{0,60}?"
    r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|µg|ml|iu)\b",
    re.IGNORECASE,
)


class CatalogueError(ValueError):
    """Raised when the CSV is unusable. The message names the row/column."""


@dataclass
class ImportSummary:
    created: int = 0
    updated: int = 0
    slugs: list[str] = field(default_factory=list)
    dry_run: bool = False

    @property
    def total(self) -> int:
        return self.created + self.updated


def _clean(value: object) -> str:
    return str(value or "").strip()


def _split_list(value: str) -> list[str]:
    return [part.strip() for part in value.split("|") if part.strip()]


def _is_true(value: str) -> bool:
    return _clean(value).lower() in {"1", "true", "yes", "y"}


def parse_catalogue(path: Path | str) -> list[dict]:
    """Read and validate a CSV catalogue. Returns seed-shaped entry dicts."""
    source = Path(path)
    if not source.is_file():
        raise CatalogueError(f"Catalogue file not found: {source}")

    with source.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        raw_columns = reader.fieldnames or []
        columns = [_clean(name).lower() for name in raw_columns]

        forbidden = FORBIDDEN_COLUMNS.intersection(columns)
        if forbidden:
            raise CatalogueError(
                "Remove the dose-related column(s) "
                f"{', '.join(sorted(forbidden))}: this catalogue never stores dosing."
            )

        missing = [name for name in REQUIRED if name not in columns]
        if missing:
            raise CatalogueError(
                f"Missing required column(s): {', '.join(missing)}. "
                f"Expected header: {','.join(COLUMNS)}"
            )

        entries: list[dict] = []
        seen_slugs: set[str] = set()

        for offset, raw_row in enumerate(reader, start=2):
            row = {_clean(key).lower(): value for key, value in raw_row.items()}
            slug = _clean(row.get("slug"))
            if not slug and not any(_clean(value) for value in row.values()):
                continue  # tolerate blank lines

            where = f"row {offset}"
            if not slug:
                raise CatalogueError(f"{where}: 'slug' is required.")
            if not SLUG_RE.match(slug):
                raise CatalogueError(
                    f"{where}: slug {slug!r} must be lowercase words joined by hyphens."
                )
            if slug in seen_slugs:
                raise CatalogueError(f"{where}: duplicate slug {slug!r} in this file.")
            seen_slugs.add(slug)

            for name in REQUIRED:
                if not _clean(row.get(name)):
                    raise CatalogueError(f"{where} ({slug}): '{name}' is required.")

            verified = _is_true(row.get("verified", ""))
            source_url = _clean(row.get("source_url"))
            if verified and not source_url:
                raise CatalogueError(
                    f"{where} ({slug}): a verified row must include 'source_url'."
                )

            for name in ("uses", "precautions", "side_effects", "prescription_notes"):
                if DOSE_INSTRUCTION_RE.search(_clean(row.get(name))):
                    raise CatalogueError(
                        f"{where} ({slug}): '{name}' contains a dosing instruction. "
                        "Explain the prescription instead of stating a dose."
                    )

            brands = _split_list(row.get("brand_names", ""))
            entries.append(
                {
                    "slug": slug,
                    "generic_name": _clean(row.get("generic_name")),
                    "aliases": [{"alias": brand, "kind": "brand"} for brand in brands],
                    "strengths": _split_list(row.get("strengths", "")),
                    "forms": _split_list(row.get("forms", "")),
                    "uses": _clean(row.get("uses")),
                    "precautions": _clean(row.get("precautions")),
                    "side_effects": _clean(row.get("side_effects")),
                    "prescription_notes": _clean(row.get("prescription_notes")),
                    "source_name": _clean(row.get("source_name")),
                    "source_url": source_url,
                    "region": _clean(row.get("region")) or "IN",
                    "verified": verified,
                }
            )

    if not entries:
        raise CatalogueError("The catalogue contains no data rows.")

    return entries


def import_catalogue(
    db: Session, entries: list[dict], *, dry_run: bool = False
) -> ImportSummary:
    """Insert or update each entry. Commits unless ``dry_run`` is set."""
    summary = ImportSummary(dry_run=dry_run)

    for entry in entries:
        medicine = db.scalar(select(Medicine).where(Medicine.slug == entry["slug"]))
        if medicine is None:
            medicine = Medicine(slug=entry["slug"])
            _apply(medicine, entry)
            medicine.aliases = _aliases_for(entry)
            db.add(medicine)
            summary.created += 1
        else:
            _apply(medicine, entry)
            medicine.aliases.clear()
            db.flush()
            medicine.aliases = _aliases_for(entry)
            summary.updated += 1
        summary.slugs.append(entry["slug"])

    if dry_run:
        db.rollback()
        return summary

    db.commit()
    return summary


def import_catalogue_file(
    db: Session, path: Path | str, *, dry_run: bool = False
) -> ImportSummary:
    return import_catalogue(db, parse_catalogue(path), dry_run=dry_run)
