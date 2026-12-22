"""Tests for stage 3: offline FreeDict Czech -> Russian dictionary."""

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
os.environ["KAPSA_DB_PATH"] = str(Path(_TMP_DIR.name) / "stage3.db")

from fastapi.testclient import TestClient  # noqa: E402

from app import db, dictionary  # noqa: E402
from app.main import app  # noqa: E402

SAMPLE_TEI = """<?xml version="1.0" encoding="UTF-8"?>
<TEI xmlns="http://www.tei-c.org/ns/1.0">
  <text><body>
    <entry>
      <form><orth>dnes</orth></form>
      <gramGrp><pos>adv</pos></gramGrp>
      <sense>
        <cit type="trans" xml:lang="ru">
          <quote>сего́дня</quote>
          <quote>в настоя́щее вре́мя</quote>
          <quote>сего́дня</quote>
        </cit>
        <sense><def>v tento den</def></sense>
      </sense>
      <sense>
        <cit type="trans" xml:lang="ru"><quote>тепе́рь</quote></cit>
      </sense>
    </entry>
    <entry>
      <form><orth>dívat se</orth></form>
      <gramGrp><pos>v</pos></gramGrp>
      <sense>
        <cit type="trans" xml:lang="ru">
          <quote>смотре́ть</quote>
          <quote>гляде́ть</quote>
        </cit>
      </sense>
    </entry>
    <entry>
      <form><orth>prázdné</orth></form>
      <gramGrp><pos>n</pos></gramGrp>
      <sense><sense><def>bez překladu</def></sense></sense>
    </entry>
  </body></text>
</TEI>
"""


class DictionaryParserTest(unittest.TestCase):
    def test_parse_tei_xml(self) -> None:
        entries = dictionary.parse_tei_xml(SAMPLE_TEI)
        self.assertEqual([item["headword"] for item in entries], ["dnes", "dívat se"])

        dnes = entries[0]
        self.assertEqual(dnes["headword_lower"], "dnes")
        self.assertEqual(dnes["pos"], "adv")
        # Stress marks removed, duplicates dropped, quote order preserved.
        self.assertEqual(dnes["senses"], [["сегодня", "в настоящее время"], ["теперь"]])
        self.assertNotIn("\u0301", str(dnes))

        divat = entries[1]
        self.assertEqual(divat["headword_lower"], "dívat se")
        self.assertEqual(divat["senses"], [["смотреть", "глядеть"]])

    def test_normalize_key(self) -> None:
        self.assertEqual(dictionary.normalize_key("  Dívat   SE "), "dívat se")
        self.assertEqual(dictionary.clean_text("сего́дня"), "сегодня")

    def test_candidates_include_reflexive_forms(self) -> None:
        self.assertEqual(dictionary._candidates("dívat"), ["dívat", "dívat se", "dívat si"])
        self.assertEqual(dictionary._candidates("bát se"), ["bát se", "bát"])
        self.assertEqual(dictionary._candidates("dívat se"), ["dívat se", "dívat"])
        self.assertEqual(dictionary._candidates("  "), [])

    def test_pos_labels(self) -> None:
        self.assertEqual(dictionary.POS_RU["v"], "глагол")
        self.assertEqual(dictionary.POS_RU["n"], "существительное")
        self.assertEqual(dictionary.POS_RU["setPhrase"], "устойчивое выражение")

    def test_import_into_temp_connection(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        source = Path(tmp.name) / "sample.tei"
        source.write_text(SAMPLE_TEI, encoding="utf-8")
        conn = sqlite3.connect(":memory:")
        try:
            conn.execute(
                "CREATE TABLE dictionary (id INTEGER PRIMARY KEY AUTOINCREMENT, headword TEXT NOT NULL, "
                "headword_lower TEXT NOT NULL, pos TEXT NOT NULL DEFAULT '', senses_json TEXT NOT NULL)"
            )
            count = dictionary.import_tei(conn, source)
            self.assertEqual(count, 2)
            rows = conn.execute("SELECT headword, pos FROM dictionary ORDER BY id").fetchall()
            self.assertEqual(rows, [("dnes", "adv"), ("dívat se", "v")])
            # Re-import replaces rows instead of duplicating them.
            dictionary.import_tei(conn, source)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM dictionary").fetchone()[0], 2)
        finally:
            conn.close()


class DictionaryApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._client_cm = TestClient(app)
        cls.client = cls._client_cm.__enter__()

    @classmethod
    def tearDownClass(cls) -> None:
        cls._client_cm.__exit__(None, None, None)
        _TMP_DIR.cleanup()

    def _lookup(self, lemma: str):
        return self.client.get("/api/dictionary/lookup", params={"lemma": lemma})

    def test_real_dictionary_is_imported(self) -> None:
        with db.get_conn() as conn:
            count = conn.execute("SELECT COUNT(*) FROM dictionary").fetchone()[0]
            stressed = conn.execute("SELECT COUNT(*) FROM dictionary WHERE senses_json LIKE ?", ("%\u0301%",)).fetchone()[0]
        self.assertEqual(count, 13736)
        self.assertEqual(stressed, 0)

    def test_lookup_jit(self) -> None:
        res = self._lookup("jít")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertTrue(data["found"])
        self.assertEqual(data["matched"], "jít")
        entry = data["entries"][0]
        self.assertEqual(entry["headword"], "jít")
        self.assertEqual(entry["pos_ru"], "глагол")
        self.assertEqual(entry["senses"][0], ["идти", "ходить", "пойти"])

    def test_lookup_skola_multiple_senses(self) -> None:
        data = self._lookup("škola").json()
        self.assertTrue(data["found"])
        self.assertEqual(data["entries"][0]["pos_ru"], "существительное")
        self.assertIn("школа", data["entries"][0]["senses"][0])

        byt = self._lookup("být").json()
        self.assertEqual(len(byt["entries"][0]["senses"]), 3)
        self.assertEqual(byt["entries"][0]["senses"][-1], ["являться"])

    def test_lookup_reflexive_fallback(self) -> None:
        data = self._lookup("dívat").json()
        self.assertTrue(data["found"])
        self.assertEqual(data["matched"], "dívat se")
        self.assertEqual(data["entries"][0]["headword"], "dívat se")
        self.assertEqual(data["entries"][0]["senses"][0], ["смотреть", "глядеть"])

    def test_lookup_unknown_and_validation(self) -> None:
        missing = self._lookup("xyzzy").json()
        self.assertFalse(missing["found"])
        self.assertEqual(missing["entries"], [])
        self.assertEqual(self._lookup("   ").status_code, 422)
        self.assertEqual(self.client.get("/api/dictionary/lookup").status_code, 422)


if __name__ == "__main__":
    unittest.main()
