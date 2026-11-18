"""Pydantic schemas for the delivery foundation (Phase 7A).

Only the pharmacy endpoints are exposed in this phase. The remaining read models
describe the tables added here and are reused by phases 7B-7F.
"""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import UTCDateTime

SIMULATED_DATA_DISCLAIMER = (
    "All pharmacies, stock levels, prices and delivery estimates shown here are "
    "simulated demonstration data for a college prototype. They are not real "
    "businesses or live availability, and the 60-minute target is a service goal, "
    "not a guarantee."
)


class PharmacyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    phone: str
    address: str
    landmark: str
    city: str
    pincode: str
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    is_active: bool
    is_simulated: bool
    avg_prep_minutes: int
    service_radius_km: float
    opening_hours: str


class PharmacyListOut(BaseModel):
    pharmacies: list[PharmacyOut]
    count: int
    simulated: bool
    simulated_data_disclaimer: str = SIMULATED_DATA_DISCLAIMER
    delivery_target_minutes: int = 60


class StaffUserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    role: str
    phone: str
    pharmacy_id: Optional[int] = None


class PharmacyProfileOut(BaseModel):
    user: StaffUserOut
    pharmacy: PharmacyOut
    simulated: bool
    simulated_data_disclaimer: str = SIMULATED_DATA_DISCLAIMER


# --- Foundation read models (used from Phase 7B onwards) -------------------


class DeliveryAddressOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    label: str
    recipient_name: str
    phone: str
    address_line: str
    landmark: str
    city: str
    pincode: str
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    is_default: bool
    created_at: UTCDateTime


class PharmacyInventoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    pharmacy_id: int
    medicine_id: int
    sku: str
    brand: str
    strength: str
    formulation: str
    stock_quantity: int
    reserved_quantity: int
    available_quantity: int
    price: float
    prescription_required: bool
    is_available: bool
    is_simulated: bool
    updated_at: UTCDateTime


class PrescriptionOut(BaseModel):
    """Owner-facing prescription metadata. ``file_path`` is never serialised."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    original_filename: str
    mime_type: str
    file_size: int
    status: str
    review_notes: str
    uploaded_at: UTCDateTime
    reviewed_at: Optional[UTCDateTime] = None
    expires_at: Optional[UTCDateTime] = None


class OrderItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    medicine_id: Optional[int] = None
    inventory_id: Optional[int] = None
    medicine_name: str
    brand: str
    strength: str
    formulation: str
    quantity: int
    unit_price: float
    line_total: float


class OrderStatusHistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    old_status: str
    new_status: str
    changed_by: Optional[int] = None
    changed_by_role: str
    note: str
    created_at: UTCDateTime


class DeliveryTrackingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: str
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    note: str
    created_at: UTCDateTime


class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    reference: str
    user_id: int
    address_id: Optional[int] = None
    pharmacy_id: Optional[int] = None
    prescription_id: Optional[int] = None
    status: str
    prescription_required: bool
    subtotal: float
    delivery_fee: float
    total: float
    notes: str
    estimated_minutes: int
    created_at: UTCDateTime
    updated_at: UTCDateTime
    accepted_at: Optional[UTCDateTime] = None
    delivered_at: Optional[UTCDateTime] = None
    items: list[OrderItemOut] = Field(default_factory=list)
