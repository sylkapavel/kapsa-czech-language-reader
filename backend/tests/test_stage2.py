"""Tests for stage 2: morphology, text import, reader events."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
import warnings
from datetime import datetime
from pathlib import Path

warnings.filterwarnings("ignore", message="Using `httpx` with `starlette.testclient`")

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

_TMP_DIR = tempfile.TemporaryDirectory()
os.environ["KAPSA_DB_PATH"] = str(Path(_TMP_DIR.name) / "stage2.db")

from fastapi.testclient import TestClient  # noqa: E402

from app import db, extract, morph  # noqa: E402
from app.main import app  # noqa: E402

SAMPLE_TEXT = "Dnes jdeme do školy a mluvíme o novém projektu. Zítra pojedeme na výlet."
ARTICLE_HTML = """
<!doctype html>
<html lang="cs"><head><title>Pražské jaro</title></head>
<body>
<header><nav><a href="/">Domů</a><a href="/kultura">Kultura</a></nav></header>
<article>
<h1>Pražské jaro</h1>
<p>Každý rok na jaře se centrum Prahy promění v jedno velké pódium. Lidé přicházejí z celého světa,
aby si poslechli hudbu, podívali se na divadelní představení a setkali se s přáteli.</p>
<p>Festival trvá několik týdnů a nabízí desítky koncertů. Návštěvníci mohou obdivovat historické
budovy, ochutnat tradiční jídlo a projít se po Karlově mostě.</p>
<p>Večerní program bývá zakončen ohňostrojem nad Vltavou. Mnozí lidé říkají, že to je nejkrásnější
část celého jara.</p>
</article>
<footer>Kontakt | Reklama</footer>
</body></html>
"""


class MorphTest(unittest.TestCase):
    def test_jdeme_lemma_and_labels(self) -> None:
        analysis = morph.analyze_text("Dnes jdeme do školy a mluvíme o novém projektu.")
        tokens = [token for paragraph in analysis["paragraphs"] for token in paragraph]
        by_form = {token["form"]: token for token in tokens}

        jdeme = by_form["jdeme"]
        self.assertEqual(jdeme["lemma"], "jít")
        self.assertEqual(jdeme["upos"], "VERB")
        self.assertEqual(jdeme["pos_ru"], "глагол")
        self.assertIn("множественное число", jdeme["labels"])
        self.assertIn("1-е лицо", jdeme["labels"])
        self.assertIn("несовершенный вид", jdeme["labels"])
        self.assertEqual(jdeme["feats"]["Aspect"], "Imp")

        skoly = by_form["školy"]
        self.assertEqual(skoly["lemma"], "škola")
        self.assertIn("родительный падеж", skoly["labels"])
        self.assertIn("единственное число", skoly["labels"])
        self.assertIn("женский род", skoly["labels"])

        novem = by_form["novém"]
        self.assertEqual(novem["lemma"], "nový")
        self.assertIn("предложный падеж", novem["labels"])

        self.assertEqual(analysis["word_count"], 9)
        self.assertFalse(by_form["."]["word"])
        self.assertFalse(by_form["."]["space"])
        self.assertTrue(by_form["Dnes"]["space"])

    def test_paragraphs_are_preserved(self) -> None:
        analysis = morph.analyze_text("První odstavec.\n\nDruhý odstavec.")
        self.assertEqual(len(analysis["paragraphs"]), 2)
        self.assertEqual(analysis["paragraphs"][0][0]["form"], "První")
        self.assertEqual(analysis["paragraphs"][1][0]["form"], "Druhý")

    def test_feature_labels(self) -> None:
        self.assertEqual(morph.feat_labels({"Gender": "Fem,Neut"}), ["женский род / средний род"])
        self.assertEqual(morph.feat_labels({"Polarity": "Pos", "Tense": "Pres"}), ["настоящее время"])
        self.assertEqual(morph.feat_labels({"Polarity": "Neg"}), ["отрицание"])
        # Animacy is only interesting for masculine gender.
        self.assertEqual(morph.feat_labels({"Gender": "Fem", "Animacy": "Inan"}), ["женский род"])
        self.assertEqual(
            morph.feat_labels({"Gender": "Masc", "Animacy": "Anim", "Case": "Nom"}),
            ["именительный падеж", "мужской род", "одушевлённое"],
        )

    def test_empty_text(self) -> None:
        analysis = morph.analyze_text("   \n  ")
        self.assertEqual(analysis["paragraphs"], [])
        self.assertEqual(analysis["word_count"], 0)


class ExtractTest(unittest.TestCase):
    def test_normalize_url(self) -> None:
        self.assertEqual(extract.normalize_url("example.com/clanek"), "https://example.com/clanek")
        self.assertEqual(extract.normalize_url(" https://a.cz/x "), "https://a.cz/x")
        with self.assertRaises(extract.ExtractError):
            extract.normalize_url("")
        with self.assertRaises(extract.ExtractError):
            extract.normalize_url("not a url")

    def test_extract_from_html(self) -> None:
        article = extract.extract_from_html(ARTICLE_HTML, "https://example.cz/prazske-jaro")
        self.assertEqual(article["title"], "Pražské jaro")
        self.assertEqual(article["url"], "https://example.cz/prazske-jaro")
        self.assertTrue(article["source"])
        self.assertIn("Každý rok na jaře", article["content"])
        self.assertNotIn("Reklama", article["content"])

    def test_extract_from_html_without_text(self) -> None:
        with self.assertRaises(extract.ExtractError):
            extract.extract_from_html("<html><body><nav>Menu</nav></body></html>", "https://example.cz")


class ApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._client_cm = TestClient(app)
        cls.client = cls._client_cm.__enter__()

    @classmethod
    def tearDownClass(cls) -> None:
        cls._client_cm.__exit__(None, None, None)
        _TMP_DIR.cleanup()

    def _create(self, title: str = "Test", content: str = SAMPLE_TEXT) -> int:
        res = self.client.post("/api/texts", json={"title": title, "content": content})
        self.assertEqual(res.status_code, 201, res.text)
        return res.json()["id"]

    def _events(self, text_id: int | None = None, event_type: str | None = None) -> list[dict]:
        with db.get_conn() as conn:
            sql = "SELECT * FROM events WHERE 1 = 1"
            params: list[object] = []
            if text_id is not None:
                sql += " AND text_id = ?"
                params.append(text_id)
            if event_type is not None:
                sql += " AND type = ?"
                params.append(event_type)
            rows = conn.execute(sql + " ORDER BY id", params).fetchall()
        return [dict(row) for row in rows]

    def test_create_list_open_lookup_finish_delete(self) -> None:
        created = self.client.post("/api/texts", json={"title": "Jdeme do školy", "content": SAMPLE_TEXT})
        self.assertEqual(created.status_code, 201)
        data = created.json()
        text_id = data["id"]
        self.assertEqual(data["status"], "new")
        self.assertEqual(data["word_count"], 13)
        self.assertIsNone(data["source"])

        listed = self.client.get("/api/texts").json()
        self.assertIn(text_id, [item["id"] for item in listed])

        opened = self.client.post(f"/api/texts/{text_id}/open").json()
        self.assertEqual(opened["status"], "reading")
        self.assertEqual(len(opened["looked_up"]), 0)
        tokens = opened["analysis"]["paragraphs"][0]
        jdeme = next(token for token in tokens if token["form"] == "jdeme")
        self.assertEqual(jdeme["lemma"], "jít")
        self.assertIn("несовершенный вид", jdeme["labels"])
        self.assertEqual(len(self._events(text_id, "text_opened")), 1)

        lookup = self.client.post(
            "/api/events/word-lookup", json={"text_id": text_id, "lemma": "jít", "form": "jdeme"}
        )
        self.assertEqual(lookup.status_code, 200)
        detail = self.client.get(f"/api/texts/{text_id}").json()
        self.assertEqual(detail["looked_up"], ["jít"])
        events = self._events(text_id, "word_lookup")
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["lemma"], "jít")
        self.assertEqual(events[0]["day"], datetime.now().strftime("%Y-%m-%d"))

        phrase = self.client.post(
            "/api/events/phrase-translate", json={"text_id": text_id, "text": "  Dnes   jdeme do školy. "}
        )
        self.assertEqual(phrase.status_code, 200)
        phrase_events = self._events(text_id, "phrase_translate")
        self.assertEqual(len(phrase_events), 1)
        self.assertIn('"Dnes jdeme do školy."', phrase_events[0]["meta"])

        patched = self.client.patch(f"/api/texts/{text_id}", json={"last_position": 42})
        self.assertEqual(patched.status_code, 200)
        self.assertEqual(patched.json()["last_position"], 42)
        self.assertEqual(self.client.patch(f"/api/texts/{text_id}", json={"last_position": 150}).status_code, 422)

        finished = self.client.post(f"/api/texts/{text_id}/finish")
        self.assertEqual(finished.status_code, 200)
        finished_data = finished.json()
        self.assertEqual(finished_data["status"], "finished")
        self.assertIsNotNone(finished_data["finished_at"])
        self.assertEqual(finished_data["last_position"], 100)
        # Only "jdeme" was looked up and it is not in the pocket -> 1 unfamiliar word out of 13.
        self.assertEqual(finished_data["comprehension"], 0.9231)
        self.assertEqual(finished_data["unknown_count"], 1)
        self.client.post(f"/api/texts/{text_id}/finish")
        self.assertEqual(len(self._events(text_id, "text_finished")), 1)

        deleted = self.client.delete(f"/api/texts/{text_id}")
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(self.client.get(f"/api/texts/{text_id}").status_code, 404)
        # Events survive, but their text_id is cleared by ON DELETE SET NULL.
        self.assertEqual(self._events(text_id), [])
        self.assertTrue(any(event["lemma"] == "jít" for event in self._events(event_type="word_lookup")))

    def test_comprehension_looked_up_words_vs_pocket(self) -> None:
        content = "Dnes jdeme do školy."

        # No lookups and no pocket words: every word is considered familiar automatically.
        automatic = self._create("Автоматически", content)
        finished = self.client.post(f"/api/texts/{automatic}/finish").json()
        self.assertEqual(finished["comprehension"], 1.0)
        self.assertEqual(finished["unknown_count"], 0)
        self.client.delete(f"/api/texts/{automatic}")

        # Without pocket words only words looked up IN THIS TEXT are unfamiliar.
        text_id = self._create("Jdeme", content)
        self.client.post("/api/events/word-lookup", json={"text_id": text_id, "lemma": "jít", "form": "jdeme"})
        # Lookups in another text / without text_id must not affect this text.
        self.client.post("/api/events/word-lookup", json={"lemma": "dnes", "form": "Dnes"})
        finished = self.client.post(f"/api/texts/{text_id}/finish").json()
        self.assertEqual(finished["comprehension"], 0.75)
        self.assertEqual(finished["unknown_count"], 1)
        self.assertEqual(finished["word_count"], 4)

        # A looked-up word that is in the pocket is familiar; a not-looked-up word is familiar too.
        pocketed = self._create("С карманом", content)
        for lemma, form in (("dnes", "Dnes"), ("jít", "jdeme"), ("do", "do")):
            self.assertEqual(
                self.client.post(
                    "/api/events/word-lookup", json={"text_id": pocketed, "lemma": lemma, "form": form}
                ).status_code,
                200,
            )
        with db.get_conn() as conn:
            conn.execute(
                "INSERT INTO pocket_items (kind, text, lemma, translation, status) VALUES ('word', 'jdeme', 'jít', 'идём', 'learning')"
            )
            conn.execute(
                "INSERT INTO pocket_items (kind, text, lemma, translation, status) VALUES ('word', 'školy', 'škola', 'школы', 'known')"
            )
        finished = self.client.post(f"/api/texts/{pocketed}/finish").json()
        # Unknown: dnes, do. Familiar: jít (in pocket), škola (not looked up).
        self.assertEqual(finished["comprehension"], 0.5)
        self.assertEqual(finished["unknown_count"], 2)

        self.client.delete(f"/api/texts/{text_id}")
        self.client.delete(f"/api/texts/{pocketed}")
        with db.get_conn() as conn:
            conn.execute("DELETE FROM pocket_items")

    def test_validation_and_not_found(self) -> None:
        self.assertEqual(self.client.post("/api/texts", json={"title": "Пусто"}).status_code, 422)
        self.assertEqual(self.client.post("/api/texts", json={"content": "   "}).status_code, 422)
        self.assertEqual(self.client.post("/api/texts", json={"content": "Коротко"}).status_code, 422)
        self.assertEqual(self.client.get("/api/texts/99999").status_code, 404)
        self.assertEqual(self.client.post("/api/texts/99999/open").status_code, 404)
        self.assertEqual(self.client.post("/api/texts/99999/finish").status_code, 404)
        self.assertEqual(self.client.delete("/api/texts/99999").status_code, 404)
        self.assertEqual(
            self.client.post("/api/events/word-lookup", json={"text_id": 99999, "lemma": "jít"}).status_code, 404
        )
        self.assertEqual(self.client.post("/api/events/phrase-translate", json={"text": "   "}).status_code, 422)

    def test_title_is_derived_when_missing(self) -> None:
        res = self.client.post("/api/texts", json={"content": SAMPLE_TEXT})
        self.assertEqual(res.status_code, 201)
        data = res.json()
        self.assertEqual(data["title"], SAMPLE_TEXT)
        self.client.delete(f"/api/texts/{data['id']}")

    def test_settings(self) -> None:
        res = self.client.put("/api/settings/tts_voice", json={"value": "Google čeština"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(self.client.get("/api/settings").json()["tts_voice"], "Google čeština")
        self.assertEqual(self.client.put("/api/settings/unknown_key", json={"value": "x"}).status_code, 400)


if __name__ == "__main__":
    unittest.main()
