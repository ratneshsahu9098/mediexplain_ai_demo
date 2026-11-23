"""Demo checkout, order history and cancellation services (Phase 7C).

Checkout reserves stock in the same transaction that creates the order, so two
customers cannot claim the same final unit. Cancelling an order releases that
reservation. Payments are demo records only: no card credential is ever stored.

Everything here is a local prototype. The order is simulated, the pharmacy is
simulated and the ETA is a service estimate, not a delivery promise.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from app.config import settings
from app.models import User
from app.modules.delivery import catalog_service
from app.modules.delivery import status_machine as sm
from app.modules.delivery.models import (
    DeliveryAddress,
    DeliveryOrder,
    OrderItem,
    OrderStatusHistory,
    Payment,
    Pharmacy,
    PharmacyInventory,
)
from app.modules.delivery.schemas import AddressCreate, CheckoutRequest


class CheckoutError(ValueError):
    """Base class for checkout problems that map to client errors."""


class PharmacyUnavailable(CheckoutError):
    """The pharmacy does not exist or is not accepting demo orders."""


class AddressUnavailable(CheckoutError):
    """The saved address does not exist or belongs to another account."""


class StockUnavailable(CheckoutError):
    """The requested SKU or quantity cannot be supplied."""


class OrderNotFound(CheckoutError):
    """The order does not exist or belongs to another account."""


class OrderConflict(CheckoutError):
    """The order cannot be changed in its current state."""


# ---------------------------------------------------------------------------
# Addresses
# ---------------------------------------------------------------------------


def create_address(db: Session, user: User, payload: AddressCreate) -> DeliveryAddress:
    if payload.is_default:
        db.execute(
            update(DeliveryAddress)
            .where(
                DeliveryAddress.user_id == user.id,
                DeliveryAddress.is_default.is_(True),
            )
            .values(is_default=False)
        )

    address = DeliveryAddress(
        user_id=user.id,
        label=payload.label.strip() or "Home",
        recipient_name=payload.recipient_name.strip(),
        phone=payload.phone.strip(),
        address_line=payload.address_line.strip(),
        landmark=payload.landmark.strip(),
        city=payload.city.strip() or "Bhopal",
        pincode=payload.pincode.strip(),
        latitude=payload.latitude,
        longitude=payload.longitude,
        is_default=payload.is_default,
    )
    db.add(address)
    db.commit()
    db.refresh(address)
    return address


def list_addresses(db: Session, user: User) -> list[DeliveryAddress]:
    statement = (
        select(DeliveryAddress)
        .where(DeliveryAddress.user_id == user.id)
        .order_by(DeliveryAddress.is_default.desc(), DeliveryAddress.id.desc())
    )
    return list(db.scalars(statement).all())


def _resolve_address(
    db: Session, user: User, request: CheckoutRequest
) -> DeliveryAddress:
    if request.address is not None:
        return create_address(db, user, request.address)

    address = db.get(DeliveryAddress, request.address_id)
    if address is None or address.user_id != user.id:
        raise AddressUnavailable("Saved address not found for this account.")
    return address


# ---------------------------------------------------------------------------
# Orders
# ---------------------------------------------------------------------------


def _load_inventory_for_checkout(
    db: Session, pharmacy_id: int, inventory_id: int, quantity: int
) -> PharmacyInventory:
    statement = (
        select(PharmacyInventory)
        .where(
            PharmacyInventory.id == inventory_id,
            PharmacyInventory.pharmacy_id == pharmacy_id,
        )
        .with_for_update()
    )
    inventory = db.scalar(statement)
    if inventory is None:
        raise StockUnavailable(
            "One of the selected items is not sold by this pharmacy."
        )
    if not inventory.is_available:
        raise StockUnavailable(
            f"{inventory.brand or inventory.sku} is not available at this pharmacy."
        )
    if inventory.available_quantity < quantity:
        raise StockUnavailable(
            f"Only {inventory.available_quantity} unit(s) of "
            f"{inventory.brand or inventory.sku} are available at this pharmacy."
        )
    return inventory


def _order_options():
    return (
        selectinload(DeliveryOrder.items),
        selectinload(DeliveryOrder.pharmacy),
        selectinload(DeliveryOrder.address),
        selectinload(DeliveryOrder.payments),
        selectinload(DeliveryOrder.tracking_events),
        selectinload(DeliveryOrder.status_history),
    )


def get_owned_order(
    db: Session, user: User, order_id: int
) -> DeliveryOrder:
    statement = (
        select(DeliveryOrder)
        .where(DeliveryOrder.id == order_id)
        .options(*_order_options())
    )
    order = db.scalar(statement)
    if order is None or order.user_id != user.id:
        raise OrderNotFound("Order not found.")
    return order


def list_orders(
    db: Session, user: User, *, limit: int = 50
) -> list[DeliveryOrder]:
    statement = (
        select(DeliveryOrder)
        .where(DeliveryOrder.user_id == user.id)
        .options(*_order_options())
        .order_by(DeliveryOrder.created_at.desc(), DeliveryOrder.id.desc())
        .limit(limit)
    )
    return list(db.scalars(statement).all())


def create_order(
    db: Session, user: User, request: CheckoutRequest
) -> DeliveryOrder:
    """Create a demo order and reserve stock atomically.

    Any prescription-required line moves the order to ``PRESCRIPTION_REVIEW``
    instead of ``PENDING``. Prescription upload and pharmacist review are not part
    of this prototype; the UI explains that a real pharmacy would verify it.
    """
    pharmacy = db.get(Pharmacy, request.pharmacy_id)
    if pharmacy is None or not pharmacy.is_active:
        raise PharmacyUnavailable("Active pharmacy not found.")

    address = _resolve_address(db, user, request)

    quantities: dict[int, int] = {}
    for item in request.items:
        quantities[item.inventory_id] = min(
            quantities.get(item.inventory_id, 0) + item.quantity, 20
        )

    try:
        chosen: list[tuple[PharmacyInventory, int]] = []
        for inventory_id, quantity in quantities.items():
            inventory = _load_inventory_for_checkout(
                db, pharmacy.id, inventory_id, quantity
            )
            chosen.append((inventory, quantity))

        prescription_required = any(
            inventory.prescription_required for inventory, _ in chosen
        )
        distance = catalog_service.distance_km(
            pharmacy,
            latitude=address.latitude,
            longitude=address.longitude,
        )
        eta = catalog_service.estimated_minutes(pharmacy, distance)

        subtotal = round(
            sum(float(inventory.price) * quantity for inventory, quantity in chosen), 2
        )
        delivery_fee = round(float(settings.delivery_default_delivery_fee), 2)
        total = round(subtotal + delivery_fee, 2)

        order = DeliveryOrder(
            user_id=user.id,
            address_id=address.id,
            pharmacy_id=pharmacy.id,
            status=(
                sm.PRESCRIPTION_REVIEW if prescription_required else sm.PENDING
            ),
            prescription_required=prescription_required,
            subtotal=subtotal,
            delivery_fee=delivery_fee,
            total=total,
            notes=request.notes.strip(),
            estimated_minutes=eta,
        )
        db.add(order)
        db.flush()

        for inventory, quantity in chosen:
            medicine = inventory.medicine
            unit_price = float(inventory.price)
            db.add(
                OrderItem(
                    order_id=order.id,
                    medicine_id=inventory.medicine_id,
                    inventory_id=inventory.id,
                    medicine_name=medicine.generic_name if medicine else "",
                    brand=inventory.brand,
                    strength=inventory.strength,
                    formulation=inventory.formulation,
                    quantity=quantity,
                    unit_price=unit_price,
                    line_total=round(unit_price * quantity, 2),
                )
            )
            inventory.reserved_quantity += quantity

        db.add(
            Payment(
                order_id=order.id,
                provider="demo",
                method="demo",
                amount=total,
                status="PENDING",
                transaction_ref=f"DEMO-{order.reference}",
            )
        )
        db.add(
            OrderStatusHistory(
                order_id=order.id,
                old_status="",
                new_status=order.status,
                changed_by=user.id,
                changed_by_role=user.role,
                note=(
                    "Demo order created; prescription review required."
                    if prescription_required
                    else "Demo order created."
                ),
                created_at=datetime.now(timezone.utc),
            )
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    return get_owned_order(db, user, order.id)


def cancel_order(db: Session, user: User, order_id: int) -> DeliveryOrder:
    """Cancel a demo order and release every reserved unit."""
    order = get_owned_order(db, user, order_id)
    if not sm.can_transition(order.status, sm.CANCELLED, user.role):
        raise OrderConflict(
            f"An order in status {order.status} cannot be cancelled from this "
            "account."
        )

    for item in order.items:
        if item.inventory_id is None:
            continue
        inventory = db.get(PharmacyInventory, item.inventory_id)
        if inventory is not None:
            inventory.reserved_quantity = max(
                inventory.reserved_quantity - item.quantity, 0
            )

    sm.apply_transition(
        order,
        sm.CANCELLED,
        db=db,
        actor_id=user.id,
        actor_role=user.role,
        note="Cancelled by customer (demo order).",
    )
    for payment in order.payments:
        payment.status = "CANCELLED"

    db.commit()
    return get_owned_order(db, user, order.id)


def payment_status(order: DeliveryOrder) -> str:
    """Return the latest demo payment status for display."""
    if not order.payments:
        return ""
    latest = max(order.payments, key=lambda payment: payment.id or 0)
    return latest.status


def can_meet_delivery_target(order: DeliveryOrder) -> bool:
    return order.estimated_minutes <= settings.delivery_target_minutes
