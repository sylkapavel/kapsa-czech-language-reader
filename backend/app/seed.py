"""Starter Czech texts for Kapsa (seed data lives in backend/data/seed_texts.json)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from . import db, morph

SEED_PATH = db.BACKEND_DIR / "data" / "seed_texts.json"


class SeedError(RuntimeError):
    """Raised when the seed file is missing, broken or cannot be imported."""


def load_seed_texts(path: Path = SEED_PATH) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SeedError(f"Не удалось прочитать файл стартовых текстов: {path}") from exc
    if not isinstance(data, list):
        raise SeedError(f"Файл стартовых текстов должен содержать список: {path}")
    items: list[dict[str, str]] = []
    for raw in data:
        if not isinstance(raw, dict):
            continue
        title = str(raw.get("title") or "").strip()
        content = str(raw.get("content") or "").strip()
        if title and content:
            items.append({"title": title, "content": content})
    return items


def _signatures(conn: Any) -> set[tuple[str, str]]:
    rows = conn.execute("SELECT title, content FROM texts").fetchall()
    return {(str(row["title"]), str(row["content"]).strip()) for row in rows}


def add_seed_texts(*, only_if_empty: bool = False, path: Path = SEED_PATH) -> int:
    """Add starter texts that are not in the library yet; returns how many were added.

    With only_if_empty=True nothing is added when the library already has any texts
    (used on the first app start). With only_if_empty=False missing starter texts are
    added to an existing library (used by scripts/seed_texts.py).
    """
    items = load_seed_texts(path)
    if not items:
        return 0

    with db.get_conn() as conn:
        existing = _signatures(conn)
        if only_if_empty and existing:
            return 0
        pending = [item for item in items if (item["title"], item["content"]) not in existing]
    if not pending:
        return 0

    analyzed: list[tuple[dict[str, str], dict[str, Any]]] = []
    for item in pending:
        try:
            analysis = morph.analyze_text(item["content"])
        except Exception as exc:
            raise SeedError(f"Не удалось разобрать стартовый текст «{item['title']}»: {exc}") from exc
        if analysis["word_count"] > 0:
            analyzed.append((item, analysis))
    if not analyzed:
        return 0

    with db.get_conn() as conn:
        # Re-check in case the library changed while the texts were being analyzed.
        existing = _signatures(conn)
        added = 0
        for item, analysis in analyzed:
            if (item["title"], item["content"]) in existing:
                continue
            conn.execute(
                "INSERT INTO texts (title, content, status, word_count, analysis_json) "
                "VALUES (?, ?, 'new', ?, ?)",
                (
                    item["title"],
                    item["content"],
                    analysis["word_count"],
                    json.dumps(analysis, ensure_ascii=False),
                ),
            )
            added += 1
    return added


def ensure_seeded() -> int:
    """First-run seeding: add starter texts only when the library is completely empty."""
    return add_seed_texts(only_if_empty=True)
