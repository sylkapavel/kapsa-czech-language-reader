"""Add the starter Czech texts to the Kapsa library.

Usage (from the project root):
    .venv\\Scripts\\python.exe scripts\\seed_texts.py

Existing texts are kept. Starter texts that are already in the library are skipped.
On a brand-new database the app adds them automatically on first start.
"""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import db, seed  # noqa: E402


def main() -> int:
    db.init_db()
    try:
        added = seed.add_seed_texts(only_if_empty=False)
    except seed.SeedError as exc:
        print(f"ERROR: {exc}")
        return 1
    with db.get_conn() as conn:
        total = int(conn.execute("SELECT COUNT(*) FROM texts").fetchone()[0])
    print(f"Added starter texts: {added}. Total texts in library: {total}.")
    print(f"Database: {db.get_db_path()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
