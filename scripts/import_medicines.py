"""Import a professionally verified medicine catalogue from CSV.

Usage (from the repository root):

    backend\\.venv\\Scripts\\python.exe scripts\\import_medicines.py --file my_catalogue.csv
    backend\\.venv\\Scripts\\python.exe scripts\\import_medicines.py --file my_catalogue.csv --dry-run
    backend\\.venv\\Scripts\\python.exe scripts\\import_medicines.py --show-template

Start from ``backend/data/medicines/catalogue_template.csv``. Every row must name
its source; a row marked ``verified`` must also give a URL. Rows that state a
dose are rejected — the engine explains prescriptions but never recommends one.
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
from services.medicines.importer import (  # noqa: E402
    COLUMNS,
    CatalogueError,
    import_catalogue_file,
)

TEMPLATE = BACKEND_DIR / "data" / "medicines" / "catalogue_template.csv"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", type=Path, help="CSV file to import")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="validate and report, but roll the changes back",
    )
    parser.add_argument(
        "--show-template",
        action="store_true",
        help="print the expected CSV header and the template path",
    )
    arguments = parser.parse_args()

    if arguments.show_template:
        print(",".join(COLUMNS))
        print(f"\nTemplate: {TEMPLATE}")
        return 0

    if not arguments.file:
        parser.error("--file is required (or use --show-template)")

    init_db()
    db = SessionLocal()
    try:
        summary = import_catalogue_file(db, arguments.file, dry_run=arguments.dry_run)
    except CatalogueError as exc:
        print(f"Import rejected: {exc}", file=sys.stderr)
        return 1
    finally:
        db.close()

    verb = "Would import" if summary.dry_run else "Imported"
    print(
        f"{verb} {summary.total} medicine(s): "
        f"{summary.created} new, {summary.updated} updated."
    )
    for slug in summary.slugs:
        print(f"  - {slug}")
    if summary.dry_run:
        print("Dry run: no changes were saved.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
