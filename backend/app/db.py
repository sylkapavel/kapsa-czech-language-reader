"""SQLite access and schema for Kapsa."""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = BACKEND_DIR / "data" / "kapsa.db"

SCHEMA_VERSION = 2

EXPECTED_TABLES = [
    "dictionary",
    "events",
    "feed_cache",
    "lookups",
    "pocket_items",
    "settings",
    "texts",
]

SCHEMA = """
CREATE TABLE IF NOT EXISTS texts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    url TEXT,
    source TEXT,
    topic TEXT,
    published_at TEXT,
    added_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    status TEXT NOT NULL DEFAULT 'new' CHECK (status IN ('new', 'reading', 'finished')),
    finished_at TEXT,
    last_position INTEGER NOT NULL DEFAULT 0,
    comprehension REAL,
    word_count INTEGER,
    unknown_count INTEGER,
    analysis_json TEXT
);

CREATE TABLE IF NOT EXISTS pocket_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL CHECK (kind IN ('word', 'phrase')),
    text TEXT NOT NULL,
    lemma TEXT,
    translation TEXT,
    context TEXT,
    source_text_id INTEGER REFERENCES texts(id) ON DELETE SET NULL,
    status TEXT NOT NULL DEFAULT 'learning' CHECK (status IN ('learning', 'known')),
    note TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    known_at TEXT
);

CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    day TEXT NOT NULL,
    type TEXT NOT NULL,
    lemma TEXT,
    text_id INTEGER REFERENCES texts(id) ON DELETE SET NULL,
    meta TEXT
);
CREATE INDEX IF NOT EXISTS idx_events_day ON events(day);
CREATE INDEX IF NOT EXISTS idx_events_type ON events(type);
CREATE INDEX IF NOT EXISTS idx_events_lemma ON events(lemma);

CREATE TABLE IF NOT EXISTS lookups (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cache_key TEXT NOT NULL UNIQUE,
    kind TEXT NOT NULL CHECK (kind IN ('word', 'phrase')),
    lemma TEXT,
    response_json TEXT NOT NULL,
    provider TEXT,
    model TEXT,
    tokens_in INTEGER,
    tokens_out INTEGER,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS feed_cache (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    fetched_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- Offline Czech -> Russian dictionary imported from FreeDict (ces-rus TEI).
CREATE TABLE IF NOT EXISTS dictionary (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    headword TEXT NOT NULL,
    headword_lower TEXT NOT NULL,
    pos TEXT NOT NULL DEFAULT '',
    senses_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_dictionary_lower ON dictionary(headword_lower);
"""


def get_db_path() -> Path:
    """Path to the SQLite database; KAPSA_DB_PATH overrides it (used in tests)."""
    override = os.environ.get("KAPSA_DB_PATH")
    return Path(override) if override else DEFAULT_DB_PATH


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    path = get_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Create all tables if they are missing and remember the schema version."""
    with get_conn() as conn:
        conn.executescript(SCHEMA)
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


def list_tables() -> list[str]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT name FROM sqlite_master "
            "WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        ).fetchall()
    return [row["name"] for row in rows]
