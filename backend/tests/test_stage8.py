"""Tests for stage 8: progress statistics (summary, heatmap, comprehension, vocabulary, history)."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
import warnings
from datetime import date, timedelta
from pathlib import Path

warnings.filterwarnings("ignore", message="Using `httpx` with `starlette.testclient`")

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

_TMP_DIR = tempfile.TemporaryDirectory()
os.environ["KAPSA_DB_PATH"] = str(Path(_TMP_DIR.name) / "stage8.db")
os.environ["KAPSA_ENV_PATH"] = str(Path(_TMP_DIR.name) / ".env")

from fastapi.testclient import TestClient  # noqa: E402

from app import db  # noqa: E402
from app.main import app  # noqa: E402


class ProgressApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        isolated_db = Path(_TMP_DIR.name) / "stage8_isolated.db"
        if isolated_db.exists():
            isolated_db.unlink()
        os.environ["KAPSA_DB_PATH"] = str(isolated_db)
        os.environ["KAPSA_ENV_PATH"] = str(Path(_TMP_DIR.name) / "stage8_isolated.env")
        cls._client_cm = TestClient(app)
        cls.client = cls._client_cm.__enter__()

    @classmethod
    def tearDownClass(cls) -> None:
        cls._client_cm.__exit__(None, None, None)
        _TMP_DIR.cleanup()

    def setUp(self) -> None:
        with db.get_conn() as conn:
            conn.execute("DELETE FROM pocket_items")
            conn.execute("DELETE FROM events")
            conn.execute("DELETE FROM texts")
            conn.execute("DELETE FROM feed_cache")

    def _day(self, offset: int = 0) -> str:
        return (date.today() + timedelta(days=offset)).isoformat()

    def _event(
        self,
        event_type: str,
        offset: int = 0,
        *,
        lemma: str | None = None,
        meta: dict | None = None,
    ) -> None:
        with db.get_conn() as conn:
            conn.execute(
                "INSERT INTO events (ts, day, type, lemma, text_id, meta) VALUES (?, ?, ?, ?, NULL, ?)",
                (
                    f"{self._day(offset)} 12:00:00",
                    self._day(offset),
                    event_type,
                    lemma,
                    json.dumps(meta, ensure_ascii=False) if meta is not None else None,
                ),
            )

    def _text(
        self,
        title: str,
        *,
        status: str = "finished",
        finished_offset: int | None = None,
        finished_at: str | None = None,
        comprehension: float | None = None,
        word_count: int = 100,
        unknown_count: int | None = None,
        source: str | None = None,
    ) -> int:
        if finished_at is None and finished_offset is not None:
            finished_at = f"{self._day(finished_offset)} 10:00:00"
        with db.get_conn() as conn:
            cursor = conn.execute(
                "INSERT INTO texts (title, content, source, status, finished_at, comprehension, word_count, unknown_count) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (title, "Text obsahu.", source, status, finished_at, comprehension, word_count, unknown_count),
            )
            return int(cursor.lastrowid)

    def _pocket_item(self, kind: str, text: str, lemma: str | None, status: str = "learning") -> None:
        with db.get_conn() as conn:
            conn.execute(
                "INSERT INTO pocket_items (kind, text, lemma, status) VALUES (?, ?, ?, ?)",
                (kind, text, lemma, status),
            )

    def _progress(self) -> dict:
        res = self.client.get("/api/progress")
        self.assertEqual(res.status_code, 200, res.text)
        return res.json()

    def test_empty_progress(self) -> None:
        data = self._progress()
        self.assertEqual(
            data["summary"],
            {
                "texts_finished_total": 0,
                "texts_finished_week": 0,
                "pocket_words": 0,
                "pocket_known": 0,
                "unique_words_looked_up": 0,
                "streak_days": 0,
                "best_streak_days": 0,
                "study_days_total": 0,
            },
        )
        activity = data["activity"]
        self.assertEqual(len(activity["days"]), 84)
        self.assertEqual(activity["today"], self._day(0))
        start = date.fromisoformat(activity["start"])
        end = date.fromisoformat(activity["end"])
        self.assertEqual(start.weekday(), 0)  # Monday
        self.assertEqual(end.weekday(), 6)  # Sunday
        current_monday = date.today() - timedelta(days=date.today().weekday())
        self.assertEqual(start, current_monday - timedelta(weeks=11))
        self.assertEqual(end, current_monday + timedelta(days=6))
        self.assertEqual([day["date"] for day in activity["days"]], [
            (start + timedelta(days=offset)).isoformat() for offset in range(84)
        ])
        self.assertTrue(all(day["count"] == 0 for day in activity["days"]))
        self.assertEqual(data["comprehension"], {"average_percent": None, "texts_count": 0})
        self.assertEqual(data["vocabulary"], {"series": [], "total_added": 0, "total_known_ever": 0})
        self.assertEqual(data["history"], [])
        self.assertEqual(data["sticky_words"], [])

    def test_activity_and_streaks(self) -> None:
        self._event("word_lookup", 0, lemma="jít")
        self._event("pocket_known", -1, lemma="jít")
        self._event("pocket_add", -1, lemma="jít", meta={"kind": "word", "text": "jdeme"})
        self._event("text_finished", -2)
        # Non-study events must not make a day active.
        self._event("text_opened", -3)
        self._event("pocket_reopen", -4, lemma="jít")
        # An older 4-day run, separated from the current 3-day run by a gap.
        for offset in (-10, -9, -8, -7):
            self._event("word_lookup", offset, lemma="škola")

        data = self._progress()
        summary = data["summary"]
        self.assertEqual(summary["streak_days"], 3)
        self.assertEqual(summary["best_streak_days"], 4)
        self.assertEqual(summary["study_days_total"], 7)

        counts = {day["date"]: day["count"] for day in data["activity"]["days"]}
        self.assertEqual(counts[self._day(0)], 1)
        self.assertEqual(counts[self._day(-1)], 2)
        self.assertEqual(counts[self._day(-2)], 1)
        self.assertEqual(counts[self._day(-3)], 0)
        self.assertEqual(counts[self._day(-4)], 0)
        self.assertEqual(counts[self._day(-8)], 1)
        self.assertEqual(len(counts), 84)

        # Events outside the 12-week window are not shown in the heatmap.
        self._event("word_lookup", -100, lemma="jít")
        counts_after = {day["date"]: day["count"] for day in self._progress()["activity"]["days"]}
        self.assertNotIn(self._day(-100), counts_after)

    def test_streak_uses_yesterday_when_today_is_not_started(self) -> None:
        self._event("word_lookup", -1, lemma="jít")
        self._event("phrase_translate", -2)
        data = self._progress()
        self.assertEqual(data["summary"]["streak_days"], 2)
        self.assertEqual(data["summary"]["best_streak_days"], 2)

        with db.get_conn() as conn:
            conn.execute("DELETE FROM events")
        self._event("word_lookup", -2, lemma="jít")
        self._event("word_lookup", -1, lemma="jít")
        # Today is inactive, yesterday is inactive (only day before yesterday active) -> no current streak.
        with db.get_conn() as conn:
            conn.execute("DELETE FROM events WHERE day = ?", (self._day(-1),))
        data = self._progress()
        self.assertEqual(data["summary"]["streak_days"], 0)
        self.assertEqual(data["summary"]["best_streak_days"], 1)

        # Today active extends the streak; best streak stays the older 4-day run until beaten.
        with db.get_conn() as conn:
            conn.execute("DELETE FROM events")
        for offset in (-10, -9, -8, -7):
            self._event("pocket_add", offset, lemma="jít", meta={"kind": "word"})
        self.assertEqual(self._progress()["summary"]["streak_days"], 0)
        self.assertEqual(self._progress()["summary"]["best_streak_days"], 4)
        self._event("word_lookup", 0, lemma="jít")
        self.assertEqual(self._progress()["summary"]["streak_days"], 1)
        self.assertEqual(self._progress()["summary"]["best_streak_days"], 4)

    def test_summary_counts(self) -> None:
        self._text("Сегодня", finished_offset=0, comprehension=0.5)
        self._text("Вчера", finished_offset=-1)  # finished, comprehension unknown
        self._text("Два дня назад", finished_offset=-2)
        self._text("Три дня назад", finished_offset=-3)
        self._text("Шесть дней назад", finished_offset=-6)
        self._text("Семь дней назад", finished_offset=-7)
        self._text("Читаю", status="reading")

        self._pocket_item("word", "jdeme", "jít", "learning")
        self._pocket_item("word", "škola", "škola", "known")
        self._pocket_item("word", "hrad", "hrad", "known")
        self._pocket_item("phrase", "Dnes jdeme do školy.", None, "known")

        self._event("word_lookup", 0, lemma="jít")
        self._event("word_lookup", 0, lemma="jít")
        self._event("word_lookup", -1, lemma="JÍT")
        self._event("word_lookup", -1, lemma="škola")
        self._event("word_lookup", -1, lemma=None)
        self._event("word_lookup", -1, lemma="")
        self._event("phrase_translate", -1, lemma="hrad")

        data = self._progress()
        summary = data["summary"]
        self.assertEqual(summary["texts_finished_total"], 6)
        self.assertEqual(summary["texts_finished_week"], 5)  # today .. today-6 inclusive
        self.assertEqual(summary["pocket_words"], 3)
        self.assertEqual(summary["pocket_known"], 2)
        self.assertEqual(summary["unique_words_looked_up"], 2)

    def test_comprehension_and_history(self) -> None:
        # 11 finished texts: newest has comprehension 0.05, oldest 0.55; only the last 10 (0.05..0.50) count.
        for i in range(1, 12):
            self._text(f"Текст {i}", finished_offset=-i, comprehension=round(i * 0.05, 2), unknown_count=10)
        # Newest finished text has no comprehension estimate -> excluded from average, shown in history.
        newest = self._text(
            "Без оценки", finished_offset=0, comprehension=None, word_count=40, unknown_count=None, source="Test.cz"
        )
        reading = self._text("Ещё читаю", status="reading")

        data = self._progress()
        self.assertEqual(data["comprehension"]["texts_count"], 10)
        self.assertAlmostEqual(data["comprehension"]["average_percent"], 27.5, places=3)

        history = data["history"]
        self.assertEqual(history[0]["id"], newest)
        self.assertEqual(history[0]["title"], "Без оценки")
        self.assertIsNone(history[0]["comprehension"])
        self.assertEqual(history[0]["source"], "Test.cz")
        self.assertEqual(len(history), 12)
        self.assertNotIn(reading, [item["id"] for item in history])
        self.assertEqual(
            [item["title"] for item in history[1:4]],
            ["Текст 1", "Текст 2", "Текст 3"],
        )
        self.assertEqual(
            set(history[0]),
            {"id", "title", "source", "status", "finished_at", "comprehension", "word_count", "unknown_count", "added_at"},
        )

    def test_vocabulary_growth_curve(self) -> None:
        self._event("pocket_add", -5, lemma="jít", meta={"kind": "word", "text": "jdeme"})
        self._event("pocket_add", -3, lemma="jít", meta={"kind": "word", "text": "jdu"})  # duplicate lemma
        self._event("pocket_add", -3, lemma="škola", meta={"kind": "word", "text": "školy"})
        self._event("pocket_add", -2, lemma=None, meta={"kind": "phrase", "text": "Dnes jdeme do školy."})
        self._event("pocket_add", -2, lemma="fráze", meta={"kind": "phrase"})  # phrases are not words
        self._event("pocket_known", -1, lemma="jít")
        self._event("pocket_add", -1, lemma="hrad", meta={"kind": "word", "text": "hrady"})
        self._event("pocket_known", 0, lemma="jít")  # duplicate known
        self._event("pocket_known", 0, lemma="dům")
        self._event("pocket_reopen", 0, lemma="jít")  # reopening does not erase "ever known"
        self._event("word_lookup", 0, lemma="jít")  # lookups do not affect these curves

        # Current pocket state is independent from the "ever known" curve.
        self._pocket_item("word", "jdeme", "jít", "learning")
        self._pocket_item("word", "dům", "dům", "known")

        vocab = self._progress()["vocabulary"]
        self.assertEqual(vocab["total_added"], 3)
        self.assertEqual(vocab["total_known_ever"], 2)
        series = vocab["series"]
        self.assertEqual(len(series), 6)
        self.assertEqual([point["date"] for point in series], [self._day(offset) for offset in (-5, -4, -3, -2, -1, 0)])
        self.assertEqual([(p["added"], p["known"]) for p in series], [
            (1, 0),
            (1, 0),
            (2, 0),
            (2, 0),
            (3, 1),
            (3, 2),
        ])
        self.assertEqual(self._progress()["summary"]["pocket_known"], 1)

    def test_vocabulary_known_without_add_starts_curve(self) -> None:
        self._event("pocket_known", -2, lemma="dům")
        vocab = self._progress()["vocabulary"]
        self.assertEqual(vocab["total_added"], 0)
        self.assertEqual(vocab["total_known_ever"], 1)
        self.assertEqual([(p["added"], p["known"]) for p in vocab["series"]], [(0, 1), (0, 1), (0, 1)])
        self.assertEqual(vocab["series"][0]["date"], self._day(-2))

    def test_sticky_words(self) -> None:
        for offset in (-3, -2, -1):
            self._event("word_lookup", offset, lemma="jít")
        for offset in (-4, -3, -2, -1):
            self._event("word_lookup", offset, lemma="les")
        self._event("word_lookup", 0, lemma="dům")
        self._event("word_lookup", 0, lemma="dům")
        for _ in range(5):
            self._event("word_lookup", 0, lemma="škola")
        for _ in range(3):
            self._event("word_lookup", 0, lemma="hrad")
        self._event("phrase_translate", 0, lemma="jít")

        self._pocket_item("word", "školy", "škola", "learning")
        self._event("pocket_add", -1, lemma="hrad", meta={"kind": "word", "text": "hrady"})
        # A deleted pocket word (no longer in pocket_items) that was added once before is not "never added".
        self._pocket_item("phrase", "Dnes jdeme do školy.", None, "learning")

        sticky = self._progress()["sticky_words"]
        self.assertEqual(
            [(item["lemma"], item["lookups"], item["last_day"]) for item in sticky],
            [("les", 4, self._day(-1)), ("jít", 3, self._day(-1))],
        )


if __name__ == "__main__":
    unittest.main()
