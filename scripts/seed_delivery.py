"""Seed the simulated delivery pharmacies and demo staff accounts.

Usage (from the repository root):

    backend\\.venv\\Scripts\\python.exe scripts\\seed_delivery.py
    backend\\.venv\\Scripts\\python.exe scripts\\seed_delivery.py --replace

The script only writes simulated demonstration data from
``backend/data/delivery/seed.json``. It is idempotent and never resets an
existing demo account password. Medicines are seeded first so inventory rows can
reference the shared catalogue.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"

os.chdir(BACKEND_DIR)
sys.path.insert(0, str(BACKEND_DIR))

from app.database import SessionLocal, init_db  # noqa: E402
from services.delivery.seed import load_seed  # noqa: E402
from services.medicines.seed import ensure_seed_medicines  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--replace",
        action="store_true",
        help="Re-sync pharmacy and inventory fields from the seed file.",
    )
    args = parser.parse_args()

    init_db()
    db = SessionLocal()
    try:
        medicines = ensure_seed_medicines(db)
        if medicines:
            print(f"Seeded {medicines} medicines first.")
        result = load_seed(db, replace=args.replace, include_staff=True)
        print(f"Delivery seed complete: {result.summary()}.")
        if not args.replace:
            print("Existing rows were left unchanged. Use --replace to re-sync.")
        print(
            "Demo staff passwords are documented in docs/DELIVERY.md; "
            "they are for local demonstration only."
        )
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
