"""Simulated specialist doctor directory: seed, filtering and distance ordering."""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models  # noqa: F401  (register all tables)
from app.database import Base
from app.models.doctor import Doctor
from services.doctors.seed import load_seed as load_doctor_seed

ARERA_COLONY = {"latitude": 23.2156, "longitude": 77.4264}


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def register_and_login(client, email: str, password: str = "doctor123") -> dict[str, str]:
    response = client.post(
        "/api/auth/register",
        json={"name": "Doctor Tester", "email": email, "password": password},
    )
    assert response.status_code == 201, response.text
    login = client.post("/api/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    return auth(login.json()["access_token"])


@pytest.fixture(scope="session")
def headers(client) -> dict[str, str]:
    return register_and_login(client, "doctor-directory@example.com")


@pytest.fixture()
def db():
    """Isolated in-memory database for seed-loader tests."""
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


def test_doctor_seed_is_idempotent_and_simulated(db):
    first = load_doctor_seed(db)
    assert first.doctors == 14
    assert first.total == 14

    second = load_doctor_seed(db)
    assert second.doctors == 0, "re-running the seed must not duplicate rows"

    assert db.scalar(select(func.count(Doctor.id))) == 14
    doctors = db.scalars(select(Doctor)).all()
    assert all(doctor.is_simulated for doctor in doctors)
    assert all("Simulated" in doctor.clinic_name for doctor in doctors)

    replaced = load_doctor_seed(db, replace=True)
    assert replaced.doctors == 14


def test_doctor_directory_requires_authentication(client):
    assert client.get("/api/v1/doctors").status_code == 401
    assert client.get("/api/v1/doctors/specialties").status_code == 401
    assert client.get("/api/v1/doctors/1").status_code == 401


def test_doctor_directory_lists_specialties_and_disclaimer(client, headers):
    response = client.get("/api/v1/doctors", headers=headers)
    assert response.status_code == 200, response.text
    payload = response.json()

    assert payload["count"] == 14
    assert payload["count"] == len(payload["doctors"])
    assert payload["simulated"] is True
    assert "simulated" in payload["simulated_data_disclaimer"].lower()
    assert len(payload["specialties"]) == 12
    assert payload["specialties"] == sorted(payload["specialties"])
    assert all(doctor["is_simulated"] for doctor in payload["doctors"])
    assert all(doctor["distance_km"] is None for doctor in payload["doctors"])

    specialties = client.get("/api/v1/doctors/specialties", headers=headers)
    assert specialties.status_code == 200, specialties.text
    summary = specialties.json()
    assert summary["count"] == 12
    assert {item["specialty"] for item in summary["specialties"]} == set(
        payload["specialties"]
    )


def test_doctor_filters_search_and_postal_code(client, headers):
    cardiologists = client.get(
        "/api/v1/doctors", params={"specialty": "Cardiologist"}, headers=headers
    )
    assert cardiologists.status_code == 200, cardiologists.text
    assert cardiologists.json()["count"] == 2
    assert all(
        doctor["specialty"] == "Cardiologist"
        for doctor in cardiologists.json()["doctors"]
    )

    search = client.get(
        "/api/v1/doctors", params={"search": "skin"}, headers=headers
    )
    assert search.status_code == 200, search.text
    assert search.json()["count"] == 1
    assert search.json()["doctors"][0]["specialty"] == "Dermatologist"

    postal = client.get(
        "/api/v1/doctors", params={"postal_code": "462016"}, headers=headers
    )
    assert postal.status_code == 200, postal.text
    assert postal.json()["count"] == 3
    assert all(doctor["pincode"] == "462016" for doctor in postal.json()["doctors"])

    empty = client.get("/api/v1/doctors", params={"search": "zzz"}, headers=headers)
    assert empty.status_code == 200, empty.text
    assert empty.json()["count"] == 0
    assert empty.json()["doctors"] == []


def test_doctor_distance_sort_puts_nearest_first(client, headers):
    response = client.get(
        "/api/v1/doctors", params=ARERA_COLONY, headers=headers
    )
    assert response.status_code == 200, response.text
    payload = response.json()

    distances = [doctor["distance_km"] for doctor in payload["doctors"]]
    assert distances == sorted(distances)
    assert distances[0] == 0.0
    assert all(
        doctor["estimated_travel_minutes"] >= 2 for doctor in payload["doctors"]
    )
    assert payload["doctors"][0]["pincode"] == "462016"

    nearest_cardio = client.get(
        "/api/v1/doctors",
        params={**ARERA_COLONY, "specialty": "Cardiologist"},
        headers=headers,
    )
    assert nearest_cardio.status_code == 200, nearest_cardio.text
    first = nearest_cardio.json()["doctors"][0]
    assert first["name"] == "Dr. Ishita Rao"
    assert first["distance_km"] == 0.0


def test_doctor_fee_and_experience_sorting(client, headers):
    by_fee = client.get(
        "/api/v1/doctors", params={"sort": "fee"}, headers=headers
    )
    assert by_fee.status_code == 200, by_fee.text
    fees = [doctor["consultation_fee"] for doctor in by_fee.json()["doctors"]]
    assert fees == sorted(fees)
    assert fees[0] == 300

    by_experience = client.get(
        "/api/v1/doctors", params={"sort": "experience"}, headers=headers
    )
    assert by_experience.status_code == 200, by_experience.text
    years = [doctor["experience_years"] for doctor in by_experience.json()["doctors"]]
    assert years == sorted(years, reverse=True)

    invalid = client.get(
        "/api/v1/doctors", params={"sort": "magic"}, headers=headers
    )
    assert invalid.status_code == 422


def test_doctor_detail_and_coordinate_validation(client, headers):
    listing = client.get("/api/v1/doctors", headers=headers).json()
    doctor_id = listing["doctors"][0]["id"]

    detail = client.get(f"/api/v1/doctors/{doctor_id}", headers=headers)
    assert detail.status_code == 200, detail.text
    assert detail.json()["id"] == doctor_id
    assert detail.json()["qualifications"]
    assert detail.json()["languages"]

    missing = client.get("/api/v1/doctors/999999", headers=headers)
    assert missing.status_code == 404

    half = client.get(
        "/api/v1/doctors", params={"latitude": 23.2}, headers=headers
    )
    assert half.status_code == 422
