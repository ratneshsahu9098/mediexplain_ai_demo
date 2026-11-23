"""Medicine catalogue, availability and inventory APIs (Phase 7B).

Customers can search the shared catalogue, compare simulated pharmacy stock and
prices, and ask which pharmacies can supply a set of medicines. Pharmacy staff
can update stock and prices for their own pharmacy only.

Every pharmacy, stock level, price and delivery estimate here is simulated
demonstration data. The update endpoint is a prototype and must not be treated as
a real inventory system without proper operational controls.
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.config import settings
from app.core.deps import get_current_user, require_roles
from app.core.roles import ROLE_ADMIN, ROLE_PHARMACY
from app.database import get_db
from app.models import Medicine, User
from app.modules.delivery import catalog_service
from app.modules.delivery.models import Pharmacy, PharmacyInventory
from app.modules.delivery.schemas import (
    SIMULATED_DATA_DISCLAIMER,
    AvailabilityOut,
    CatalogListOut,
    CatalogMedicineOut,
    InventoryUpdate,
    InventoryUpdateOut,
    MatchingItemOut,
    MatchingRequest,
    MatchingResponse,
    PharmacyAvailabilityOut,
    PharmacyInventoryItemOut,
    PharmacyInventoryOut,
    PharmacyMatchOut,
)

router = APIRouter(prefix="/api/v1/delivery", tags=["delivery catalog"])


def _brand_names(medicine: Medicine) -> list[str]:
    return [alias.alias for alias in medicine.aliases if alias.kind == "brand"]


def _catalog_item(
    medicine: Medicine,
    summary: catalog_service.MedicineAvailabilitySummary | None = None,
) -> CatalogMedicineOut:
    summary = summary or catalog_service.MedicineAvailabilitySummary()
    return CatalogMedicineOut(
        id=medicine.id,
        slug=medicine.slug,
        generic_name=medicine.generic_name,
        brand_names=_brand_names(medicine),
        strengths=list(medicine.strengths or []),
        forms=list(medicine.forms or []),
        verified=medicine.verified,
        in_stock_pharmacies=summary.pharmacy_count,
        lowest_price=summary.lowest_price,
        prescription_required=summary.prescription_required,
    )


def _availability_offer(
    inventory: PharmacyInventory,
    pharmacy: Pharmacy,
    *,
    latitude: Optional[float] = None,
    longitude: Optional[float] = None,
) -> PharmacyAvailabilityOut:
    distance = catalog_service.distance_km(
        pharmacy, latitude=latitude, longitude=longitude
    )
    eta = catalog_service.estimated_minutes(pharmacy, distance)
    return PharmacyAvailabilityOut(
        pharmacy_id=pharmacy.id,
        pharmacy_code=pharmacy.code,
        pharmacy_name=pharmacy.name,
        address=pharmacy.address,
        landmark=pharmacy.landmark,
        city=pharmacy.city,
        pincode=pharmacy.pincode,
        latitude=pharmacy.latitude,
        longitude=pharmacy.longitude,
        inventory_id=inventory.id,
        medicine_id=inventory.medicine_id,
        sku=inventory.sku,
        brand=inventory.brand,
        strength=inventory.strength,
        formulation=inventory.formulation,
        stock_quantity=inventory.stock_quantity,
        reserved_quantity=inventory.reserved_quantity,
        available_quantity=inventory.available_quantity,
        price=float(inventory.price),
        prescription_required=inventory.prescription_required,
        is_simulated=inventory.is_simulated or pharmacy.is_simulated,
        distance_km=distance,
        estimated_minutes=eta,
        can_meet_delivery_target=eta <= settings.delivery_target_minutes,
        within_service_radius=catalog_service.within_service_radius(
            pharmacy, distance
        ),
    )


@router.get("/catalog", response_model=CatalogListOut)
def catalog(
    search: Optional[str] = Query(
        default=None,
        max_length=100,
        description="Generic name, brand, alias, strength or formulation.",
    ),
    limit: int = Query(default=30, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CatalogListOut:
    """Search the shared medicine catalogue with simulated stock summaries."""
    del current_user  # any authenticated account may browse the catalogue
    medicines = catalog_service.search_medicines(db, search=search, limit=limit)
    summaries = catalog_service.availability_summaries(
        db, [medicine.id for medicine in medicines]
    )
    results = [_catalog_item(medicine, summaries.get(medicine.id)) for medicine in medicines]
    return CatalogListOut(
        query=(search or "").strip(),
        count=len(results),
        results=results,
        simulated=True,
        simulated_data_disclaimer=SIMULATED_DATA_DISCLAIMER,
    )


@router.get("/catalog/{medicine_id}", response_model=CatalogMedicineOut)
def medicine_detail(
    medicine_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CatalogMedicineOut:
    """Return one catalogue medicine with its simulated stock summary."""
    del current_user
    medicine = catalog_service.get_medicine(db, medicine_id)
    if medicine is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Medicine not found."
        )
    summary = catalog_service.availability_summaries(db, [medicine.id]).get(
        medicine.id
    )
    return _catalog_item(medicine, summary)


@router.get("/availability/{medicine_id}", response_model=AvailabilityOut)
def availability(
    medicine_id: int,
    postal_code: Optional[str] = Query(
        default=None,
        min_length=6,
        max_length=10,
        pattern=r"^\d{6,10}$",
        description="Filter to pharmacies with this postal code.",
    ),
    latitude: Optional[float] = Query(default=None, ge=-90, le=90),
    longitude: Optional[float] = Query(default=None, ge=-180, le=180),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AvailabilityOut:
    """Compare simulated stock and prices for one medicine across pharmacies."""
    del current_user
    if (latitude is None) != (longitude is None):
        raise HTTPException(
            status_code=422,
            detail="latitude and longitude must be supplied together.",
        )

    medicine = catalog_service.get_medicine(db, medicine_id)
    if medicine is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Medicine not found."
        )

    rows = catalog_service.available_inventory_rows(
        db, medicine_id, postal_code=postal_code
    )
    offers = [
        _availability_offer(
            inventory, pharmacy, latitude=latitude, longitude=longitude
        )
        for inventory, pharmacy in rows
    ]
    offers.sort(
        key=lambda offer: (
            offer.price,
            offer.distance_km is None,
            offer.distance_km if offer.distance_km is not None else 0.0,
            offer.pharmacy_name,
        )
    )
    summary = catalog_service.MedicineAvailabilitySummary(
        pharmacy_count=len({offer.pharmacy_id for offer in offers}),
        lowest_price=min((offer.price for offer in offers), default=None),
        prescription_required=any(offer.prescription_required for offer in offers),
    )
    return AvailabilityOut(
        medicine=_catalog_item(medicine, summary),
        offers=offers,
        count=len(offers),
        postal_code=postal_code,
        delivery_target_minutes=settings.delivery_target_minutes,
        simulated=True,
        simulated_data_disclaimer=SIMULATED_DATA_DISCLAIMER,
    )


@router.get(
    "/pharmacies/{pharmacy_id}/inventory", response_model=PharmacyInventoryOut
)
def pharmacy_inventory(
    pharmacy_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PharmacyInventoryOut:
    """List the simulated inventory held by one pharmacy."""
    del current_user
    pharmacy = db.get(Pharmacy, pharmacy_id)
    if pharmacy is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Pharmacy not found."
        )

    rows = catalog_service.pharmacy_inventory_rows(db, pharmacy_id)
    items = [
        PharmacyInventoryItemOut(
            inventory_id=inventory.id,
            medicine_id=medicine.id,
            generic_name=medicine.generic_name,
            slug=medicine.slug,
            sku=inventory.sku,
            brand=inventory.brand,
            strength=inventory.strength,
            formulation=inventory.formulation,
            stock_quantity=inventory.stock_quantity,
            reserved_quantity=inventory.reserved_quantity,
            available_quantity=inventory.available_quantity,
            price=float(inventory.price),
            prescription_required=inventory.prescription_required,
            is_available=inventory.is_available,
            is_simulated=inventory.is_simulated,
            updated_at=inventory.updated_at,
        )
        for inventory, medicine in rows
    ]
    return PharmacyInventoryOut(
        pharmacy_id=pharmacy.id,
        pharmacy_code=pharmacy.code,
        pharmacy_name=pharmacy.name,
        city=pharmacy.city,
        pincode=pharmacy.pincode,
        is_simulated=pharmacy.is_simulated,
        items=items,
        count=len(items),
        simulated_data_disclaimer=SIMULATED_DATA_DISCLAIMER,
    )


@router.put(
    "/pharmacies/{pharmacy_id}/inventory/{medicine_id}",
    response_model=InventoryUpdateOut,
)
def update_inventory(
    pharmacy_id: int,
    medicine_id: int,
    payload: InventoryUpdate,
    current_user: User = Depends(require_roles(ROLE_PHARMACY, ROLE_ADMIN)),
    db: Session = Depends(get_db),
) -> InventoryUpdateOut:
    """Update one SKU's stock and price.

    Pharmacy staff may only update their linked pharmacy. Administrators may
    update any pharmacy. The endpoint is a local prototype: real inventory needs
    audit history, concurrency control and operational approvals.
    """
    if current_user.role == ROLE_PHARMACY and current_user.pharmacy_id != pharmacy_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Pharmacy staff may only update their own pharmacy inventory.",
        )

    try:
        inventory = catalog_service.upsert_inventory(
            db,
            pharmacy_id,
            medicine_id,
            stock_quantity=payload.stock_quantity,
            price=payload.price,
            sku=payload.sku,
            brand=payload.brand,
            strength=payload.strength,
            formulation=payload.formulation,
            prescription_required=payload.prescription_required,
            is_available=payload.is_available,
        )
    except catalog_service.InventoryNotFound as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except catalog_service.InventoryConflict as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc

    return InventoryUpdateOut(
        pharmacy_id=inventory.pharmacy_id,
        medicine_id=inventory.medicine_id,
        inventory_id=inventory.id,
        sku=inventory.sku,
        stock_quantity=inventory.stock_quantity,
        reserved_quantity=inventory.reserved_quantity,
        available_quantity=inventory.available_quantity,
        price=float(inventory.price),
        is_simulated=inventory.is_simulated,
        simulated_data_disclaimer=SIMULATED_DATA_DISCLAIMER,
    )


@router.post("/matching", response_model=MatchingResponse)
def pharmacy_matching(
    payload: MatchingRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MatchingResponse:
    """Rank simulated pharmacies that can supply every requested medicine."""
    del current_user
    medicine_ids = list(dict.fromkeys(payload.medicine_ids))

    missing = [
        medicine_id
        for medicine_id in medicine_ids
        if catalog_service.get_medicine(db, medicine_id) is None
    ]
    if missing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Unknown medicine id(s): {', '.join(map(str, missing))}.",
        )

    matches = catalog_service.rank_pharmacies(
        db,
        medicine_ids,
        postal_code=payload.postal_code,
        latitude=payload.latitude,
        longitude=payload.longitude,
    )
    results = [
        PharmacyMatchOut(
            pharmacy_id=match.pharmacy.id,
            pharmacy_code=match.pharmacy.code,
            pharmacy_name=match.pharmacy.name,
            address=match.pharmacy.address,
            landmark=match.pharmacy.landmark,
            city=match.pharmacy.city,
            pincode=match.pharmacy.pincode,
            latitude=match.pharmacy.latitude,
            longitude=match.pharmacy.longitude,
            items=[
                MatchingItemOut(
                    medicine_id=item.medicine_id,
                    generic_name=item.medicine.generic_name,
                    inventory_id=item.id,
                    sku=item.sku,
                    brand=item.brand,
                    strength=item.strength,
                    formulation=item.formulation,
                    available_quantity=item.available_quantity,
                    price=float(item.price),
                )
                for item in match.items
            ],
            total_price=match.total_price,
            distance_km=match.distance_km,
            estimated_minutes=match.estimated_minutes,
            can_meet_delivery_target=match.can_meet_delivery_target,
            within_service_radius=match.within_service_radius,
            is_simulated=match.pharmacy.is_simulated,
        )
        for match in matches
    ]
    return MatchingResponse(
        requested_medicine_ids=medicine_ids,
        results=results,
        count=len(results),
        delivery_target_minutes=settings.delivery_target_minutes,
        delivery_fee=float(settings.delivery_default_delivery_fee),
        simulated=True,
        simulated_data_disclaimer=SIMULATED_DATA_DISCLAIMER,
    )
