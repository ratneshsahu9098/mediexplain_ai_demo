"""Delivery foundation models (Phase 7A).

These tables are deliberately separate from report analysis and AI/RAG data. The
module shares the existing ``users`` and ``medicines`` tables: a pharmacy sells a
specific sellable SKU (brand, strength, formulation) that points at a catalogue
medicine row.

Every pharmacy, stock level and delivery estimate in the prototype is simulated
demonstration data. ``Pharmacy.is_simulated`` and
``PharmacyInventory.is_simulated`` make that explicit in the database so an API
can never accidentally present seed data as a real business.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional
from uuid import uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.user import utcnow


def new_order_reference() -> str:
    """Human-readable prototype order reference (not a real payment id)."""
    return f"MED-{uuid4().hex[:12].upper()}"


class DeliveryAddress(Base):
    __tablename__ = "delivery_addresses"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )

    label: Mapped[str] = mapped_column(String(40), default="Home")
    recipient_name: Mapped[str] = mapped_column(String(120), default="")
    phone: Mapped[str] = mapped_column(String(20), default="")
    address_line: Mapped[str] = mapped_column(String(300))
    landmark: Mapped[str] = mapped_column(String(160), default="")
    city: Mapped[str] = mapped_column(String(80), default="Bhopal")
    pincode: Mapped[str] = mapped_column(String(10), default="")
    latitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    longitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    user: Mapped["User"] = relationship(  # noqa: F821
        back_populates="delivery_addresses"
    )
    orders: Mapped[list["DeliveryOrder"]] = relationship(back_populates="address")


class Pharmacy(Base):
    __tablename__ = "pharmacies"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(60), unique=True, index=True)

    name: Mapped[str] = mapped_column(String(160))
    phone: Mapped[str] = mapped_column(String(20), default="")
    address: Mapped[str] = mapped_column(String(300), default="")
    landmark: Mapped[str] = mapped_column(String(160), default="")
    city: Mapped[str] = mapped_column(String(80), default="Bhopal")
    pincode: Mapped[str] = mapped_column(String(10), default="")
    latitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    longitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    # Always true for the prototype seed set. Kept in the table so real
    # pharmacies can be added later without losing the disclosure.
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True)
    avg_prep_minutes: Mapped[int] = mapped_column(Integer, default=15)
    service_radius_km: Mapped[float] = mapped_column(Float, default=5.0)
    opening_hours: Mapped[str] = mapped_column(String(60), default="09:00-23:00")

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    staff: Mapped[list["User"]] = relationship(  # noqa: F821
        back_populates="pharmacy",
        foreign_keys="User.pharmacy_id",
    )
    inventory_items: Mapped[list["PharmacyInventory"]] = relationship(
        back_populates="pharmacy",
        cascade="all, delete-orphan",
        order_by="PharmacyInventory.id",
    )
    orders: Mapped[list["DeliveryOrder"]] = relationship(back_populates="pharmacy")


class PharmacyInventory(Base):
    """A sellable SKU at one pharmacy.

    ``stock_quantity`` is the physical count and ``reserved_quantity`` is the part
    already promised to orders. Later phases must reserve stock in the same
    transaction that confirms an order, checked against the difference.
    """

    __tablename__ = "pharmacy_inventory"
    __table_args__ = (
        UniqueConstraint("pharmacy_id", "sku", name="uq_pharmacy_inventory_sku"),
        CheckConstraint("stock_quantity >= 0", name="ck_inventory_stock_non_negative"),
        CheckConstraint(
            "reserved_quantity >= 0", name="ck_inventory_reserved_non_negative"
        ),
        CheckConstraint(
            "reserved_quantity <= stock_quantity",
            name="ck_inventory_reserved_within_stock",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    pharmacy_id: Mapped[int] = mapped_column(
        ForeignKey("pharmacies.id", ondelete="CASCADE"), index=True
    )
    medicine_id: Mapped[int] = mapped_column(
        ForeignKey("medicines.id", ondelete="CASCADE"), index=True
    )

    # Pharmacy-specific sellable identity. One catalogue medicine can have
    # several strength/formulation SKUs at the same pharmacy.
    sku: Mapped[str] = mapped_column(String(60))
    brand: Mapped[str] = mapped_column(String(120), default="")
    strength: Mapped[str] = mapped_column(String(40), default="")
    formulation: Mapped[str] = mapped_column(String(40), default="")

    stock_quantity: Mapped[int] = mapped_column(Integer, default=0)
    reserved_quantity: Mapped[int] = mapped_column(Integer, default=0)
    price: Mapped[float] = mapped_column(Numeric(10, 2, asdecimal=False), default=0)

    # Dispensing policy is explicit per SKU. The medicine catalogue itself has no
    # prescription flag, so the pharmacy decides which products need a review.
    prescription_required: Mapped[bool] = mapped_column(Boolean, default=False)
    is_available: Mapped[bool] = mapped_column(Boolean, default=True)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True)

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    pharmacy: Mapped[Pharmacy] = relationship(back_populates="inventory_items")
    medicine: Mapped["Medicine"] = relationship()  # noqa: F821
    order_items: Mapped[list["OrderItem"]] = relationship(
        back_populates="inventory_item"
    )

    @property
    def available_quantity(self) -> int:
        return max(self.stock_quantity - self.reserved_quantity, 0)


class Prescription(Base):
    __tablename__ = "prescriptions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )

    # Private storage path (never a public static URL). Phase 7C adds the upload
    # endpoint and short-lived authenticated download links.
    file_path: Mapped[str] = mapped_column(String(500))
    original_filename: Mapped[str] = mapped_column(String(255), default="prescription")
    mime_type: Mapped[str] = mapped_column(String(100), default="")
    file_size: Mapped[int] = mapped_column(Integer, default=0)
    file_hash: Mapped[str] = mapped_column(String(64), default="", index=True)

    status: Mapped[str] = mapped_column(String(30), default="PENDING", index=True)
    reviewed_by: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    review_notes: Mapped[str] = mapped_column(Text, default="")
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Short-lived download links are generated later from this expiry.
    expires_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    user: Mapped["User"] = relationship(  # noqa: F821
        back_populates="prescriptions", foreign_keys=[user_id]
    )
    reviewer: Mapped[Optional["User"]] = relationship(  # noqa: F821
        foreign_keys=[reviewed_by]
    )
    orders: Mapped[list["DeliveryOrder"]] = relationship(back_populates="prescription")


class DeliveryOrder(Base):
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    reference: Mapped[str] = mapped_column(
        String(40), unique=True, index=True, default=new_order_reference
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    address_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("delivery_addresses.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    pharmacy_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("pharmacies.id", ondelete="SET NULL"), nullable=True, index=True
    )
    prescription_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("prescriptions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    status: Mapped[str] = mapped_column(String(30), default="PENDING", index=True)
    prescription_required: Mapped[bool] = mapped_column(Boolean, default=False)
    subtotal: Mapped[float] = mapped_column(Numeric(10, 2, asdecimal=False), default=0)
    delivery_fee: Mapped[float] = mapped_column(
        Numeric(10, 2, asdecimal=False), default=0
    )
    total: Mapped[float] = mapped_column(Numeric(10, 2, asdecimal=False), default=0)
    notes: Mapped[str] = mapped_column(Text, default="")

    # Service goal, not a guarantee (prototype default: 60 minutes).
    estimated_minutes: Mapped[int] = mapped_column(Integer, default=60)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
    accepted_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    delivered_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    customer: Mapped["User"] = relationship(  # noqa: F821
        back_populates="orders", foreign_keys=[user_id]
    )
    address: Mapped[Optional[DeliveryAddress]] = relationship(back_populates="orders")
    pharmacy: Mapped[Optional[Pharmacy]] = relationship(back_populates="orders")
    prescription: Mapped[Optional[Prescription]] = relationship(back_populates="orders")

    items: Mapped[list["OrderItem"]] = relationship(
        back_populates="order",
        cascade="all, delete-orphan",
        order_by="OrderItem.id",
    )
    pharmacist_reviews: Mapped[list["PharmacistReview"]] = relationship(
        back_populates="order",
        cascade="all, delete-orphan",
        order_by="PharmacistReview.id",
    )
    delivery_assignment: Mapped[Optional["DeliveryAssignment"]] = relationship(
        back_populates="order",
        cascade="all, delete-orphan",
        uselist=False,
    )
    tracking_events: Mapped[list["DeliveryTracking"]] = relationship(
        back_populates="order",
        cascade="all, delete-orphan",
        order_by="DeliveryTracking.id",
    )
    payments: Mapped[list["Payment"]] = relationship(
        back_populates="order",
        cascade="all, delete-orphan",
        order_by="Payment.id",
    )
    status_history: Mapped[list["OrderStatusHistory"]] = relationship(
        back_populates="order",
        cascade="all, delete-orphan",
        order_by="OrderStatusHistory.id",
    )


class OrderItem(Base):
    __tablename__ = "order_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_order_item_quantity_positive"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"), index=True
    )
    medicine_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("medicines.id", ondelete="SET NULL"), nullable=True, index=True
    )
    inventory_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("pharmacy_inventory.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # Snapshots keep the receipt readable if a catalogue row changes later.
    medicine_name: Mapped[str] = mapped_column(String(160), default="")
    brand: Mapped[str] = mapped_column(String(120), default="")
    strength: Mapped[str] = mapped_column(String(40), default="")
    formulation: Mapped[str] = mapped_column(String(40), default="")
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    unit_price: Mapped[float] = mapped_column(Numeric(10, 2, asdecimal=False), default=0)
    line_total: Mapped[float] = mapped_column(Numeric(10, 2, asdecimal=False), default=0)

    order: Mapped[DeliveryOrder] = relationship(back_populates="items")
    medicine: Mapped[Optional["Medicine"]] = relationship()  # noqa: F821
    inventory_item: Mapped[Optional[PharmacyInventory]] = relationship(
        back_populates="order_items"
    )


class PharmacistReview(Base):
    __tablename__ = "pharmacist_reviews"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"), index=True
    )
    pharmacist_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    decision: Mapped[str] = mapped_column(String(20))
    notes: Mapped[str] = mapped_column(Text, default="")
    reviewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )

    order: Mapped[DeliveryOrder] = relationship(back_populates="pharmacist_reviews")
    pharmacist: Mapped[Optional["User"]] = relationship(  # noqa: F821
        back_populates="pharmacist_reviews", foreign_keys=[pharmacist_id]
    )


class DeliveryAssignment(Base):
    __tablename__ = "delivery_assignments"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"), unique=True, index=True
    )
    rider_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    rider_name: Mapped[str] = mapped_column(String(120), default="")
    rider_phone: Mapped[str] = mapped_column(String(20), default="")
    status: Mapped[str] = mapped_column(String(30), default="ASSIGNED", index=True)

    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )
    picked_up_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    delivered_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    order: Mapped[DeliveryOrder] = relationship(back_populates="delivery_assignment")
    rider: Mapped[Optional["User"]] = relationship(  # noqa: F821
        back_populates="rider_assignments", foreign_keys=[rider_id]
    )


class DeliveryTracking(Base):
    __tablename__ = "delivery_tracking"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[str] = mapped_column(String(30))
    latitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    longitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    order: Mapped[DeliveryOrder] = relationship(back_populates="tracking_events")


class Payment(Base):
    """Prototype payment record.

    No card number, CVV or expiry is ever stored. ``transaction_ref`` is a demo
    reference; a compliant payment provider will own real credentials later.
    """

    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"), index=True
    )
    provider: Mapped[str] = mapped_column(String(60), default="demo")
    method: Mapped[str] = mapped_column(String(40), default="demo")
    amount: Mapped[float] = mapped_column(Numeric(10, 2, asdecimal=False), default=0)
    status: Mapped[str] = mapped_column(String(30), default="PENDING", index=True)
    transaction_ref: Mapped[str] = mapped_column(String(120), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    order: Mapped[DeliveryOrder] = relationship(back_populates="payments")


class OrderStatusHistory(Base):
    __tablename__ = "order_status_history"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"), index=True
    )
    old_status: Mapped[str] = mapped_column(String(30), default="")
    new_status: Mapped[str] = mapped_column(String(30))
    changed_by: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    changed_by_role: Mapped[str] = mapped_column(String(20), default="")
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    order: Mapped[DeliveryOrder] = relationship(back_populates="status_history")
    actor: Mapped[Optional["User"]] = relationship(foreign_keys=[changed_by])  # noqa: F821
