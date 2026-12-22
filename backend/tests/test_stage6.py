"""Tests for stage 6: starter texts seed and first-run library behavior."""

from __future__ import annotations

import os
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
os.environ["KAPSA_DB_PATH"] = str(Path(_TMP_DIR.name) / "stage6.db")
os.environ["KAPSA_ENV_PATH"] = str(Path(_TMP_DIR.name) / ".env")

from fastapi.testclient import TestClient  # noqa: E402

from app import db, seed  # noqa: E402
from app.main import app  # noqa: E402

SEED_TITLES = ["Ráno v Praze", "Kavárna na rohu", "Výlet na Karlštejn"]


class SeedApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        # Use a separate database file: other test modules also set KAPSA_DB_PATH on import.
        isolated_db = Path(_TMP_DIR.name) / "stage6_isolated.db"
        if isolated_db.exists():
            isolated_db.unlink()
        os.environ["KAPSA_DB_PATH"] = str(isolated_db)
        os.environ["KAPSA_ENV_PATH"] = str(Path(_TMP_DIR.name) / "stage6_isolated.env")
        cls._client_cm = TestClient(app)
        cls.client = cls._client_cm.__enter__()
        # Captured right after the app started: a fresh database must already have starter texts.
        cls.initial_texts = cls.client.get("/api/texts").json()
        cls.initial_details = [
            cls.client.get(f"/api/texts/{item['id']}").json() for item in cls.initial_texts
        ]

    @classmethod
    def tearDownClass(cls) -> None:
        cls._client_cm.__exit__(None, None, None)
        _TMP_DIR.cleanup()

    def setUp(self) -> None:
        with db.get_conn() as conn:
            conn.execute("DELETE FROM pocket_items")
            conn.execute("DELETE FROM events")
            conn.execute("DELETE FROM texts")
        self.assertEqual(seed.ensure_seeded(), 3)

    def _titles(self) -> list[str]:
        return [item["title"] for item in self.client.get("/api/texts").json()]

    def test_startup_auto_seeded_library(self) -> None:
        self.assertEqual(sorted(item["title"] for item in self.initial_texts), sorted(SEED_TITLES))
        seed_by_title = {text["title"]: text["content"] for text in seed.load_seed_texts()}
        for item, detail in zip(self.initial_texts, self.initial_details):
            self.assertEqual(item["status"], "new")
            self.assertIsNone(item["source"])
            self.assertIsNone(item["comprehension"])
            self.assertGreater(item["word_count"], 40)
            self.assertEqual(detail["content"], seed_by_title[item["title"]])
            self.assertEqual(len(detail["analysis"]["paragraphs"]), 1)
            self.assertEqual(detail["analysis"]["word_count"], item["word_count"])
            self.assertEqual(detail["looked_up"], [])
            self.assertEqual(detail["pocket"], [])

    def test_seed_file_contents(self) -> None:
        items = seed.load_seed_texts()
        self.assertEqual([item["title"] for item in items], SEED_TITLES)
        self.assertEqual(len({item["title"] for item in items}), 3)
        for item in items:
            self.assertGreater(len(item["content"]), 200)
            self.assertGreater(len(item["content"].split()), 40)

    def test_ensure_seeded_only_when_library_is_empty(self) -> None:
        # Library already has the three starter texts.
        self.assertEqual(seed.ensure_seeded(), 0)
        self.assertEqual(seed.add_seed_texts(), 0)
        self.assertEqual(len(self._titles()), 3)

        # Empty library: first-run seeding adds all three texts.
        with db.get_conn() as conn:
            conn.execute("DELETE FROM texts")
        self.assertEqual(self._titles(), [])
        self.assertEqual(seed.ensure_seeded(), 3)
        self.assertEqual(sorted(self._titles()), sorted(SEED_TITLES))
        self.assertEqual(seed.ensure_seeded(), 0)

        # Non-empty library with a user's text: first-run seeding leaves it untouched.
        with db.get_conn() as conn:
            conn.execute("DELETE FROM texts")
        created = self.client.post(
            "/api/texts",
            json={"title": "Můj text", "content": "Toto je můj vlastní český text pro čtení."},
        )
        self.assertEqual(created.status_code, 201)
        self.assertEqual(seed.ensure_seeded(), 0)
        self.assertEqual(self._titles(), ["Můj text"])

        # The manual script-style seed adds only the missing starter texts.
        self.assertEqual(seed.add_seed_texts(), 3)
        titles = self._titles()
        self.assertEqual(len(titles), 4)
        self.assertIn("Můj text", titles)
        for title in SEED_TITLES:
            self.assertIn(title, titles)
        self.assertEqual(seed.add_seed_texts(), 0)

    def test_broken_seed_file_handling(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)

        self.assertEqual(seed.load_seed_texts(folder / "missing.json"), [])
        self.assertEqual(seed.add_seed_texts(path=folder / "missing.json"), 0)

        bad_json = folder / "bad.json"
        bad_json.write_text("{not json", encoding="utf-8")
        with self.assertRaises(seed.SeedError):
            seed.load_seed_texts(bad_json)
        with self.assertRaises(seed.SeedError):
            seed.add_seed_texts(path=bad_json)

        not_list = folder / "object.json"
        not_list.write_text('{"title": "x"}', encoding="utf-8")
        with self.assertRaises(seed.SeedError):
            seed.load_seed_texts(not_list)

        partial = folder / "partial.json"
        partial.write_text(
            '[{"title": "Bez textu"}, {"title": "  ", "content": "x"}, {"title": "Titulek", "content": "Text"}]',
            encoding="utf-8",
        )
        self.assertEqual(seed.load_seed_texts(partial), [{"title": "Titulek", "content": "Text"}])

        empty = folder / "empty.json"
        empty.write_text("[]", encoding="utf-8")
        self.assertEqual(seed.load_seed_texts(empty), [])


if __name__ == "__main__":
    unittest.main()
