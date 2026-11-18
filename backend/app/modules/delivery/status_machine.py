"""Controlled order state machine.

Order statuses are stored as portable strings (SQLite in tests, PostgreSQL in
production) and every change must go through :func:`apply_transition`, which
validates the transition and writes an ``order_status_history`` row. Later phases
call this from pharmacy, rider and admin actions; a customer can never invent a
status.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session

from app.core.roles import ROLE_ADMIN, ROLE_CUSTOMER, ROLE_PHARMACY, ROLE_RIDER
from app.modules.delivery.models import (
    DeliveryOrder,
    DeliveryTracking,
    OrderStatusHistory,
)

# --- Statuses (exactly the set agreed for the prototype) -------------------
PENDING = "PENDING"
PRESCRIPTION_REVIEW = "PRESCRIPTION_REVIEW"
PHARMACY_ACCEPTED = "PHARMACY_ACCEPTED"
PREPARING = "PREPARING"
READY_FOR_PICKUP = "READY_FOR_PICKUP"
PICKED_UP = "PICKED_UP"
OUT_FOR_DELIVERY = "OUT_FOR_DELIVERY"
DELIVERED = "DELIVERED"
REJECTED = "REJECTED"
CANCELLED = "CANCELLED"
REFUND_PENDING = "REFUND_PENDING"

ORDER_STATUSES: tuple[str, ...] = (
    PENDING,
    PRESCRIPTION_REVIEW,
    PHARMACY_ACCEPTED,
    PREPARING,
    READY_FOR_PICKUP,
    PICKED_UP,
    OUT_FOR_DELIVERY,
    DELIVERED,
    REJECTED,
    CANCELLED,
    REFUND_PENDING,
)

TERMINAL_STATUSES: frozenset[str] = frozenset(
    {DELIVERED, REJECTED, CANCELLED, REFUND_PENDING}
)

# Statuses that also create a customer-visible tracking event.
TRACKING_STATUSES: frozenset[str] = frozenset(
    {READY_FOR_PICKUP, PICKED_UP, OUT_FOR_DELIVERY, DELIVERED}
)

# from-status -> to-status -> roles allowed to perform the change.
ALLOWED_TRANSITIONS: dict[str, dict[str, frozenset[str]]] = {
    PENDING: {
        PRESCRIPTION_REVIEW: frozenset({ROLE_CUSTOMER, ROLE_PHARMACY, ROLE_ADMIN}),
        PHARMACY_ACCEPTED: frozenset({ROLE_PHARMACY, ROLE_ADMIN}),
        REJECTED: frozenset({ROLE_PHARMACY, ROLE_ADMIN}),
        CANCELLED: frozenset({ROLE_CUSTOMER, ROLE_ADMIN}),
    },
    PRESCRIPTION_REVIEW: {
        PHARMACY_ACCEPTED: frozenset({ROLE_PHARMACY, ROLE_ADMIN}),
        REJECTED: frozenset({ROLE_PHARMACY, ROLE_ADMIN}),
        CANCELLED: frozenset({ROLE_CUSTOMER, ROLE_ADMIN}),
    },
    PHARMACY_ACCEPTED: {
        PREPARING: frozenset({ROLE_PHARMACY, ROLE_ADMIN}),
        REJECTED: frozenset({ROLE_PHARMACY, ROLE_ADMIN}),
        CANCELLED: frozenset({ROLE_CUSTOMER, ROLE_ADMIN}),
    },
    PREPARING: {
        READY_FOR_PICKUP: frozenset({ROLE_PHARMACY, ROLE_ADMIN}),
        REJECTED: frozenset({ROLE_PHARMACY, ROLE_ADMIN}),
        CANCELLED: frozenset({ROLE_ADMIN}),
    },
    READY_FOR_PICKUP: {
        PICKED_UP: frozenset({ROLE_RIDER, ROLE_ADMIN}),
        CANCELLED: frozenset({ROLE_ADMIN}),
    },
    PICKED_UP: {
        OUT_FOR_DELIVERY: frozenset({ROLE_RIDER, ROLE_ADMIN}),
    },
    OUT_FOR_DELIVERY: {
        DELIVERED: frozenset({ROLE_RIDER, ROLE_ADMIN}),
    },
    DELIVERED: {
        REFUND_PENDING: frozenset({ROLE_ADMIN}),
    },
    REJECTED: {
        REFUND_PENDING: frozenset({ROLE_ADMIN}),
    },
    CANCELLED: {
        REFUND_PENDING: frozenset({ROLE_ADMIN}),
    },
    REFUND_PENDING: {},
}


class InvalidOrderTransition(ValueError):
    """Raised when a status change is not part of the controlled flow."""

    def __init__(
        self,
        old_status: str,
        new_status: str,
        actor_role: str | None = None,
        reason: str | None = None,
    ) -> None:
        self.old_status = old_status
        self.new_status = new_status
        self.actor_role = actor_role
        if reason:
            message = reason
        elif new_status not in ALLOWED_TRANSITIONS.get(old_status, {}):
            message = f"Cannot change order status from {old_status} to {new_status}."
        else:
            message = (
                f"The role '{actor_role}' cannot change an order from "
                f"{old_status} to {new_status}."
            )
        super().__init__(message)


def is_known_status(status: str) -> bool:
    return status in ORDER_STATUSES


def allowed_next_statuses(
    status: str, actor_role: str | None = None
) -> list[str]:
    transitions = ALLOWED_TRANSITIONS.get(status, {})
    if actor_role is None:
        return sorted(transitions)
    return sorted(
        target for target, roles in transitions.items() if actor_role in roles
    )


def can_transition(
    old_status: str, new_status: str, actor_role: str | None = None
) -> bool:
    """Return True when the path exists and, if supplied, the role may take it."""
    if old_status == new_status:
        return False
    roles = ALLOWED_TRANSITIONS.get(old_status, {}).get(new_status)
    if roles is None:
        return False
    return actor_role is None or actor_role in roles


def assert_transition(
    old_status: str, new_status: str, actor_role: str | None = None
) -> None:
    if not is_known_status(old_status):
        raise InvalidOrderTransition(
            old_status, new_status, actor_role, f"Unknown order status '{old_status}'."
        )
    if not is_known_status(new_status):
        raise InvalidOrderTransition(
            old_status, new_status, actor_role, f"Unknown order status '{new_status}'."
        )
    if not can_transition(old_status, new_status, actor_role):
        raise InvalidOrderTransition(old_status, new_status, actor_role)


def apply_transition(
    order: DeliveryOrder,
    new_status: str,
    *,
    db: Session,
    actor_id: Optional[int] = None,
    actor_role: str = "",
    note: str = "",
) -> OrderStatusHistory:
    """Validate and apply a status change, recording the audit trail.

    The caller owns the transaction. This function flushes but does not commit,
    so later phases can combine a status change with stock reservation or a
    payment record atomically.
    """
    old_status = order.status
    assert_transition(old_status, new_status, actor_role or None)

    now = datetime.now(timezone.utc)
    order.status = new_status
    if new_status == PHARMACY_ACCEPTED and order.accepted_at is None:
        order.accepted_at = now
    if new_status == DELIVERED:
        order.delivered_at = now

    history = OrderStatusHistory(
        order=order,
        old_status=old_status,
        new_status=new_status,
        changed_by=actor_id,
        changed_by_role=actor_role,
        note=note,
        created_at=now,
    )
    db.add(history)

    if new_status in TRACKING_STATUSES:
        db.add(
            DeliveryTracking(
                order=order,
                status=new_status,
                note=note,
                created_at=now,
            )
        )

    db.flush()
    return history
