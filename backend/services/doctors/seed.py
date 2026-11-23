"""Load the simulated specialist doctor directory.

Everything in ``data/doctors/seed.json`` is demonstration data. The loader is
idempotent: doctors are matched by ``code``, so restarting the API never
duplicates rows. ``replace=True`` refreshes an existing row from the seed file.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import BACKEND_DIR
from app.models.doctor import Doctor

logger = logging.getLogger(__name__)

SEED_PATH = BACKEND_DIR / "data" / "doctors" / "seed.json"


@dataclass
class DoctorSeedResult:
    doctors: int = 0

    @property
    def total(self) -> int:
        return self.doctors

    def summary(self) -> str:
        return f"{self.doctors} doctors"


def load_seed_payload(path: Path | None = None) -> dict:
    source = path or SEED_PATH
    with source.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _apply_doctor(doctor: Doctor, entry: dict) -> None:
    doctor.name = entry["name"].strip()
    doctor.specialty = entry["specialty"].strip()
    doctor.sub_specialty = entry.get("sub_specialty", "").strip()
    doctor.qualifications = entry.get("qualifications", "").strip()
    doctor.clinic_name = entry.get("clinic_name", "").strip()
    doctor.address = entry.get("address", "").strip()
    doctor.landmark = entry.get("landmark", "").strip()
    doctor.city = entry.get("city", "Bhopal").strip()
    doctor.pincode = entry.get("pincode", "").strip()
    doctor.phone = entry.get("phone", "").strip()
    doctor.latitude = entry.get("latitude")
    doctor.longitude = entry.get("longitude")
    doctor.experience_years = int(entry.get("experience_years", 0))
    doctor.consultation_fee = float(entry.get("consultation_fee", 0))
    doctor.languages = list(entry.get("languages", []))
    doctor.availability = entry.get("availability", "Mon-Sat, 10:00-18:00")
    doctor.is_active = bool(entry.get("is_active", True))
    doctor.is_simulated = bool(entry.get("is_simulated", True))


def load_seed(
    db: Session, *, replace: bool = False, path: Path | None = None
) -> DoctorSeedResult:
    """Insert (or re-sync) the simulated doctor directory."""
    payload = load_seed_payload(path)
    result = DoctorSeedResult()

    for entry in payload.get("doctors", []):
        code = entry["code"]
        doctor = db.scalar(select(Doctor).where(Doctor.code == code))
        if doctor is None:
            doctor = Doctor(code=code)
            _apply_doctor(doctor, entry)
            db.add(doctor)
            result.doctors += 1
        elif replace:
            _apply_doctor(doctor, entry)
            result.doctors += 1

    db.commit()
    if result.total:
        logger.info("Doctor seed: %s", result.summary())
    return result


def ensure_seed_doctors(db: Session) -> DoctorSeedResult:
    """Ensure the simulated doctor directory exists (idempotent)."""
    return load_seed(db, replace=False)
