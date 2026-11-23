"""Seed the simulated specialist doctor directory.

Usage (from the repository root):

    backend\\.venv\\Scripts\\python.exe scripts\\seed_doctors.py
    backend\\.venv\\Scripts\\python.exe scripts\\seed_doctors.py --replace

The script only writes simulated demonstration data from
``backend/data/doctors/seed.json``. It is idempotent and safe to re-run.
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
from services.doctors.seed import load_seed  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--replace",
        action="store_true",
        help="Re-sync doctor fields from the seed file.",
    )
    args = parser.parse_args()

    init_db()
    db = SessionLocal()
    try:
        result = load_seed(db, replace=args.replace)
        print(f"Doctor seed complete: {result.summary()}.")
        if not args.replace:
            print("Existing rows were left unchanged. Use --replace to re-sync.")
        print(
            "Every doctor, clinic, fee and availability window is simulated "
            "demonstration data."
        )
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
