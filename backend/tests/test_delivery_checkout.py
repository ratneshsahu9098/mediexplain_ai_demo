"""Phase 7C demo checkout: addresses, stock reservation, orders and cancellation."""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models  # noqa: F401  (register all tables)
from app.database import Base
from app.models import Medicine, Pharmacy, PharmacyInventory, User
from app.modules.delivery import catalog_service, order_service
from app.modules.delivery.schemas import AddressCreate, CheckoutItemIn, CheckoutRequest
from services.delivery.seed import load_seed as load_delivery_seed
from services.medicines.seed import load_seed as load_medicine_seed

ADDRESS = {
    "label": "Home",
    "recipient_name": "Checkout Tester",
    "phone": "+91-90000-03001",
    "address_line": "Demo House 1, Simulated Street",
    "landmark": "Near the demo park",
    "city": "Bhopal",
    "pincode": "462033",
    "latitude": 23.2335,
    "longitude": 77.4345,
    "is_default": True,
}


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def register_and_login(
    client, email: str, password: str = "checkout123"
) -> dict[str, str]:
    response = client.post(
        "/api/auth/register",
        json={"name": "Checkout Tester", "email": email, "password": password},
    )
    assert response.status_code == 201, response.text
    login = client.post("/api/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    return auth(login.json()["access_token"])


@pytest.fixture()
def db():
    """Isolated database for service-level checkout validation."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, autoflush=False, autocommit=False)()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def medicine_id(client, headers, slug: str) -> int:
    response = client.get(
        "/api/v1/delivery/catalog", params={"search": slug}, headers=headers
    )
    assert response.status_code == 200, response.text
    match = next(
        item for item in response.json()["results"] if item["slug"] == slug
    )
    return int(match["id"])


def offers(client, headers, slug: str) -> list[dict]:
    payload = client.get(
        f"/api/v1/delivery/availability/{medicine_id(client, headers, slug)}",
        headers=headers,
    )
    assert payload.status_code == 200, payload.text
    return payload.json()["offers"]


def inventory_row(client, headers, pharmacy_id: int, inventory_id: int) -> dict:
    response = client.get(
        f"/api/v1/delivery/pharmacies/{pharmacy_id}/inventory", headers=headers
    )
    assert response.status_code == 200, response.text
    return next(
        item for item in response.json()["items"] if item["inventory_id"] == inventory_id
    )


def test_checkout_requires_authentication(client):
    assert client.get("/api/v1/delivery/addresses").status_code == 401
    assert (
        client.post(
            "/api/v1/delivery/addresses",
            json={
                "recipient_name": "Nobody",
                "phone": "+91-90000-00000",
                "address_line": "Nowhere",
                "pincode": "462001",
            },
        ).status_code
        == 401
    )
    assert client.get("/api/v1/delivery/orders").status_code == 401
    assert (
        client.post(
            "/api/v1/delivery/orders",
            json={"pharmacy_id": 1, "items": [{"inventory_id": 1, "quantity": 1}]},
        ).status_code
        == 401
    )
    assert client.get("/api/v1/delivery/orders/1").status_code == 401
    assert client.post("/api/v1/delivery/orders/1/cancel").status_code == 401


def test_saved_addresses_are_owner_scoped(client):
    first = register_and_login(client, "address-owner@example.com")
    second = register_and_login(client, "address-other@example.com")

    created = client.post(
        "/api/v1/delivery/addresses", json=ADDRESS, headers=first
    )
    assert created.status_code == 201, created.text
    address = created.json()
    assert address["pincode"] == "462033"
    assert address["is_default"] is True

    listing = client.get("/api/v1/delivery/addresses", headers=first)
    assert listing.status_code == 200, listing.text
    assert [row["id"] for row in listing.json()] == [address["id"]]

    other_listing = client.get("/api/v1/delivery/addresses", headers=second)
    assert other_listing.status_code == 200, other_listing.text
    assert other_listing.json() == []


def test_checkout_reserves_stock_and_cancel_releases_it(client):
    headers = register_and_login(client, "checkout-main@example.com")
    offer = offers(client, headers, "paracetamol")[0]
    quantity = min(2, offer["available_quantity"])
    before = inventory_row(
        client, headers, offer["pharmacy_id"], offer["inventory_id"]
    )

    response = client.post(
        "/api/v1/delivery/orders",
        json={
            "pharmacy_id": offer["pharmacy_id"],
            "items": [{"inventory_id": offer["inventory_id"], "quantity": quantity}],
            "address": ADDRESS,
            "notes": "Leave at the demo reception.",
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    order = response.json()

    assert order["reference"].startswith("MED-")
    assert order["status"] == "PENDING"
    assert order["prescription_required"] is False
    assert order["payment_status"] == "PENDING"
    assert order["notes"] == "Leave at the demo reception."
    assert order["estimated_minutes"] >= 1
    assert isinstance(order["can_meet_delivery_target"], bool)
    assert order["simulated_data_disclaimer"]
    assert order["pharmacy"]["id"] == offer["pharmacy_id"]
    assert order["address"]["pincode"] == "462033"
    assert len(order["items"]) == 1
    assert order["items"][0]["inventory_id"] == offer["inventory_id"]
    assert order["items"][0]["medicine_name"]
    assert order["items"][0]["quantity"] == quantity
    assert order["subtotal"] == pytest.approx(
        order["items"][0]["unit_price"] * quantity, abs=0.01
    )
    assert order["delivery_fee"] == pytest.approx(25.0)
    assert order["total"] == pytest.approx(
        order["subtotal"] + order["delivery_fee"], abs=0.01
    )
    assert order["status_history"][0]["new_status"] == "PENDING"

    after = inventory_row(
        client, headers, offer["pharmacy_id"], offer["inventory_id"]
    )
    assert after["available_quantity"] == before["available_quantity"] - quantity
    assert after["reserved_quantity"] == before["reserved_quantity"] + quantity

    detail = client.get(
        f"/api/v1/delivery/orders/{order['id']}", headers=headers
    )
    assert detail.status_code == 200, detail.text
    assert detail.json()["id"] == order["id"]

    listing = client.get("/api/v1/delivery/orders", headers=headers)
    assert listing.status_code == 200, listing.text
    assert listing.json()["count"] >= 1
    assert any(item["id"] == order["id"] for item in listing.json()["orders"])

    other = register_and_login(client, "checkout-other@example.com")
    hidden = client.get(f"/api/v1/delivery/orders/{order['id']}", headers=other)
    assert hidden.status_code == 404

    cancelled = client.post(
        f"/api/v1/delivery/orders/{order['id']}/cancel", headers=headers
    )
    assert cancelled.status_code == 200, cancelled.text
    cancelled_payload = cancelled.json()
    assert cancelled_payload["status"] == "CANCELLED"
    assert cancelled_payload["payment_status"] == "CANCELLED"
    assert cancelled_payload["status_history"][-1]["new_status"] == "CANCELLED"

    restored = inventory_row(
        client, headers, offer["pharmacy_id"], offer["inventory_id"]
    )
    assert restored["available_quantity"] == before["available_quantity"]
    assert restored["reserved_quantity"] == before["reserved_quantity"]

    again = client.post(
        f"/api/v1/delivery/orders/{order['id']}/cancel", headers=headers
    )
    assert again.status_code == 409


def test_prescription_item_creates_review_order(client):
    headers = register_and_login(client, "checkout-rx@example.com")
    rx_offers = [offer for offer in offers(client, headers, "amoxicillin") if offer["prescription_required"]]
    assert rx_offers, "the seed set should contain a prescription-only SKU"
    offer = rx_offers[0]

    response = client.post(
        "/api/v1/delivery/orders",
        json={
            "pharmacy_id": offer["pharmacy_id"],
            "items": [{"inventory_id": offer["inventory_id"], "quantity": 1}],
            "address": ADDRESS,
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    order = response.json()
    assert order["prescription_required"] is True
    assert order["status"] == "PRESCRIPTION_REVIEW"
    assert order["status_history"][-1]["new_status"] == "PRESCRIPTION_REVIEW"

    cancelled = client.post(
        f"/api/v1/delivery/orders/{order['id']}/cancel", headers=headers
    )
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "CANCELLED"


def test_checkout_rejects_invalid_requests(client):
    headers = register_and_login(client, "checkout-invalid@example.com")
    offer = offers(client, headers, "paracetamol")[0]
    base = {
        "pharmacy_id": offer["pharmacy_id"],
        "items": [{"inventory_id": offer["inventory_id"], "quantity": 1}],
        "address": ADDRESS,
    }

    both_addresses = client.post(
        "/api/v1/delivery/orders",
        json={**base, "address_id": 1},
        headers=headers,
    )
    assert both_addresses.status_code == 422

    no_address = client.post(
        "/api/v1/delivery/orders",
        json={key: value for key, value in base.items() if key != "address"},
        headers=headers,
    )
    assert no_address.status_code == 422

    empty_items = client.post(
        "/api/v1/delivery/orders",
        json={**base, "items": []},
        headers=headers,
    )
    assert empty_items.status_code == 422

    zero_quantity = client.post(
        "/api/v1/delivery/orders",
        json={
            **base,
            "items": [{"inventory_id": offer["inventory_id"], "quantity": 0}],
        },
        headers=headers,
    )
    assert zero_quantity.status_code == 422

    unknown_pharmacy = client.post(
        "/api/v1/delivery/orders",
        json={**base, "pharmacy_id": 999999},
        headers=headers,
    )
    assert unknown_pharmacy.status_code == 404

    unknown_address = client.post(
        "/api/v1/delivery/orders",
        json={
            key: value
            for key, value in {**base, "address_id": 999999}.items()
            if key != "address"
        },
        headers=headers,
    )
    assert unknown_address.status_code == 404


def test_checkout_service_enforces_stock_and_pharmacy_rules(db):
    load_medicine_seed(db)
    load_delivery_seed(db)

    user = User(
        name="Service Tester",
        email="service-checkout@example.com",
        password_hash="not-used-in-this-test",
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    inventory = db.scalar(
        select(PharmacyInventory)
        .join(Pharmacy, Pharmacy.id == PharmacyInventory.pharmacy_id)
        .where(
            Pharmacy.is_active.is_(True),
            PharmacyInventory.stock_quantity > 1,
            PharmacyInventory.is_available.is_(True),
        )
        .order_by(PharmacyInventory.id)
    )
    assert inventory is not None
    pharmacy_id = inventory.pharmacy_id
    inventory_id = inventory.id

    request = CheckoutRequest(
        pharmacy_id=pharmacy_id,
        items=[CheckoutItemIn(inventory_id=inventory_id, quantity=2)],
        address=AddressCreate(**ADDRESS),
    )

    # Leave only one unit available, then ask for two.
    inventory.reserved_quantity = inventory.stock_quantity - 1
    db.commit()
    with pytest.raises(order_service.StockUnavailable):
        order_service.create_order(db, user, request)

    # A SKU from another pharmacy cannot be bought at this pharmacy.
    other_inventory = db.scalar(
        select(PharmacyInventory).where(
            PharmacyInventory.pharmacy_id != pharmacy_id,
            PharmacyInventory.stock_quantity > 0,
        )
    )
    assert other_inventory is not None
    cross_request = CheckoutRequest(
        pharmacy_id=pharmacy_id,
        items=[
            CheckoutItemIn(inventory_id=other_inventory.id, quantity=1)
        ],
        address=AddressCreate(**ADDRESS),
    )
    with pytest.raises(order_service.StockUnavailable):
        order_service.create_order(db, user, cross_request)

    # An inactive pharmacy is not accepting demo orders.
    pharmacy = db.get(Pharmacy, pharmacy_id)
    pharmacy.is_active = False
    db.commit()
    with pytest.raises(order_service.PharmacyUnavailable):
        order_service.create_order(db, user, request)
