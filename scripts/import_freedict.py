"""Import the FreeDict Czech -> Russian dictionary (ces-rus TEI) into SQLite.

Usage (from the project root):
    .venv\\Scripts\\python.exe scripts\\import_freedict.py [--force] [--source PATH]

Without --force the import is skipped when the dictionary table already has rows.
The web app also imports the bundled dictionary automatically on first start.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import db, dictionary  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Import FreeDict ces-rus into Kapsa SQLite.")
    parser.add_argument("--source", type=Path, default=dictionary.DICT_SOURCE, help="path to ces-rus.tei")
    parser.add_argument("--force", action="store_true", help="re-import even if the table is not empty")
    args = parser.parse_args()

    source: Path = args.source
    if not source.is_file():
        print(f"ERROR: dictionary source not found: {source}")
        return 1

    db.init_db()
    with db.get_conn() as conn:
        existing = int(conn.execute("SELECT COUNT(*) FROM dictionary").fetchone()[0])
        if existing and not args.force:
            print(f"Dictionary already imported ({existing} entries). Use --force to re-import.")
            return 0
        count = dictionary.import_tei(conn, source)

    print(f"Imported {count} dictionary entries from {source}")
    print(f"Database: {db.get_db_path()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
