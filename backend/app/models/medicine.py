"""Medicine reference models (Phase 4 medicine intelligence engine).

The reference data is deliberately separated from AI output: every field is
stored with a source, and ``verified`` distinguishes a curated educational
summary from text confirmed against an external drug label.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.user import utcnow


class Medicine(Base):
    __tablename__ = "medicines"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    generic_name: Mapped[str] = mapped_column(String(160), index=True)

    strengths: Mapped[list[str]] = mapped_column(JSON, default=list)
    forms: Mapped[list[str]] = mapped_column(JSON, default=list)

    uses: Mapped[str] = mapped_column(Text, default="")
    precautions: Mapped[str] = mapped_column(Text, default="")
    side_effects: Mapped[str] = mapped_column(Text, default="")
    # How to read/act on a prescription. Never a dose recommendation.
    prescription_notes: Mapped[str] = mapped_column(Text, default="")

    source_name: Mapped[str] = mapped_column(String(200), default="")
    source_url: Mapped[str] = mapped_column(String(400), default="")
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    region: Mapped[str] = mapped_column(String(10), default="IN")

    # Result of the optional external verification (openFDA label).
    external_source: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    external_url: Mapped[Optional[str]] = mapped_column(String(400), nullable=True)
    external_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    external_fetched_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    aliases: Mapped[list["MedicineAlias"]] = relationship(
        back_populates="medicine",
        cascade="all, delete-orphan",
        order_by="MedicineAlias.id",
    )


class MedicineAlias(Base):
    __tablename__ = "medicine_aliases"

    id: Mapped[int] = mapped_column(primary_key=True)
    medicine_id: Mapped[int] = mapped_column(
        ForeignKey("medicines.id", ondelete="CASCADE"), index=True
    )

    alias: Mapped[str] = mapped_column(String(160))
    # Lowercase, punctuation-free form used for matching.
    alias_key: Mapped[str] = mapped_column(String(160), index=True)
    # generic | brand | ingredient
    kind: Mapped[str] = mapped_column(String(20), default="brand")

    medicine: Mapped[Medicine] = relationship(back_populates="aliases")
