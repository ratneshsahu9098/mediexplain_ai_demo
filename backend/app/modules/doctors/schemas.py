"""Pydantic schemas for the simulated specialist doctor directory."""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, ConfigDict

SIMULATED_DOCTOR_DISCLAIMER = (
    "All doctors, clinics, phone numbers, consultation fees and availability "
    "windows shown here are simulated demonstration data for a college prototype. "
    "They are not real medical providers. Do not call, visit or book an "
    "appointment based on this directory; contact a verified hospital or clinic "
    "for real medical care."
)


class DoctorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    specialty: str
    sub_specialty: str
    qualifications: str
    clinic_name: str
    address: str
    landmark: str
    city: str
    pincode: str
    phone: str
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    experience_years: int
    consultation_fee: float
    languages: list[str] = []
    availability: str
    is_active: bool
    is_simulated: bool

    distance_km: Optional[float] = None
    estimated_travel_minutes: Optional[int] = None


class DoctorListOut(BaseModel):
    query: str = ""
    specialty: Optional[str] = None
    postal_code: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    sort: str = "distance"
    doctors: list[DoctorOut]
    count: int
    specialties: list[str]
    simulated: bool = True
    simulated_data_disclaimer: str = SIMULATED_DOCTOR_DISCLAIMER


class SpecialtySummaryOut(BaseModel):
    specialty: str
    doctor_count: int


class SpecialtyListOut(BaseModel):
    specialties: list[SpecialtySummaryOut]
    count: int
    simulated: bool = True
    simulated_data_disclaimer: str = SIMULATED_DOCTOR_DISCLAIMER
