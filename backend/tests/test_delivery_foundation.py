"""Phase 7A delivery foundation: models, seed data, roles and state machine."""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models  # noqa: F401  (register all tables)
from app.core.roles import ROLE_ADMIN, ROLE_CUSTOMER, ROLE_PHARMACY, ROLE_RIDER
from app.database import Base
from app.models import Medicine, Pharmacy, PharmacyInventory, User
from app.modules.delivery import status_machine as sm
from app.modules.delivery.models import (
    DeliveryAddress,
    DeliveryAssignment,
    DeliveryOrder,
    DeliveryTracking,
    OrderItem,
    OrderStatusHistory,
    Payment,
    PharmacistReview,
)
from services.delivery.seed import load_seed as load_delivery_seed
from services.medicines.seed import load_seed as load_medicine_seed


@pytest.fixture()
def db():
    """Isolated in-memory database so foundation tests do not touch the app DB."""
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


def seed_all(db) -> None:
    load_medicine_seed(db)
    load_delivery_seed(db)


# ---------------------------------------------------------------------------
# Seed data
# ---------------------------------------------------------------------------


def test_delivery_seed_is_idempotent_and_clearly_simulated(db):
    load_medicine_seed(db)

    first = load_delivery_seed(db)
    assert first.pharmacies == 4
    assert first.inventory == 35
    assert first.staff == 6
    assert first.skipped_inventory == 0

    second = load_delivery_seed(db)
    assert second.total == 0, "re-running the seed must not duplicate rows"

    pharmacies = db.scalars(select(Pharmacy)).all()
    assert len(pharmacies) == 4
    assert all(pharmacy.is_simulated for pharmacy in pharmacies)
    assert all("Simulated" in pharmacy.name for pharmacy in pharmacies)
    assert sum(pharmacy.is_active for pharmacy in pharmacies) == 3

    inventory = db.scalars(select(PharmacyInventory)).all()
    assert len(inventory) == 35
    assert all(item.is_simulated for item in inventory)
    assert any(item.prescription_required for item in inventory)
    assert any(item.stock_quantity == 0 for item in inventory)

    staff = db.scalars(select(User).where(User.role != ROLE_CUSTOMER)).all()
    by_role = {role: 0 for role in (ROLE_PHARMACY, ROLE_RIDER, ROLE_ADMIN)}
    for user in staff:
        by_role[user.role] = by_role.get(user.role, 0) + 1
        assert user.password_hash != "DemoPharmacy123"
        assert user.password_hash.startswith("$2")
    assert by_role[ROLE_PHARMACY] == 3
    assert by_role[ROLE_RIDER] == 2
    assert by_role[ROLE_ADMIN] == 1
    assert all(user.pharmacy_id for user in staff if user.role == ROLE_PHARMACY)


def test_seed_references_existing_catalogue_medicines(db):
    seed_all(db)
    catalogue_ids = set(db.scalars(select(Medicine.id)).all())
    inventory_medicine_ids = set(db.scalars(select(PharmacyInventory.medicine_id)).all())
    assert inventory_medicine_ids
    assert inventory_medicine_ids <= catalogue_ids


# ---------------------------------------------------------------------------
# Relationships
# ---------------------------------------------------------------------------


def test_order_aggregate_relationships(db):
    seed_all(db)
    pharmacy = db.scalar(select(Pharmacy).where(Pharmacy.is_active.is_(True)))
    inventory = db.scalar(
        select(PharmacyInventory).where(
            PharmacyInventory.pharmacy_id == pharmacy.id,
            PharmacyInventory.stock_quantity > 0,
        )
    )
    customer = User(
        name="Delivery Customer",
        email="delivery-customer@example.com",
        password_hash="x",
        role=ROLE_CUSTOMER,
    )
    address = DeliveryAddress(
        user=customer,
        label="Home",
        address_line="Demo House, Simulated Street",
        city="Bhopal",
        pincode="462001",
    )
    order = DeliveryOrder(
        customer=customer,
        address=address,
        pharmacy=pharmacy,
        status=sm.PENDING,
        subtotal=inventory.price,
        delivery_fee=25,
        total=inventory.price + 25,
    )
    item = OrderItem(
        order=order,
        medicine_id=inventory.medicine_id,
        inventory_item=inventory,
        medicine_name=inventory.medicine.generic_name,
        brand=inventory.brand,
        strength=inventory.strength,
        formulation=inventory.formulation,
        quantity=1,
        unit_price=inventory.price,
        line_total=inventory.price,
    )
    review = PharmacistReview(
        order=order,
        pharmacist=customer,  # role is checked by the route, not the schema
        decision="APPROVED",
        notes="Synthetic test review",
    )
    assignment = DeliveryAssignment(
        order=order,
        rider=customer,
        rider_name="Test Rider",
        rider_phone="+91-90000-00000",
    )
    tracking = DeliveryTracking(order=order, status=sm.READY_FOR_PICKUP)
    payment = Payment(order=order, amount=order.total, status="DEMO")
    history = OrderStatusHistory(
        order=order, old_status="", new_status=sm.PENDING, changed_by=customer.id
    )
    db.add_all([order, item, review, assignment, tracking, payment, history])
    db.commit()
    db.refresh(order)

    assert order.reference.startswith("MED-")
    assert order.items[0] is item
    assert order.pharmacy is pharmacy
    assert order.address is address
    assert order.delivery_assignment is assignment
    assert order.tracking_events == [tracking]
    assert order.payments == [payment]
    assert order.status_history == [history]
    assert item.inventory_item is inventory
    assert customer.orders == [order]
    assert customer.delivery_addresses == [address]
    assert pharmacy.orders == [order]


