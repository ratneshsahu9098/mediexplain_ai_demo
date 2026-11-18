"""Delivery APIs (Phase 7A).

The customer-facing pharmacy listing is read-only. Every pharmacy, stock level
and delivery estimate in the prototype is simulated, and the response says so
explicitly so the data can never be mistaken for a real business.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.config import settings
from app.core.deps import get_current_user
from app.database import get_db
from app.models import User
from app.modules.delivery import service
from app.modules.delivery.schemas import (
    SIMULATED_DATA_DISCLAIMER,
    PharmacyListOut,
    PharmacyOut,
)

router = APIRouter(prefix="/api/v1/delivery", tags=["delivery"])


@router.get("/pharmacies", response_model=PharmacyListOut)
def list_pharmacies(
    active_only: bool = Query(
        default=True, description="Hide pharmacies marked inactive."
    ),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PharmacyListOut:
    """List participating pharmacies (simulated demonstration data)."""
    del current_user  # authentication is required; no role restriction to read
    pharmacies = service.list_pharmacies(db, active_only=active_only)
    items = [PharmacyOut.model_validate(pharmacy) for pharmacy in pharmacies]
    return PharmacyListOut(
        pharmacies=items,
        count=len(items),
        simulated=any(pharmacy.is_simulated for pharmacy in pharmacies) or not items,
        simulated_data_disclaimer=SIMULATED_DATA_DISCLAIMER,
        delivery_target_minutes=settings.delivery_target_minutes,
    )


@router.get("/pharmacies/{pharmacy_id}", response_model=PharmacyOut)
def get_pharmacy(
    pharmacy_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PharmacyOut:
    """Return one pharmacy by id (simulated demonstration data)."""
    del current_user
    pharmacy = service.get_pharmacy(db, pharmacy_id)
    if pharmacy is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Pharmacy not found.",
        )
    return PharmacyOut.model_validate(pharmacy)
