"""Seed the curated medicine reference set.

The seed file is educational content, not a substitute for a drug label. It is
loaded once when the table is empty; ``replace=True`` re-syncs it (used by the
CLI script after editing the JSON).
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import BACKEND_DIR
from app.models import Medicine, MedicineAlias
from services.medicines.search import normalize_key

logger = logging.getLogger(__name__)

SEED_PATH = BACKEND_DIR / "data" / "medicines" / "seed.json"


def load_seed_payload(path: Path | None = None) -> dict:
    source = path or SEED_PATH
    with source.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _aliases_for(entry: dict) -> list[MedicineAlias]:
    seen: set[str] = set()
    aliases: list[MedicineAlias] = []
    candidates = [entry["generic_name"], *[a["alias"] for a in entry.get("aliases", [])]]
    for index, alias in enumerate(candidates):
        key = normalize_key(alias)
        if not key or key in seen:
            continue
        seen.add(key)
        kind = (
            entry.get("aliases", [])[index - 1].get("kind", "brand")
            if index > 0
            else "generic"
        )
        aliases.append(MedicineAlias(alias=alias.strip(), alias_key=key, kind=kind))
    return aliases


def _apply(medicine: Medicine, entry: dict) -> None:
    medicine.generic_name = entry["generic_name"].strip()
    medicine.strengths = list(entry.get("strengths", []))
    medicine.forms = list(entry.get("forms", []))
    medicine.uses = entry.get("uses", "").strip()
    medicine.precautions = entry.get("precautions", "").strip()
    medicine.side_effects = entry.get("side_effects", "").strip()
    medicine.prescription_notes = entry.get("prescription_notes", "").strip()
    medicine.source_name = entry.get("source_name", "MediExplain curated summary")
    medicine.source_url = entry.get("source_url", "")
    medicine.region = entry.get("region", "IN")
    medicine.verified = bool(entry.get("verified", False))


def load_seed(db: Session, *, replace: bool = False, path: Path | None = None) -> int:
    """Insert (or re-sync) the seed medicines. Returns the number written."""
    payload = load_seed_payload(path)
    entries = payload.get("medicines", [])
    written = 0

    for entry in entries:
        medicine = db.scalar(select(Medicine).where(Medicine.slug == entry["slug"]))
        if medicine is None:
            medicine = Medicine(slug=entry["slug"])
            _apply(medicine, entry)
            medicine.aliases = _aliases_for(entry)
            db.add(medicine)
            written += 1
            continue

        if not replace:
            continue

        _apply(medicine, entry)
        medicine.aliases.clear()
        db.flush()
        medicine.aliases = _aliases_for(entry)
        written += 1

    db.commit()
    logger.info("Medicine seed: %s entries in file, %s written", len(entries), written)
    return written


def ensure_seed_medicines(db: Session) -> int:
    """Load the seed set when the medicines table is empty."""
    count = db.scalar(select(func.count()).select_from(Medicine)) or 0
    if count:
        return 0
    return load_seed(db, replace=False)
