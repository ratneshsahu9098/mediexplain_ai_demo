"""Read services for the delivery foundation.

Phase 7A only lists simulated pharmacies. Availability, matching, checkout and
order workflows arrive in later phases; this module keeps the query logic out of
the route handlers so those phases can extend it without duplicating SQL.
"""

from __future__ import annotations

from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.delivery.models import Pharmacy


def list_pharmacies(db: Session, *, active_only: bool = True) -> list[Pharmacy]:
    statement = select(Pharmacy).order_by(Pharmacy.city, Pharmacy.name)
    if active_only:
        statement = statement.where(Pharmacy.is_active.is_(True))
    return list(db.scalars(statement).all())


def get_pharmacy(db: Session, pharmacy_id: int) -> Optional[Pharmacy]:
    return db.get(Pharmacy, pharmacy_id)
