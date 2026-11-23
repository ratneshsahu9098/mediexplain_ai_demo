"""Specialist doctor directory.

Every doctor, clinic, fee and availability window in this prototype is invented
demonstration data. ``Doctor.is_simulated`` is stored in the database and
surfaced by every API response so the directory can never be mistaken for a real
medical provider list.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import JSON, Boolean, DateTime, Float, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.user import utcnow


class Doctor(Base):
    __tablename__ = "doctors"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(60), unique=True, index=True)

    name: Mapped[str] = mapped_column(String(160))
    specialty: Mapped[str] = mapped_column(String(80), index=True)
    sub_specialty: Mapped[str] = mapped_column(String(120), default="")
    qualifications: Mapped[str] = mapped_column(String(160), default="")

    clinic_name: Mapped[str] = mapped_column(String(200), default="")
    address: Mapped[str] = mapped_column(String(300), default="")
    landmark: Mapped[str] = mapped_column(String(160), default="")
    city: Mapped[str] = mapped_column(String(80), default="Bhopal")
    pincode: Mapped[str] = mapped_column(String(10), default="", index=True)
    phone: Mapped[str] = mapped_column(String(20), default="")
    latitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    longitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    experience_years: Mapped[int] = mapped_column(Integer, default=0)
    consultation_fee: Mapped[float] = mapped_column(
        Numeric(10, 2, asdecimal=False), default=0
    )
    languages: Mapped[list[str]] = mapped_column(JSON, default=list)
    availability: Mapped[str] = mapped_column(String(120), default="Mon-Sat, 10:00-18:00")

    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