# ---------------------------------------------------------------------------
# State machine
# ---------------------------------------------------------------------------


def test_transitions_are_role_aware():
    assert sm.can_transition(sm.PENDING, sm.PHARMACY_ACCEPTED, ROLE_PHARMACY)
    assert not sm.can_transition(sm.PENDING, sm.PHARMACY_ACCEPTED, ROLE_CUSTOMER)
    assert not sm.can_transition(sm.PENDING, sm.DELIVERED, ROLE_ADMIN)
    assert sm.can_transition(sm.PENDING, sm.CANCELLED, ROLE_CUSTOMER)
    assert not sm.can_transition(sm.PREPARING, sm.CANCELLED, ROLE_CUSTOMER)

    with pytest.raises(sm.InvalidOrderTransition):
        sm.assert_transition(sm.PENDING, sm.DELIVERED, ROLE_ADMIN)

    assert sm.allowed_next_statuses(sm.PENDING, ROLE_CUSTOMER) == [
        sm.CANCELLED,
        sm.PRESCRIPTION_REVIEW,
    ]
    assert sm.allowed_next_statuses(sm.DELIVERED) == [sm.REFUND_PENDING]


def test_apply_transition_writes_history_and_tracking(db):
    seed_all(db)
    customer = User(
        name="State Customer",
        email="state-customer@example.com",
        password_hash="x",
        role=ROLE_CUSTOMER,
    )
    order = DeliveryOrder(customer=customer, status=sm.PENDING)
    db.add(order)
    db.commit()

    actor = {"id": customer.id, "role": ROLE_CUSTOMER}
    sm.apply_transition(
        order,
        sm.PRESCRIPTION_REVIEW,
        db=db,
        actor_id=actor["id"],
        actor_role=actor["role"],
        note="Prescription uploaded",
    )
    sm.apply_transition(
        order,
        sm.PHARMACY_ACCEPTED,
        db=db,
        actor_id=None,
        actor_role=ROLE_PHARMACY,
        note="Pharmacist approved",
    )
    for target, role in (
        (sm.PREPARING, ROLE_PHARMACY),
        (sm.READY_FOR_PICKUP, ROLE_PHARMACY),
        (sm.PICKED_UP, ROLE_RIDER),
        (sm.OUT_FOR_DELIVERY, ROLE_RIDER),
        (sm.DELIVERED, ROLE_RIDER),
    ):
        sm.apply_transition(order, target, db=db, actor_role=role)
    db.commit()
    db.refresh(order)

    assert order.status == sm.DELIVERED
    assert order.accepted_at is not None
    assert order.delivered_at is not None
    assert len(order.status_history) == 7
    assert order.status_history[0].old_status == sm.PENDING
    assert order.status_history[-1].new_status == sm.DELIVERED
    assert [event.status for event in order.tracking_events] == [
        sm.READY_FOR_PICKUP,
        sm.PICKED_UP,
        sm.OUT_FOR_DELIVERY,
        sm.DELIVERED,
    ]


def test_blocked_transition_leaves_order_unchanged(db):
    seed_all(db)
    customer = User(
        name="Blocked Customer",
        email="blocked-customer@example.com",
        password_hash="x",
        role=ROLE_CUSTOMER,
    )
    order = DeliveryOrder(customer=customer, status=sm.PRESCRIPTION_REVIEW)
    db.add(order)
    db.commit()

    with pytest.raises(sm.InvalidOrderTransition):
        sm.apply_transition(
            order,
            sm.PHARMACY_ACCEPTED,
            db=db,
            actor_id=customer.id,
            actor_role=ROLE_CUSTOMER,
            note="Customer must not self-approve",
        )

    assert order.status == sm.PRESCRIPTION_REVIEW
    assert order.status_history == []


