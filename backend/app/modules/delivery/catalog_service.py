"""Catalogue, availability and inventory services (Phase 7B).

The catalogue is the shared Phase 4 ``medicines`` table. A pharmacy stocks one
or more sellable SKUs per catalogue medicine (brand, strength, formulation) in
``pharmacy_inventory``; availability is therefore calculated from inventory rows
rather than duplicated medicine records.

All pharmacy, stock, price and delivery-estimate data is simulated. The queries
here never present a stock level as a live pharmacy guarantee.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from sqlalchemy import String, case, cast, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.config import settings
from app.models import Medicine, MedicineAlias
from app.modules.delivery.models import Pharmacy, PharmacyInventory
from app.utils.geo import haversine_km  # re-exported for existing callers/tests

# Prototype estimates only. They are deliberately simple and clearly labelled in
# API responses; a real implementation would use a routing/delivery provider.
TRAVEL_MINUTES_PER_KM = 4.0
DEFAULT_TRAVEL_MINUTES = 20


class InventoryNotFound(LookupError):
    """The pharmacy or medicine does not exist (or the pharmacy is inactive)."""


class InventoryConflict(ValueError):
    """The requested stock level conflicts with reserved stock."""


@dataclass(frozen=True)
class MedicineAvailabilitySummary:
    pharmacy_count: int = 0
    lowest_price: Optional[float] = None
    prescription_required: bool = False


@dataclass
class PharmacyMatch:
    """One pharmacy that can supply every requested medicine."""

    pharmacy: Pharmacy
    items: list[PharmacyInventory]
    total_price: float
    distance_km: Optional[float]
    estimated_minutes: int
    can_meet_delivery_target: bool
    within_service_radius: Optional[bool]


# ---------------------------------------------------------------------------
# Catalogue
# ---------------------------------------------------------------------------


def search_medicines(
    db: Session, *, search: Optional[str] = None, limit: int = 30
) -> list[Medicine]:
    """Search the shared catalogue by generic name, brand alias, slug or strength."""
    statement = select(Medicine).options(selectinload(Medicine.aliases))
    if search and search.strip():
        term = f"%{search.strip()}%"
        statement = statement.where(
            or_(
                Medicine.generic_name.ilike(term),
                Medicine.slug.ilike(term),
                Medicine.aliases.any(MedicineAlias.alias.ilike(term)),
                cast(Medicine.strengths, String).ilike(term),
                cast(Medicine.forms, String).ilike(term),
            )
        )
    statement = statement.order_by(Medicine.generic_name, Medicine.id).limit(limit)
    return list(db.scalars(statement).all())


def get_medicine(db: Session, medicine_id: int) -> Optional[Medicine]:
    """Load one catalogue medicine with its aliases."""
    return db.scalar(
        select(Medicine)
        .where(Medicine.id == medicine_id)
        .options(selectinload(Medicine.aliases))
    )


def availability_summaries(
    db: Session, medicine_ids: list[int]
) -> dict[int, MedicineAvailabilitySummary]:
    """Return in-stock pharmacy counts and lowest prices for catalogue cards."""
    if not medicine_ids:
        return {}

    statement = (
        select(
            PharmacyInventory.medicine_id,
            func.count(func.distinct(PharmacyInventory.pharmacy_id)),
            func.min(PharmacyInventory.price),
            func.max(
                case((PharmacyInventory.prescription_required.is_(True), 1), else_=0)
            ),
        )
        .join(Pharmacy, Pharmacy.id == PharmacyInventory.pharmacy_id)
        .where(
            PharmacyInventory.medicine_id.in_(medicine_ids),
            PharmacyInventory.is_available.is_(True),
            PharmacyInventory.stock_quantity > PharmacyInventory.reserved_quantity,
            Pharmacy.is_active.is_(True),
        )
        .group_by(PharmacyInventory.medicine_id)
    )

    summaries: dict[int, MedicineAvailabilitySummary] = {}
    for medicine_id, pharmacy_count, lowest_price, prescription_required in db.execute(
        statement
    ).all():
        summaries[medicine_id] = MedicineAvailabilitySummary(
            pharmacy_count=int(pharmacy_count or 0),
            lowest_price=float(lowest_price) if lowest_price is not None else None,
            prescription_required=bool(prescription_required),
        )
    return summaries


# ---------------------------------------------------------------------------
# Availability and matching
# ---------------------------------------------------------------------------


def available_inventory_rows(
    db: Session, medicine_id: int, *, postal_code: Optional[str] = None
) -> list[tuple[PharmacyInventory, Pharmacy]]:
    """Return active pharmacies with sellable stock for one catalogue medicine."""
    statement = (
        select(PharmacyInventory, Pharmacy)
        .join(Pharmacy, Pharmacy.id == PharmacyInventory.pharmacy_id)
        .options(selectinload(PharmacyInventory.medicine))
        .where(
            PharmacyInventory.medicine_id == medicine_id,
            PharmacyInventory.is_available.is_(True),
            PharmacyInventory.stock_quantity > PharmacyInventory.reserved_quantity,
            Pharmacy.is_active.is_(True),
        )
    )
    if postal_code:
        statement = statement.where(Pharmacy.pincode == postal_code)
    statement = statement.order_by(Pharmacy.name, PharmacyInventory.price)
    return list(db.execute(statement).all())


def distance_km(
    pharmacy: Pharmacy,
    *,
    latitude: Optional[float] = None,
    longitude: Optional[float] = None,
) -> Optional[float]:
    """Straight-line distance when both the pharmacy and customer are located."""
    if (
        latitude is None
        or longitude is None
        or pharmacy.latitude is None
        or pharmacy.longitude is None
    ):
        return None
    return round(
        haversine_km(latitude, longitude, pharmacy.latitude, pharmacy.longitude), 2
    )


def estimated_minutes(pharmacy: Pharmacy, distance: Optional[float]) -> int:
    """Simulated preparation + travel estimate, never a live delivery promise."""
    travel = (
        round(distance * TRAVEL_MINUTES_PER_KM)
        if distance is not None
        else DEFAULT_TRAVEL_MINUTES
    )
    return max(pharmacy.avg_prep_minutes + travel, 1)


def within_service_radius(
    pharmacy: Pharmacy, distance: Optional[float]
) -> Optional[bool]:
    if distance is None:
        return None
    return distance <= pharmacy.service_radius_km


def rank_pharmacies(
    db: Session,
    medicine_ids: list[int],
    *,
    postal_code: Optional[str] = None,
    latitude: Optional[float] = None,
    longitude: Optional[float] = None,
) -> list[PharmacyMatch]:
    """Find pharmacies that can supply every requested medicine.

    One cheapest in-stock SKU is selected per medicine per pharmacy. Only
    pharmacies with every requested medicine are returned. Results are sorted by
    straight-line distance (when supplied), then simulated ETA and total price.
    """
    requested = list(dict.fromkeys(medicine_ids))
    if not requested:
        return []

    grouped: dict[int, dict[int, PharmacyInventory]] = {}
    pharmacies: dict[int, Pharmacy] = {}

    for medicine_id in requested:
        for inventory, pharmacy in available_inventory_rows(
            db, medicine_id, postal_code=postal_code
        ):
            pharmacies[pharmacy.id] = pharmacy
            by_medicine = grouped.setdefault(pharmacy.id, {})
            current = by_medicine.get(medicine_id)
            candidate_key = (float(inventory.price), -inventory.available_quantity)
            if current is None or candidate_key < (
                float(current.price),
                -current.available_quantity,
            ):
                by_medicine[medicine_id] = inventory

    required = set(requested)
    matches: list[PharmacyMatch] = []
    for pharmacy_id, by_medicine in grouped.items():
        if not required.issubset(by_medicine):
            continue
        pharmacy = pharmacies[pharmacy_id]
        items = [by_medicine[medicine_id] for medicine_id in requested]
        distance = distance_km(
            pharmacy, latitude=latitude, longitude=longitude
        )
        eta = estimated_minutes(pharmacy, distance)
        matches.append(
            PharmacyMatch(
                pharmacy=pharmacy,
                items=items,
                total_price=round(sum(float(item.price) for item in items), 2),
                distance_km=distance,
                estimated_minutes=eta,
                can_meet_delivery_target=eta <= settings.delivery_target_minutes,
                within_service_radius=within_service_radius(pharmacy, distance),
            )
        )

    def sort_key(match: PharmacyMatch) -> tuple:
        return (
            match.distance_km is None,
            match.distance_km if match.distance_km is not None else 0.0,
            match.estimated_minutes,
            match.total_price,
            match.pharmacy.name,
        )

    return sorted(matches, key=sort_key)


# ---------------------------------------------------------------------------
# Pharmacy inventory management
# ---------------------------------------------------------------------------


def pharmacy_inventory_rows(
    db: Session, pharmacy_id: int
) -> list[tuple[PharmacyInventory, Medicine]]:
    """Return every inventory row for one pharmacy, including unavailable stock."""
    statement = (
        select(PharmacyInventory, Medicine)
        .join(Medicine, Medicine.id == PharmacyInventory.medicine_id)
        .where(PharmacyInventory.pharmacy_id == pharmacy_id)
        .order_by(Medicine.generic_name, PharmacyInventory.strength, PharmacyInventory.id)
    )
    return list(db.execute(statement).all())


def find_inventory(
    db: Session, pharmacy_id: int, medicine_id: int, *, sku: Optional[str] = None
) -> Optional[PharmacyInventory]:
    statement = select(PharmacyInventory).where(
        PharmacyInventory.pharmacy_id == pharmacy_id,
        PharmacyInventory.medicine_id == medicine_id,
    )
    if sku:
        statement = statement.where(PharmacyInventory.sku == sku)
    return db.scalar(statement.order_by(PharmacyInventory.id))


def _default_sku(pharmacy: Pharmacy, medicine: Medicine) -> str:
    return f"{pharmacy.code}-{medicine.slug}".upper()[:60]


def upsert_inventory(
    db: Session,
    pharmacy_id: int,
    medicine_id: int,
    *,
    stock_quantity: int,
    price: float,
    sku: Optional[str] = None,
    brand: Optional[str] = None,
    strength: Optional[str] = None,
    formulation: Optional[str] = None,
    prescription_required: Optional[bool] = None,
    is_available: Optional[bool] = None,
) -> PharmacyInventory:
    """Create or update one pharmacy inventory row.

    ``sku`` selects a specific sellable SKU when a pharmacy stocks several
    strengths of the same catalogue medicine. Without it, the oldest matching
    row is updated; if none exists a simulated SKU is created.
    """
    pharmacy = db.get(Pharmacy, pharmacy_id)
    if pharmacy is None or not pharmacy.is_active:
        raise InventoryNotFound("Active pharmacy not found.")
    medicine = db.get(Medicine, medicine_id)
    if medicine is None:
        raise InventoryNotFound("Medicine not found.")

    item = find_inventory(db, pharmacy_id, medicine_id, sku=sku)
    if item is None:
        strengths = list(medicine.strengths or [])
        forms = list(medicine.forms or [])
        item = PharmacyInventory(
            pharmacy_id=pharmacy.id,
            medicine_id=medicine.id,
            sku=sku or _default_sku(pharmacy, medicine),
            brand=(brand or medicine.generic_name)[:120],
            strength=(strength or (strengths[0] if strengths else ""))[:40],
            formulation=(formulation or (forms[0] if forms else ""))[:40],
            stock_quantity=0,
            reserved_quantity=0,
            prescription_required=bool(prescription_required),
            is_available=True if is_available is None else is_available,
        )
        db.add(item)

    if stock_quantity < item.reserved_quantity:
        raise InventoryConflict(
            "Stock quantity cannot be lower than the reserved quantity "
            f"({item.reserved_quantity})."
        )

    item.stock_quantity = stock_quantity
    item.price = price
    if brand is not None:
        item.brand = brand
    if strength is not None:
        item.strength = strength
    if formulation is not None:
        item.formulation = formulation
    if prescription_required is not None:
        item.prescription_required = prescription_required
    if is_available is not None:
        item.is_available = is_available

    db.commit()
    db.refresh(item)
    return item
