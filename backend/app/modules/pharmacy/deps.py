"""Pharmacy staff dependencies."""

from __future__ import annotations

from fastapi import Depends, HTTPException, status

from app.core.deps import require_roles
from app.core.roles import ROLE_PHARMACY
from app.models import User


def get_current_pharmacy_staff(
    current_user: User = Depends(require_roles(ROLE_PHARMACY)),
) -> User:
    """Require a pharmacy-role account linked to exactly one pharmacy."""
    if current_user.pharmacy_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "This pharmacy account is not linked to a pharmacy. "
                "Ask an administrator to complete the setup."
            ),
        )
    return current_user
