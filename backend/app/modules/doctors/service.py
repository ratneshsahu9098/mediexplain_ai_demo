"""Queries for the simulated specialist doctor directory.

Distance is a straight-line Haversine value and the travel estimate is a simple
prototype approximation (three minutes per kilometre, minimum two minutes). It is
never a real appointment or arrival promise.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.doctor import Doctor
from app.utils.geo import haversine_km

TRAVEL_MINUTES_PER_KM = 3.0
MINIMUM_TRAVEL_MINUTES = 2


@dataclass(frozen=True)
class DoctorResult:
    doctor: Doctor
    distance_km: Optional[float]
    estimated_travel_minutes: Optional[int]


def _distance(
    doctor: Doctor, latitude: Optional[float], longitude: Optional[float]
) -> Optional[float]:
    if (
        latitude is None
        or longitude is None
        or doctor.latitude is None
        or doctor.longitude is None
    ):
        return None
    return round(
        haversine_km(latitude, longitude, doctor.latitude, doctor.longitude), 2
    )


def _travel_minutes(distance: Optional[float]) -> Optional[int]:
    if distance is None:
        return None
    return max(round(distance * TRAVEL_MINUTES_PER_KM), MINIMUM_TRAVEL_MINUTES)


def _search_filter(search: str):
    term = f"%{search.strip()}%"
    return or_(
        Doctor.name.ilike(term),
        Doctor.specialty.ilike(term),
        Doctor.sub_specialty.ilike(term),
        Doctor.qualifications.ilike(term),
        Doctor.clinic_name.ilike(term),
        Doctor.address.ilike(term),
        Doctor.landmark.ilike(term),
    )


def list_doctors(
    db: Session,
    *,
    search: Optional[str] = None,
    specialty: Optional[str] = None,
    postal_code: Optional[str] = None,
    latitude: Optional[float] = None,
    longitude: Optional[float] = None,
    sort: str = "distance",
    limit: int = 30,
) -> list[DoctorResult]:
    """Return active doctors, optionally filtered and sorted by distance."""
    statement = select(Doctor).where(Doctor.is_active.is_(True))
    if search and search.strip():
        statement = statement.where(_search_filter(search))
    if specialty and specialty.strip():
        statement = statement.where(
            func.lower(Doctor.specialty) == specialty.strip().lower()
        )
    if postal_code and postal_code.strip():
        statement = statement.where(Doctor.pincode == postal_code.strip())

    doctors = list(db.scalars(statement).all())
    results: list[DoctorResult] = []
    for doctor in doctors:
        distance = _distance(doctor, latitude, longitude)
        results.append(
            DoctorResult(
                doctor=doctor,
                distance_km=distance,
                estimated_travel_minutes=_travel_minutes(distance),
            )
        )

    def distance_key(result: DoctorResult) -> tuple:
        return (
            result.distance_km is None,
            result.distance_km if result.distance_km is not None else 0.0,
            result.doctor.consultation_fee,
            result.doctor.name,
        )

    if sort == "fee":
        results.sort(
            key=lambda result: (
                result.doctor.consultation_fee,
                *distance_key(result),
            )
        )
    elif sort == "experience":
        results.sort(
            key=lambda result: (
                -result.doctor.experience_years,
                *distance_key(result),
            )
        )
    elif latitude is not None and longitude is not None:
        results.sort(key=distance_key)
    else:
        results.sort(key=lambda result: (result.doctor.specialty, result.doctor.name))

    return results[:limit]


def get_doctor(db: Session, doctor_id: int) -> Optional[Doctor]:
    return db.get(Doctor, doctor_id)


def list_specialties(db: Session) -> list[tuple[str, int]]:
    """Active specialties with doctor counts, alphabetically."""
    statement = (
        select(Doctor.specialty, func.count(Doctor.id))
        .where(Doctor.is_active.is_(True))
        .group_by(Doctor.specialty)
        .order_by(Doctor.specialty)
    )
    return [(specialty, int(count)) for specialty, count in db.execute(statement).all()]


def available_specialties(db: Session) -> list[str]:
    return [specialty for specialty, _ in list_specialties(db)]
