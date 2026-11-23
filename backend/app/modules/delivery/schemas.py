"""Pydantic schemas for the delivery module (Phases 7A-7B).

Phase 7A exposes the pharmacy endpoints. Phase 7B adds the medicine catalogue,
per-pharmacy availability, inventory management and pharmacy matching models.
The remaining read models describe the order tables and are reused by phases
7C-7F.
"""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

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


# --- Phase 7B: catalogue, availability and inventory ------------------------


class CatalogMedicineOut(BaseModel):
    """Catalogue card shown before a customer chooses a pharmacy."""

    id: int
    slug: str
    generic_name: str
    brand_names: list[str] = Field(default_factory=list)
    strengths: list[str] = Field(default_factory=list)
    forms: list[str] = Field(default_factory=list)
    verified: bool = False
    in_stock_pharmacies: int = 0
    lowest_price: Optional[float] = None
    prescription_required: bool = False


class CatalogListOut(BaseModel):
    query: str = ""
    count: int
    results: list[CatalogMedicineOut]
    simulated: bool = True
    simulated_data_disclaimer: str = SIMULATED_DATA_DISCLAIMER


class PharmacyAvailabilityOut(BaseModel):
    """One sellable SKU at one active pharmacy."""

    pharmacy_id: int
    pharmacy_code: str
    pharmacy_name: str
    address: str
    landmark: str
    city: str
    pincode: str
    latitude: Optional[float] = None
    longitude: Optional[float] = None

    inventory_id: int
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
    is_simulated: bool

    distance_km: Optional[float] = None
    estimated_minutes: int
    can_meet_delivery_target: bool
    within_service_radius: Optional[bool] = None


class AvailabilityOut(BaseModel):
    medicine: CatalogMedicineOut
    offers: list[PharmacyAvailabilityOut]
    count: int
    postal_code: Optional[str] = None
    delivery_target_minutes: int
    simulated: bool = True
    simulated_data_disclaimer: str = SIMULATED_DATA_DISCLAIMER


class PharmacyInventoryItemOut(BaseModel):
    inventory_id: int
    medicine_id: int
    generic_name: str
    slug: str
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


class PharmacyInventoryOut(BaseModel):
    pharmacy_id: int
    pharmacy_code: str
    pharmacy_name: str
    city: str
    pincode: str
    is_simulated: bool
    items: list[PharmacyInventoryItemOut]
    count: int
    simulated_data_disclaimer: str = SIMULATED_DATA_DISCLAIMER


class InventoryUpdate(BaseModel):
    """Stock and price update for one pharmacy SKU.

    Optional identity fields let a pharmacy add a SKU that is not in the seed set.
    """

    stock_quantity: int = Field(ge=0, le=100_000)
    price: float = Field(ge=0, le=1_000_000)
    sku: Optional[str] = Field(default=None, max_length=60)
    brand: Optional[str] = Field(default=None, max_length=120)
    strength: Optional[str] = Field(default=None, max_length=40)
    formulation: Optional[str] = Field(default=None, max_length=40)
    prescription_required: Optional[bool] = None
    is_available: Optional[bool] = None


class InventoryUpdateOut(BaseModel):
    message: str = "Inventory updated."
    pharmacy_id: int
    medicine_id: int
    inventory_id: int
    sku: str
    stock_quantity: int
    reserved_quantity: int
    available_quantity: int
    price: float
    is_simulated: bool
    simulated_data_disclaimer: str = SIMULATED_DATA_DISCLAIMER


class MatchingRequest(BaseModel):
    medicine_ids: list[int] = Field(min_length=1, max_length=30)
    postal_code: Optional[str] = Field(
        default=None, min_length=6, max_length=10, pattern=r"^\d{6,10}$"
    )
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)

    @model_validator(mode="after")
    def _coordinates_must_be_supplied_together(self) -> "MatchingRequest":
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("latitude and longitude must be supplied together")
        return self


class MatchingItemOut(BaseModel):
    medicine_id: int
    generic_name: str
    inventory_id: int
    sku: str
    brand: str
    strength: str
    formulation: str
    available_quantity: int
    price: float


class PharmacyMatchOut(BaseModel):
    pharmacy_id: int
    pharmacy_code: str
    pharmacy_name: str
    address: str
    landmark: str
    city: str
    pincode: str
    latitude: Optional[float] = None
    longitude: Optional[float] = None

    items: list[MatchingItemOut]
    total_price: float
    distance_km: Optional[float] = None
    estimated_minutes: int
    can_meet_delivery_target: bool
    within_service_radius: Optional[bool] = None
    is_simulated: bool


class MatchingResponse(BaseModel):
    requested_medicine_ids: list[int]
    results: list[PharmacyMatchOut]
    count: int
    delivery_target_minutes: int
    delivery_fee: float = 0
    simulated: bool = True
    simulated_data_disclaimer: str = SIMULATED_DATA_DISCLAIMER


# --- Phase 7C: addresses, demo checkout and order history -------------------


class AddressCreate(BaseModel):
    """Customer address captured during demo checkout."""

    label: str = Field(default="Home", max_length=40)
    recipient_name: str = Field(min_length=1, max_length=120)
    phone: str = Field(min_length=6, max_length=20)
    address_line: str = Field(min_length=3, max_length=300)
    landmark: str = Field(default="", max_length=160)
    city: str = Field(default="Bhopal", max_length=80)
    pincode: str = Field(min_length=6, max_length=10, pattern=r"^\d{6,10}$")
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)
    is_default: bool = False

    @model_validator(mode="after")
    def _coordinates_must_be_supplied_together(self) -> "AddressCreate":
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("latitude and longitude must be supplied together")
        return self


class CheckoutItemIn(BaseModel):
    """One sellable SKU chosen from a pharmacy availability or matching result."""

    inventory_id: int = Field(ge=1)
    quantity: int = Field(default=1, ge=1, le=20)


class CheckoutRequest(BaseModel):
    pharmacy_id: int = Field(ge=1)
    items: list[CheckoutItemIn] = Field(min_length=1, max_length=30)
    address_id: Optional[int] = Field(default=None, ge=1)
    address: Optional[AddressCreate] = None
    notes: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def _exactly_one_address_source(self) -> "CheckoutRequest":
        if (self.address_id is None) == (self.address is None):
            raise ValueError("provide exactly one of address_id or address")
        return self


class OrderDetailOut(OrderOut):
    pharmacy: Optional[PharmacyOut] = None
    address: Optional[DeliveryAddressOut] = None
    tracking_events: list[DeliveryTrackingOut] = Field(default_factory=list)
    status_history: list[OrderStatusHistoryOut] = Field(default_factory=list)
    payment_status: str = ""
    can_meet_delivery_target: bool = False
    simulated: bool = True
    simulated_data_disclaimer: str = SIMULATED_DATA_DISCLAIMER


class OrderListOut(BaseModel):
    orders: list[OrderDetailOut]
    count: int
    simulated: bool = True
    simulated_data_disclaimer: str = SIMULATED_DATA_DISCLAIMER
