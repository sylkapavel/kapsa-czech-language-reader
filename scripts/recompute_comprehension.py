"""Recalculate comprehension/unknown_count for already finished texts.

Uses the current rule: unfamiliar words are only lemmas that were looked up in that text
and are not in the pocket; all other words count as familiar.

Usage (from the project root):
    .venv\\Scripts\\python.exe scripts\\recompute_comprehension.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import db, progress  # noqa: E402


def main() -> int:
    db.init_db()
    updated = 0
    skipped = 0
    with db.get_conn() as conn:
        rows = conn.execute(
            "SELECT id, analysis_json FROM texts WHERE status = 'finished' ORDER BY id"
        ).fetchall()
        for row in rows:
            try:
                analysis = json.loads(row["analysis_json"] or "{}")
            except ValueError:
                skipped += 1
                continue
            comprehension, unknown_count = progress.text_comprehension(conn, int(row["id"]), analysis)
            if comprehension is None:
                skipped += 1
                continue
            conn.execute(
                "UPDATE texts SET comprehension = ?, unknown_count = ? WHERE id = ?",
                (comprehension, unknown_count, int(row["id"])),
            )
            updated += 1
    print(f"Recalculated comprehension for {updated} finished texts (skipped: {skipped}).")
    print(f"Database: {db.get_db_path()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
