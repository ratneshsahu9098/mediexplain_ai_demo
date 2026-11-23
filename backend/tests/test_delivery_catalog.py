"""Phase 7B: catalogue search, availability, inventory and pharmacy matching."""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models  # noqa: F401  (register all tables)
from app.database import Base
from app.models import Medicine, Pharmacy
from app.modules.delivery import catalog_service
from services.delivery.seed import load_seed as load_delivery_seed
from services.medicines.seed import load_seed as load_medicine_seed

PHARMACY_EMAIL = "pharmacy.mp.nagar@demo.mediexplain.app"
PHARMACY_PASSWORD = "DemoPharmacy123"
OTHER_PHARMACY_EMAIL = "pharmacy.arera@demo.mediexplain.app"


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def register_and_login(
    client, email: str, password: str = "catalog123"
) -> dict[str, str]:
    response = client.post(
        "/api/auth/register",
        json={"name": "Catalog Tester", "email": email, "password": password},
    )
    assert response.status_code == 201, response.text
    login = client.post(
        "/api/auth/login", json={"email": email, "password": password}
    )
    assert login.status_code == 200, login.text
    return auth(login.json()["access_token"])


def login(client, email: str, password: str) -> dict[str, str]:
    response = client.post(
        "/api/auth/login", json={"email": email, "password": password}
    )
    assert response.status_code == 200, response.text
    return auth(response.json()["access_token"])


def find_medicine(client, headers: dict[str, str], term: str) -> dict:
    response = client.get(
        "/api/v1/delivery/catalog", params={"search": term}, headers=headers
    )
    assert response.status_code == 200, response.text
    return response.json()


def medicine_id(client, headers: dict[str, str], slug: str) -> int:
    payload = find_medicine(client, headers, slug)
    match = next(item for item in payload["results"] if item["slug"] == slug)
    return int(match["id"])


@pytest.fixture(scope="session")
def customer_headers(client) -> dict[str, str]:
    return register_and_login(client, "catalog-customer@example.com")


@pytest.fixture()
def db():
    """Isolated in-memory database for service-level inventory tests."""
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


def test_inventory_update_creates_sku_and_rejects_over_reservation(db):
    seed_all(db)
    pharmacy = db.scalar(select(Pharmacy).where(Pharmacy.code == "sim-mp-nagar"))
    aspirin = db.scalar(select(Medicine).where(Medicine.slug == "aspirin"))
    assert pharmacy is not None
    assert aspirin is not None

    created = catalog_service.upsert_inventory(
        db,
        pharmacy.id,
        aspirin.id,
        stock_quantity=5,
        price=12.5,
    )
    assert created.id is not None
    assert created.sku.startswith("SIM-MP-NAGAR-ASPIRIN")
    assert created.brand == aspirin.generic_name
    assert created.strength == aspirin.strengths[0]
    assert created.available_quantity == 5
    assert created.is_simulated is True

    created.reserved_quantity = 4
    db.commit()

    with pytest.raises(catalog_service.InventoryConflict):
        catalog_service.upsert_inventory(
            db,
            pharmacy.id,
            aspirin.id,
            stock_quantity=3,
            price=12.5,
        )

    updated = catalog_service.upsert_inventory(
        db,
        pharmacy.id,
        aspirin.id,
        stock_quantity=4,
        price=13.5,
        is_available=False,
    )
    assert updated.stock_quantity == 4
    assert updated.reserved_quantity == 4
    assert updated.available_quantity == 0
    assert updated.price == pytest.approx(13.5)
    assert updated.is_available is False


def test_haversine_same_point_and_known_distance():
    assert catalog_service.haversine_km(23.2, 77.4, 23.2, 77.4) == 0
    # Bhopal MP Nagar to Arera Colony is a short city distance.
    distance = catalog_service.haversine_km(23.2335, 77.4345, 23.2156, 77.4264)
    assert 1.5 < distance < 3.5


def test_catalog_endpoints_require_authentication(client):
    assert client.get("/api/v1/delivery/catalog").status_code == 401
    assert client.get("/api/v1/delivery/catalog/1").status_code == 401
    assert client.get("/api/v1/delivery/availability/1").status_code == 401
    assert client.get("/api/v1/delivery/pharmacies/1/inventory").status_code == 401
    assert client.post("/api/v1/delivery/matching", json={"medicine_ids": [1]}).status_code == 401
    assert (
        client.put(
            "/api/v1/delivery/pharmacies/1/inventory/1",
            json={"stock_quantity": 1, "price": 1},
        ).status_code
        == 401
    )


