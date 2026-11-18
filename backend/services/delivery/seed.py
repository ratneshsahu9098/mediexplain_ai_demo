"""Load the simulated Bhopal pharmacy and delivery seed data.

Everything in ``data/delivery/seed.json`` is demonstration data. The loader is
idempotent: pharmacies are matched by ``code``, inventory by ``(pharmacy, sku)``
and staff accounts by email, so restarting the API never duplicates rows.

Demo staff passwords are only set when the account is first created. Re-running
with ``replace=True`` refreshes pharmacy/inventory content but never resets an
existing password.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import BACKEND_DIR, settings
from app.core.roles import ALL_ROLES
from app.core.security import hash_password
from app.models import Medicine, Pharmacy, PharmacyInventory, User

logger = logging.getLogger(__name__)

SEED_PATH = BACKEND_DIR / "data" / "delivery" / "seed.json"


@dataclass
class DeliverySeedResult:
    pharmacies: int = 0
    inventory: int = 0
    staff: int = 0
    skipped_inventory: int = 0

    @property
    def total(self) -> int:
        return self.pharmacies + self.inventory + self.staff

    def summary(self) -> str:
        return (
            f"{self.pharmacies} pharmacies, {self.inventory} inventory items, "
            f"{self.staff} staff accounts"
            + (
                f" ({self.skipped_inventory} inventory rows skipped)"
                if self.skipped_inventory
                else ""
            )
        )


def load_seed_payload(path: Path | None = None) -> dict:
    source = path or SEED_PATH
    with source.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _apply_pharmacy(pharmacy: Pharmacy, entry: dict) -> None:
    pharmacy.name = entry["name"].strip()
    pharmacy.phone = entry.get("phone", "").strip()
    pharmacy.address = entry.get("address", "").strip()
    pharmacy.landmark = entry.get("landmark", "").strip()
    pharmacy.city = entry.get("city", "Bhopal").strip()
    pharmacy.pincode = entry.get("pincode", "").strip()
    pharmacy.latitude = entry.get("latitude")
    pharmacy.longitude = entry.get("longitude")
    pharmacy.is_active = bool(entry.get("is_active", True))
    pharmacy.is_simulated = bool(entry.get("is_simulated", True))
    pharmacy.avg_prep_minutes = int(entry.get("avg_prep_minutes", 15))
    pharmacy.service_radius_km = float(entry.get("service_radius_km", 5.0))
    pharmacy.opening_hours = entry.get("opening_hours", "09:00-23:00")


def _apply_inventory(item: PharmacyInventory, entry: dict) -> None:
    item.brand = entry.get("brand", "").strip()
    item.strength = entry.get("strength", "").strip()
    item.formulation = entry.get("formulation", "").strip()
    item.stock_quantity = int(entry.get("stock_quantity", 0))
    item.price = float(entry.get("price", 0))
    item.prescription_required = bool(entry.get("prescription_required", False))
    item.is_available = bool(entry.get("is_available", True))
    item.is_simulated = bool(entry.get("is_simulated", True))


def load_seed(
    db: Session,
    *,
    replace: bool = False,
    include_staff: bool = True,
    path: Path | None = None,
) -> DeliverySeedResult:
    """Insert (or re-sync) the simulated delivery seed. Returns write counts."""
    payload = load_seed_payload(path)
    result = DeliverySeedResult()

    # --- Pharmacies --------------------------------------------------------
    pharmacy_entries = payload.get("pharmacies", [])
    pharmacies_by_code: dict[str, Pharmacy] = {}
    for entry in pharmacy_entries:
        code = entry["code"]
        pharmacy = db.scalar(select(Pharmacy).where(Pharmacy.code == code))
        if pharmacy is None:
            pharmacy = Pharmacy(code=code)
            _apply_pharmacy(pharmacy, entry)
            db.add(pharmacy)
            result.pharmacies += 1
        elif replace:
            _apply_pharmacy(pharmacy, entry)
            result.pharmacies += 1
        pharmacies_by_code[code] = pharmacy
    db.flush()

    # --- Inventory ---------------------------------------------------------
    medicine_ids = {
        slug: medicine_id
        for slug, medicine_id in db.execute(select(Medicine.slug, Medicine.id)).all()
    }
    pharmacy_ids = [pharmacy.id for pharmacy in pharmacies_by_code.values()]
    existing_inventory = {
        (item.pharmacy_id, item.sku): item
        for item in db.scalars(
            select(PharmacyInventory).where(
                PharmacyInventory.pharmacy_id.in_(pharmacy_ids)
            )
        ).all()
    }

    for entry in payload.get("inventory", []):
        pharmacy = pharmacies_by_code.get(entry["pharmacy_code"])
        if pharmacy is None:
            result.skipped_inventory += 1
            logger.warning(
                "Delivery seed: unknown pharmacy code %s", entry["pharmacy_code"]
            )
            continue

        medicine_id = medicine_ids.get(entry["medicine_slug"])
        if medicine_id is None:
            result.skipped_inventory += 1
            logger.warning(
                "Delivery seed: medicine slug %s is not in the catalogue",
                entry["medicine_slug"],
            )
            continue

        key = (pharmacy.id, entry["sku"])
        item = existing_inventory.get(key)
        if item is None:
            item = PharmacyInventory(
                pharmacy_id=pharmacy.id,
                medicine_id=medicine_id,
                sku=entry["sku"],
            )
            _apply_inventory(item, entry)
            db.add(item)
            existing_inventory[key] = item
            result.inventory += 1
        elif replace:
            item.medicine_id = medicine_id
            _apply_inventory(item, entry)
            result.inventory += 1

    # --- Demo staff accounts ----------------------------------------------
    if include_staff:
        for entry in payload.get("staff", []):
            email = entry["email"].strip().lower()
            role = entry.get("role", "customer")
            if role not in ALL_ROLES:
                logger.warning(
                    "Delivery seed: skipping %s with unknown role %s", email, role
                )
                continue

            user = db.scalar(select(User).where(User.email == email))
            pharmacy = pharmacies_by_code.get(entry.get("pharmacy_code", ""))
            if user is None:
                user = User(
                    name=entry["name"].strip(),
                    email=email,
                    password_hash=hash_password(entry["password"]),
                    role=role,
                    phone=entry.get("phone", "").strip(),
                    pharmacy_id=pharmacy.id if pharmacy else None,
                )
                db.add(user)
                result.staff += 1
            elif replace:
                user.name = entry["name"].strip()
                user.role = role
                user.phone = entry.get("phone", "").strip()
                user.pharmacy_id = pharmacy.id if pharmacy else None
                result.staff += 1

    db.commit()
    if result.total or result.skipped_inventory:
        logger.info("Delivery seed: %s", result.summary())
    return result


def ensure_seed_delivery(db: Session) -> DeliverySeedResult:
    """Ensure the simulated pharmacies, inventory and demo staff exist."""
    return load_seed(
        db,
        replace=False,
        include_staff=settings.delivery_seed_demo_accounts,
    )
