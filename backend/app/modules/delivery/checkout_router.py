"""Customer checkout and order history APIs (Phase 7C demo).

The flow is deliberately narrow: save an address, place one demo order from a
chosen simulated pharmacy, read your own orders and cancel a cancellable one.
Stock is reserved transactionally and released on cancellation. No real payment,
prescription review or rider dispatch happens here.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database import get_db
from app.models import User
from app.modules.delivery import order_service
from app.modules.delivery.models import DeliveryOrder
from app.modules.delivery.schemas import (
    SIMULATED_DATA_DISCLAIMER,
    AddressCreate,
    CheckoutRequest,
    DeliveryAddressOut,
    OrderDetailOut,
    OrderListOut,
)

router = APIRouter(prefix="/api/v1/delivery", tags=["delivery checkout"])


def _order_out(order: DeliveryOrder) -> OrderDetailOut:
    payload = OrderDetailOut.model_validate(order)
    payload.payment_status = order_service.payment_status(order)
    payload.can_meet_delivery_target = order_service.can_meet_delivery_target(order)
    return payload


def _error(exc: order_service.CheckoutError) -> HTTPException:
    if isinstance(
        exc,
        (
            order_service.PharmacyUnavailable,
            order_service.AddressUnavailable,
            order_service.OrderNotFound,
        ),
    ):
        code = status.HTTP_404_NOT_FOUND
    else:
        code = status.HTTP_409_CONFLICT
    return HTTPException(status_code=code, detail=str(exc))


@router.get("/addresses", response_model=list[DeliveryAddressOut])
def list_addresses(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DeliveryAddressOut]:
    """List the current customer's saved demo addresses."""
    rows = order_service.list_addresses(db, current_user)
    return [DeliveryAddressOut.model_validate(row) for row in rows]


@router.post(
    "/addresses",
    response_model=DeliveryAddressOut,
    status_code=status.HTTP_201_CREATED,
)
def create_address(
    payload: AddressCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DeliveryAddressOut:
    """Save one demo delivery address."""
    address = order_service.create_address(db, current_user, payload)
    return DeliveryAddressOut.model_validate(address)


@router.post(
    "/orders",
    response_model=OrderDetailOut,
    status_code=status.HTTP_201_CREATED,
)
def create_order(
    payload: CheckoutRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderDetailOut:
    """Place a demo order and reserve the selected pharmacy stock."""
    try:
        order = order_service.create_order(db, current_user, payload)
    except order_service.CheckoutError as exc:
        raise _error(exc) from exc
    return _order_out(order)


@router.get("/orders", response_model=OrderListOut)
def list_orders(
    limit: int = Query(default=50, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderListOut:
    """List the current customer's demo orders, newest first."""
    orders = order_service.list_orders(db, current_user, limit=limit)
    items = [_order_out(order) for order in orders]
    return OrderListOut(
        orders=items,
        count=len(items),
        simulated=True,
        simulated_data_disclaimer=SIMULATED_DATA_DISCLAIMER,
    )


@router.get("/orders/{order_id}", response_model=OrderDetailOut)
def get_order(
    order_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderDetailOut:
    """Return one owned demo order with its status trail."""
    try:
        order = order_service.get_owned_order(db, current_user, order_id)
    except order_service.CheckoutError as exc:
        raise _error(exc) from exc
    return _order_out(order)


@router.post("/orders/{order_id}/cancel", response_model=OrderDetailOut)
def cancel_order(
    order_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderDetailOut:
    """Cancel an owned demo order and release its reserved stock."""
    try:
        order = order_service.cancel_order(db, current_user, order_id)
    except order_service.CheckoutError as exc:
        raise _error(exc) from exc
    return _order_out(order)