def test_catalog_search_covers_name_brand_and_strength(client, customer_headers):
    payload = find_medicine(client, customer_headers, "Crocin")
    assert payload["simulated"] is True
    assert "simulated" in payload["simulated_data_disclaimer"].lower()
    paracetamol = next(
        item for item in payload["results"] if item["slug"] == "paracetamol"
    )
    assert "Crocin" in paracetamol["brand_names"]
    assert paracetamol["in_stock_pharmacies"] >= 3
    assert paracetamol["lowest_price"] is not None
    assert paracetamol["lowest_price"] > 0

    strength = find_medicine(client, customer_headers, "500 mg")
    assert any(item["slug"] == "paracetamol" for item in strength["results"])

    generic = find_medicine(client, customer_headers, "paracetamol")
    assert generic["query"] == "paracetamol"
    assert generic["count"] >= 1
    assert generic["count"] == len(generic["results"])

    limited = client.get(
        "/api/v1/delivery/catalog",
        params={"limit": 1},
        headers=customer_headers,
    )
    assert limited.status_code == 200
    assert limited.json()["count"] == 1

    empty = find_medicine(client, customer_headers, "not-a-real-medicine")
    assert empty["count"] == 0
    assert empty["results"] == []


def test_catalog_detail_and_unknown_medicine(client, customer_headers):
    paracetamol_id = medicine_id(client, customer_headers, "paracetamol")
    detail = client.get(
        f"/api/v1/delivery/catalog/{paracetamol_id}", headers=customer_headers
    )
    assert detail.status_code == 200, detail.text
    payload = detail.json()
    assert payload["id"] == paracetamol_id
    assert payload["generic_name"].startswith("Paracetamol")
    assert payload["strengths"]

    missing = client.get(
        "/api/v1/delivery/catalog/999999", headers=customer_headers
    )
    assert missing.status_code == 404


def test_availability_compares_active_pharmacies(client, customer_headers):
    paracetamol_id = medicine_id(client, customer_headers, "paracetamol")
    response = client.get(
        f"/api/v1/delivery/availability/{paracetamol_id}",
        headers=customer_headers,
    )
    assert response.status_code == 200, response.text
    payload = response.json()

    assert payload["simulated"] is True
    assert payload["count"] == len(payload["offers"])
    assert payload["count"] >= 3
    assert len({offer["pharmacy_code"] for offer in payload["offers"]}) == 3
    assert all(offer["available_quantity"] > 0 for offer in payload["offers"])
    assert all(offer["price"] > 0 for offer in payload["offers"])
    assert all(offer["pincode"] != "462001" for offer in payload["offers"])
    assert [offer["price"] for offer in payload["offers"]] == sorted(
        offer["price"] for offer in payload["offers"]
    )
    assert payload["medicine"]["in_stock_pharmacies"] == 3
    assert payload["delivery_target_minutes"] == 60

    filtered = client.get(
        f"/api/v1/delivery/availability/{paracetamol_id}",
        params={"postal_code": "462033"},
        headers=customer_headers,
    )
    assert filtered.status_code == 200, filtered.text
    filtered_payload = filtered.json()
    assert filtered_payload["count"] >= 1
    assert all(
        offer["pincode"] == "462033" for offer in filtered_payload["offers"]
    )
    assert {
        offer["pharmacy_code"] for offer in filtered_payload["offers"]
    } == {"sim-mp-nagar"}

    located = client.get(
        f"/api/v1/delivery/availability/{paracetamol_id}",
        params={"latitude": 23.2156, "longitude": 77.4264},
        headers=customer_headers,
    )
    assert located.status_code == 200, located.text
    arera = next(
        offer
        for offer in located.json()["offers"]
        if offer["pharmacy_code"] == "sim-arera-colony"
    )
    assert arera["distance_km"] == 0.0
    assert arera["within_service_radius"] is True
    assert arera["estimated_minutes"] >= 1

    half_coordinates = client.get(
        f"/api/v1/delivery/availability/{paracetamol_id}",
        params={"latitude": 23.2},
        headers=customer_headers,
    )
    assert half_coordinates.status_code == 422

    missing = client.get(
        "/api/v1/delivery/availability/999999", headers=customer_headers
    )
    assert missing.status_code == 404


