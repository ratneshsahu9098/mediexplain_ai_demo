"""Specialist doctor directory APIs (simulated demonstration data)."""

from __future__ import annotations

from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database import get_db
from app.models import User
from app.modules.doctors import service
from app.modules.doctors.schemas import (
    SIMULATED_DOCTOR_DISCLAIMER,
    DoctorListOut,
    DoctorOut,
    SpecialtyListOut,
    SpecialtySummaryOut,
)

router = APIRouter(prefix="/api/v1/doctors", tags=["doctors"])


def _doctor_out(result: service.DoctorResult) -> DoctorOut:
    doctor = DoctorOut.model_validate(result.doctor)
    doctor.distance_km = result.distance_km
    doctor.estimated_travel_minutes = result.estimated_travel_minutes
    return doctor


@router.get("", response_model=DoctorListOut)
def list_doctors(
    search: Optional[str] = Query(
        default=None,
        max_length=100,
        description="Doctor name, specialty, clinic, qualification or area.",
    ),
    specialty: Optional[str] = Query(default=None, max_length=80),
    postal_code: Optional[str] = Query(
        default=None, min_length=6, max_length=10, pattern=r"^\d{6,10}$"
    ),
    latitude: Optional[float] = Query(default=None, ge=-90, le=90),
    longitude: Optional[float] = Query(default=None, ge=-180, le=180),
    sort: Literal["distance", "fee", "experience", "name"] = Query(default="distance"),
    limit: int = Query(default=30, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DoctorListOut:
    """List simulated specialists, nearest first when coordinates are supplied."""
    del current_user  # any authenticated account may browse the directory
    if (latitude is None) != (longitude is None):
        raise HTTPException(
            status_code=422,
            detail="latitude and longitude must be supplied together.",
        )

    results = service.list_doctors(
        db,
        search=search,
        specialty=specialty,
        postal_code=postal_code,
        latitude=latitude,
        longitude=longitude,
        sort=sort,
        limit=limit,
    )
    doctors = [_doctor_out(result) for result in results]
    return DoctorListOut(
        query=(search or "").strip(),
        specialty=specialty,
        postal_code=postal_code,
        latitude=latitude,
        longitude=longitude,
        sort=sort,
        doctors=doctors,
        count=len(doctors),
        specialties=service.available_specialties(db),
        simulated=True,
        simulated_data_disclaimer=SIMULATED_DOCTOR_DISCLAIMER,
    )


@router.get("/specialties", response_model=SpecialtyListOut)
def list_specialties(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SpecialtyListOut:
    """List active specialties and how many simulated doctors each has."""
    del current_user
    rows = service.list_specialties(db)
    return SpecialtyListOut(
        specialties=[
            SpecialtySummaryOut(specialty=specialty, doctor_count=count)
            for specialty, count in rows
        ],
        count=len(rows),
        simulated=True,
        simulated_data_disclaimer=SIMULATED_DOCTOR_DISCLAIMER,
    )


@router.get("/{doctor_id}", response_model=DoctorOut)
def get_doctor(
    doctor_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DoctorOut:
    """Return one simulated specialist by id."""
    del current_user
    doctor = service.get_doctor(db, doctor_id)
    if doctor is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Doctor not found."
        )
    return _doctor_out(service.DoctorResult(doctor=doctor, distance_km=None, estimated_travel_minutes=None))