# ---------------------------------------------------------------------------
# API + role enforcement
# ---------------------------------------------------------------------------


def register_and_login(client, email: str, password: str = "delivery123") -> dict:
    register = client.post(
        "/api/auth/register",
        json={"name": "Delivery Tester", "email": email, "password": password},
    )
    assert register.status_code == 201, register.text
    payload = register.json()
    assert payload["role"] == ROLE_CUSTOMER
    login = client.post(
        "/api/auth/login", json={"email": email, "password": password}
    )
    assert login.status_code == 200, login.text
    return {"token": login.json()["access_token"], "user": login.json()["user"]}


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_pharmacy_listing_requires_authentication(client):
    assert client.get("/api/v1/delivery/pharmacies").status_code == 401


def test_pharmacy_listing_marks_every_record_as_simulated(client):
    session = register_and_login(client, "delivery-list@example.com")

    response = client.get(
        "/api/v1/delivery/pharmacies", headers=auth(session["token"])
    )
    assert response.status_code == 200, response.text
    payload = response.json()

    assert payload["simulated"] is True
    assert "simulated" in payload["simulated_data_disclaimer"].lower()
    assert payload["delivery_target_minutes"] == 60
    assert payload["count"] >= 3
    assert len(payload["pharmacies"]) == payload["count"]
    assert all(item["is_simulated"] for item in payload["pharmacies"])
    assert all(
        item["city"] == "Bhopal" and item["is_active"]
        for item in payload["pharmacies"]
    )
    assert "Simulated" in payload["pharmacies"][0]["name"]


def test_inactive_pharmacies_are_hidden_by_default(client):
    session = register_and_login(client, "delivery-inactive@example.com")
    headers = auth(session["token"])

    active = client.get("/api/v1/delivery/pharmacies", headers=headers).json()
    all_records = client.get(
        "/api/v1/delivery/pharmacies",
        params={"active_only": False},
        headers=headers,
    ).json()

    assert all_records["count"] == active["count"] + 1
    assert any(not item["is_active"] for item in all_records["pharmacies"])

    missing = client.get("/api/v1/delivery/pharmacies/999999", headers=headers)
    assert missing.status_code == 404


def test_customer_cannot_open_the_pharmacy_dashboard(client):
    session = register_and_login(client, "delivery-customer-role@example.com")
    response = client.get(
        "/api/v1/pharmacy/profile", headers=auth(session["token"])
    )
    assert response.status_code == 403
    assert "roles" in response.json()["detail"].lower()


def test_seeded_pharmacy_staff_can_open_their_own_profile(client):
    login = client.post(
        "/api/auth/login",
        json={
            "email": "pharmacy.mp.nagar@demo.mediexplain.app",
            "password": "DemoPharmacy123",
        },
    )
    assert login.status_code == 200, login.text
    token = login.json()["access_token"]
    assert login.json()["user"]["role"] == ROLE_PHARMACY

    response = client.get("/api/v1/pharmacy/profile", headers=auth(token))
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["pharmacy"]["code"] == "sim-mp-nagar"
    assert payload["pharmacy"]["is_simulated"] is True
    assert payload["simulated"] is True
    assert payload["user"]["pharmacy_id"] == payload["pharmacy"]["id"]


def test_rider_and_admin_cannot_use_the_pharmacy_profile(client):
    rider = client.post(
        "/api/auth/login",
        json={
            "email": "rider.demo@demo.mediexplain.app",
            "password": "DemoRider123",
        },
    )
    assert rider.status_code == 200, rider.text
    assert (
        client.get(
            "/api/v1/pharmacy/profile",
            headers=auth(rider.json()["access_token"]),
        ).status_code
        == 403
    )

    admin = client.post(
        "/api/auth/login",
        json={
            "email": "admin.demo@demo.mediexplain.app",
            "password": "DemoAdmin123",
        },
    )
    assert admin.status_code == 200, admin.text
    admin_headers = auth(admin.json()["access_token"])
    assert client.get("/api/v1/pharmacy/profile", headers=admin_headers).status_code == 403
    # Admin accounts still count as authenticated for read-only delivery data.
    assert client.get("/api/v1/delivery/pharmacies", headers=admin_headers).status_code == 200


def test_me_returns_role_for_existing_and_new_accounts(client):
    session = register_and_login(client, "delivery-me@example.com")
    me = client.get("/api/auth/me", headers=auth(session["token"]))
    assert me.status_code == 200
    assert me.json()["role"] == ROLE_CUSTOMER
    assert me.json()["phone"] == ""