def test_pharmacy_inventory_read_and_role_scoped_update(client, customer_headers):
    pharmacy_headers = login(client, PHARMACY_EMAIL, PHARMACY_PASSWORD)
    profile = client.get("/api/v1/pharmacy/profile", headers=pharmacy_headers)
    assert profile.status_code == 200, profile.text
    pharmacy_id = profile.json()["pharmacy"]["id"]

    inventory = client.get(
        f"/api/v1/delivery/pharmacies/{pharmacy_id}/inventory",
        headers=pharmacy_headers,
    )
    assert inventory.status_code == 200, inventory.text
    payload = inventory.json()
    assert payload["count"] >= 1
    assert payload["count"] == len(payload["items"])
    assert all(item["price"] > 0 for item in payload["items"])

    item = payload["items"][0]
    original_stock = item["stock_quantity"]
    original_price = item["price"]
    try:
        updated = client.put(
            f"/api/v1/delivery/pharmacies/{pharmacy_id}/inventory/{item['medicine_id']}",
            json={
                "stock_quantity": original_stock + 3,
                "price": original_price,
                "sku": item["sku"],
            },
            headers=pharmacy_headers,
        )
        assert updated.status_code == 200, updated.text
        updated_payload = updated.json()
        assert updated_payload["stock_quantity"] == original_stock + 3
        assert updated_payload["sku"] == item["sku"]
        assert updated_payload["simulated_data_disclaimer"]
    finally:
        restored = client.put(
            f"/api/v1/delivery/pharmacies/{pharmacy_id}/inventory/{item['medicine_id']}",
            json={
                "stock_quantity": original_stock,
                "price": original_price,
                "sku": item["sku"],
            },
            headers=pharmacy_headers,
        )
        assert restored.status_code == 200, restored.text

    customer_update = client.put(
        f"/api/v1/delivery/pharmacies/{pharmacy_id}/inventory/{item['medicine_id']}",
        json={"stock_quantity": 10, "price": 10},
        headers=customer_headers,
    )
    assert customer_update.status_code == 403

    other_headers = login(client, OTHER_PHARMACY_EMAIL, PHARMACY_PASSWORD)
    cross_pharmacy = client.put(
        f"/api/v1/delivery/pharmacies/{pharmacy_id}/inventory/{item['medicine_id']}",
        json={"stock_quantity": 10, "price": 10},
        headers=other_headers,
    )
    assert cross_pharmacy.status_code == 403
    assert "own pharmacy" in cross_pharmacy.json()["detail"].lower()

    invalid = client.put(
        f"/api/v1/delivery/pharmacies/{pharmacy_id}/inventory/{item['medicine_id']}",
        json={"stock_quantity": -1, "price": 10},
        headers=pharmacy_headers,
    )
    assert invalid.status_code == 422

    missing_pharmacy = client.put(
        f"/api/v1/delivery/pharmacies/999999/inventory/{item['medicine_id']}",
        json={"stock_quantity": 10, "price": 10},
        headers=login(client, "admin.demo@demo.mediexplain.app", "DemoAdmin123"),
    )
    assert missing_pharmacy.status_code == 404


def test_matching_requires_a_pharmacy_with_every_medicine(client, customer_headers):
    paracetamol_id = medicine_id(client, customer_headers, "paracetamol")
    cetirizine_id = medicine_id(client, customer_headers, "cetirizine")

    response = client.post(
        "/api/v1/delivery/matching",
        json={
            "medicine_ids": [paracetamol_id, cetirizine_id],
            "latitude": 23.2156,
            "longitude": 77.4264,
        },
        headers=customer_headers,
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["simulated"] is True
    assert payload["count"] == 3
    assert payload["count"] == len(payload["results"])
    assert payload["requested_medicine_ids"] == [paracetamol_id, cetirizine_id]
    for result in payload["results"]:
        assert len(result["items"]) == 2
        assert result["total_price"] > 0
        assert result["distance_km"] is not None
        assert result["estimated_minutes"] >= 1
    assert payload["results"][0]["pharmacy_code"] == "sim-arera-colony"
    assert payload["results"][0]["distance_km"] == 0.0

    only_arera = medicine_id(client, customer_headers, "amoxicillin")
    narrow = client.post(
        "/api/v1/delivery/matching",
        json={"medicine_ids": [only_arera, cetirizine_id]},
        headers=customer_headers,
    )
    assert narrow.status_code == 200, narrow.text
    assert narrow.json()["count"] == 1
    assert narrow.json()["results"][0]["pharmacy_code"] == "sim-arera-colony"
    assert narrow.json()["results"][0]["distance_km"] is None

    postal = client.post(
        "/api/v1/delivery/matching",
        json={
            "medicine_ids": [paracetamol_id, cetirizine_id],
            "postal_code": "462016",
        },
        headers=customer_headers,
    )
    assert postal.status_code == 200, postal.text
    assert postal.json()["count"] == 1
    assert postal.json()["results"][0]["pincode"] == "462016"

    empty = client.post(
        "/api/v1/delivery/matching",
        json={"medicine_ids": []},
        headers=customer_headers,
    )
    assert empty.status_code == 422

    unknown = client.post(
        "/api/v1/delivery/matching",
        json={"medicine_ids": [999999]},
        headers=customer_headers,
    )
    assert unknown.status_code == 404

    half_coordinates = client.post(
        "/api/v1/delivery/matching",
        json={"medicine_ids": [paracetamol_id], "longitude": 77.4},
        headers=customer_headers,
    )
    assert half_coordinates.status_code == 422
