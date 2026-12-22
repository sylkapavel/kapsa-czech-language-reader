"""Smoke tests for the Kapsa skeleton (stage 1)."""

from __future__ import annotations

import os
import sqlite3
import sys
import tempfile
import unittest
import warnings
from pathlib import Path

warnings.filterwarnings("ignore", message="Using `httpx` with `starlette.testclient`")

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

_TMP_DIR = tempfile.TemporaryDirectory()
os.environ["KAPSA_DB_PATH"] = str(Path(_TMP_DIR.name) / "test.db")

from fastapi.testclient import TestClient  # noqa: E402

from app import db  # noqa: E402
from app.main import app  # noqa: E402


class SmokeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._client_cm = TestClient(app)
        cls.client = cls._client_cm.__enter__()

    @classmethod
    def tearDownClass(cls) -> None:
        cls._client_cm.__exit__(None, None, None)
        _TMP_DIR.cleanup()

    def test_health_ok(self) -> None:
        res = self.client.get("/api/health")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["app"], "Kapsa")
        self.assertEqual(data["db"], "ok")

    def test_all_tables_created(self) -> None:
        tables = self.client.get("/api/health").json()["tables"]
        self.assertEqual(sorted(tables), db.EXPECTED_TABLES)
        self.assertEqual(sorted(db.list_tables()), db.EXPECTED_TABLES)

    def test_schema_version(self) -> None:
        conn = sqlite3.connect(os.environ["KAPSA_DB_PATH"])
        try:
            version = conn.execute("PRAGMA user_version").fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(version, db.SCHEMA_VERSION)

    def test_foreign_keys_and_constraints(self) -> None:
        conn = sqlite3.connect(os.environ["KAPSA_DB_PATH"])
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(
                    "INSERT INTO events (day, type, text_id) VALUES ('2026-12-22', 'text_opened', 99999)"
                )
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(
                    "INSERT INTO texts (title, content, status) VALUES ('x', 'y', 'bogus')"
                )
        finally:
            conn.close()

    def test_frontend_is_served(self) -> None:
        res = self.client.get("/")
        self.assertEqual(res.status_code, 200)
        self.assertIn("text/html", res.headers.get("content-type", ""))
        self.assertIn("Kapsa", res.text)


if __name__ == "__main__":
    unittest.main()
