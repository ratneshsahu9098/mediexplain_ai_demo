"""User account model."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING, Optional

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:  # pragma: no cover - typing only
    from app.modules.delivery.models import (
        DeliveryAddress,
        DeliveryAssignment,
        DeliveryOrder,
        PharmacistReview,
        Prescription,
    )


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)

    # Delivery module fields. ``customer`` keeps every existing account valid.
    role: Mapped[str] = mapped_column(
        String(20), default="customer", server_default="customer", index=True
    )
    phone: Mapped[str] = mapped_column(String(20), default="", server_default="")
    # Pharmacy staff are linked to exactly one pharmacy; customers/riders/admins
    # leave this empty.
    pharmacy_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey(
            "pharmacies.id",
            ondelete="SET NULL",
            name="fk_users_pharmacy_id_pharmacies",
        ),
        nullable=True,
        index=True,
    )

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    reports: Mapped[list["Report"]] = relationship(  # noqa: F821
        back_populates="owner",
        cascade="all, delete-orphan",
    )
    pharmacy: Mapped[Optional["Pharmacy"]] = relationship(  # noqa: F821
        back_populates="staff",
        foreign_keys=[pharmacy_id],
    )

    delivery_addresses: Mapped[list["DeliveryAddress"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        order_by="DeliveryAddress.id",
    )
    prescriptions: Mapped[list["Prescription"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        order_by="Prescription.id",
        foreign_keys="Prescription.user_id",
    )
    orders: Mapped[list["DeliveryOrder"]] = relationship(
        back_populates="customer",
        cascade="all, delete-orphan",
        order_by="DeliveryOrder.id",
    )
    pharmacist_reviews: Mapped[list["PharmacistReview"]] = relationship(
        back_populates="pharmacist",
        foreign_keys="PharmacistReview.pharmacist_id",
    )
    rider_assignments: Mapped[list["DeliveryAssignment"]] = relationship(
        back_populates="rider",
        foreign_keys="DeliveryAssignment.rider_id",
    )
