"""Pharmacy-facing APIs (foundation for Phase 7D)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.modules.delivery.models import Pharmacy
from app.modules.delivery.schemas import (
    SIMULATED_DATA_DISCLAIMER,
    PharmacyOut,
    PharmacyProfileOut,
    StaffUserOut,
)
from app.modules.pharmacy.deps import get_current_pharmacy_staff

router = APIRouter(prefix="/api/v1/pharmacy", tags=["pharmacy"])


@router.get("/profile", response_model=PharmacyProfileOut)
def profile(
    current_user=Depends(get_current_pharmacy_staff),
    db: Session = Depends(get_db),
) -> PharmacyProfileOut:
    """Return the pharmacy linked to this staff account.

    This small endpoint proves the role and pharmacy scoping introduced in Phase
    7A. The order queue, accept/reject and prescription review actions arrive in
    Phase 7D and will reuse the same dependency.
    """
    pharmacy = db.get(Pharmacy, current_user.pharmacy_id)
    if pharmacy is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The linked pharmacy no longer exists.",
        )
    return PharmacyProfileOut(
        user=StaffUserOut.model_validate(current_user),
        pharmacy=PharmacyOut.model_validate(pharmacy),
        simulated=pharmacy.is_simulated,
        simulated_data_disclaimer=SIMULATED_DATA_DISCLAIMER,
    )
