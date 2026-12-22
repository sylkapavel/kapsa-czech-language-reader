"""Tests for stage 5: pocket items, statuses, edits, search and events."""

from __future__ import annotations

import json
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
os.environ["KAPSA_DB_PATH"] = str(Path(_TMP_DIR.name) / "stage5.db")
os.environ["KAPSA_ENV_PATH"] = str(Path(_TMP_DIR.name) / ".env")

from fastapi.testclient import TestClient  # noqa: E402

from app import db  # noqa: E402
from app.main import app  # noqa: E402

SAMPLE_TEXT = "Dnes jdeme do školy a mluvíme o novém projektu. Zítra pojedeme na výlet."


class PocketApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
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

    def _create_text(self, title: str = "Jdeme do školy", content: str = SAMPLE_TEXT) -> int:
        res = self.client.post("/api/texts", json={"title": title, "content": content})
        self.assertEqual(res.status_code, 201, res.text)
        return res.json()["id"]

    def _add(self, **payload):
        payload.setdefault("kind", "word")
        payload.setdefault("text", "jdeme")
        return self.client.post("/api/pocket", json=payload)

    def _patch(self, item_id: int, payload: dict):
        return self.client.patch(f"/api/pocket/{item_id}", json=payload)

    def _items(self, **params) -> list[dict]:
        res = self.client.get("/api/pocket", params=params)
        self.assertEqual(res.status_code, 200, res.text)
        return res.json()

    def _events(self, event_type: str | None = None) -> list[dict]:
        with db.get_conn() as conn:
            sql = "SELECT * FROM events WHERE 1 = 1"
            params: list[object] = []
            if event_type is not None:
                sql += " AND type = ?"
                params.append(event_type)
            rows = conn.execute(sql + " ORDER BY id", params).fetchall()
        return [dict(row) for row in rows]

    def test_add_word_and_duplicate(self) -> None:
        text_id = self._create_text()
        res = self._add(
            kind="word",
            text="jdeme",
            lemma="jít",
            translation="идём",
            context="Dnes jdeme do školy.",
            note="несовершенный вид",
            source_text_id=text_id,
        )
        self.assertEqual(res.status_code, 200, res.text)
        item = res.json()
        self.assertTrue(item["created"])
        self.assertEqual(item["kind"], "word")
        self.assertEqual(item["text"], "jdeme")
        self.assertEqual(item["lemma"], "jít")
        self.assertEqual(item["translation"], "идём")
        self.assertEqual(item["context"], "Dnes jdeme do školy.")
        self.assertEqual(item["note"], "несовершенный вид")
        self.assertEqual(item["status"], "learning")
        self.assertIsNone(item["known_at"])
        self.assertEqual(item["source_text_id"], text_id)
        self.assertEqual(item["source_title"], "Jdeme do školy")
        self.assertTrue(item["created_at"])

        add_events = self._events("pocket_add")
        self.assertEqual(len(add_events), 1)
        event = add_events[0]
        self.assertEqual(event["lemma"], "jít")
        self.assertEqual(event["text_id"], text_id)
        self.assertEqual(event["day"], datetime.now().strftime("%Y-%m-%d"))
        self.assertEqual(
            json.loads(event["meta"]), {"kind": "word", "text": "jdeme", "item_id": item["id"]}
        )

        # The same lemma in another form is not added twice and keeps its edited/initial data.
        duplicate = self._add(
            kind="word",
            text="jdu",
            lemma="JÍT",
            translation="иду",
            context="Jdu domů.",
        )
        self.assertEqual(duplicate.status_code, 200)
        self.assertFalse(duplicate.json()["created"])
        self.assertEqual(duplicate.json()["id"], item["id"])
        self.assertEqual(duplicate.json()["translation"], "идём")
        self.assertEqual(duplicate.json()["context"], "Dnes jdeme do školy.")
        self.assertEqual(len(self._events("pocket_add")), 1)

        # A word without an explicit lemma uses its text as the lemma.
        no_lemma = self._add(kind="word", text="hrad").json()
        self.assertEqual(no_lemma["lemma"], "hrad")
        self.assertEqual(self._add(kind="word", text="HRAD").json()["id"], no_lemma["id"])
        self.assertEqual(len(self._items()), 2)

        detail = self.client.get(f"/api/texts/{text_id}").json()
        self.assertEqual(detail["content"], SAMPLE_TEXT)
        self.assertEqual(
            [(ref["id"], ref["kind"], ref["text"], ref["lemma"], ref["status"]) for ref in detail["pocket"]],
            [
                (item["id"], "word", "jdeme", "jít", "learning"),
                (no_lemma["id"], "word", "hrad", "hrad", "learning"),
            ],
        )

    def test_add_phrase_and_duplicate(self) -> None:
        text_id = self._create_text()
        res = self._add(
            kind="phrase",
            text="  Dnes   jdeme do školy. ",
            lemma="ignored for phrase",
            translation="Сегодня мы идём в школу.",
            context="Dnes jdeme do školy. Zítra pojedeme na výlet.",
            note="заметка к фразе",
            source_text_id=text_id,
        )
        self.assertEqual(res.status_code, 200, res.text)
        item = res.json()
        self.assertTrue(item["created"])
        self.assertEqual(item["kind"], "phrase")
        self.assertEqual(item["text"], "Dnes jdeme do školy.")
        self.assertIsNone(item["lemma"])
        self.assertEqual(item["translation"], "Сегодня мы идём в школу.")
        self.assertEqual(item["status"], "learning")

        add_events = self._events("pocket_add")
        self.assertEqual(len(add_events), 1)
        self.assertIsNone(add_events[0]["lemma"])
        self.assertEqual(json.loads(add_events[0]["meta"])["kind"], "phrase")

        duplicate = self._add(kind="phrase", text="dnes JDeme do školy.", translation="другой перевод")
        self.assertFalse(duplicate.json()["created"])
        self.assertEqual(duplicate.json()["id"], item["id"])
        self.assertEqual(duplicate.json()["translation"], "Сегодня мы идём в школу.")
        self.assertEqual(len(self._items()), 1)
        self.assertEqual(len(self._events("pocket_add")), 1)

    def test_validation_and_not_found(self) -> None:
        self.assertEqual(self._add(text="   ").status_code, 422)
        self.assertEqual(self._add(text="a" * 501).status_code, 422)
        self.assertEqual(self._add(kind="word", text="slovo", lemma="x" * 121).status_code, 422)
        self.assertEqual(self._add(kind="word", text="slovo", translation="x" * 1001).status_code, 422)
        self.assertEqual(self._add(kind="word", text="slovo", context="x" * 1001).status_code, 422)
        self.assertEqual(self._add(kind="word", text="slovo", note="x" * 1001).status_code, 422)
        self.assertEqual(self._add(kind="other", text="slovo").status_code, 422)
        self.assertEqual(self._add(kind="word", text="slovo", source_text_id=99999).status_code, 404)

        self.assertEqual(self._patch(99999, {"note": "x"}).status_code, 404)
        self.assertEqual(self.client.delete("/api/pocket/99999").status_code, 404)
        item_id = self._add(kind="word", text="slovo").json()["id"]
        self.assertEqual(self._patch(item_id, {"status": "bogus"}).status_code, 422)
        self.assertEqual(self.client.get("/api/pocket", params={"status": "bogus"}).status_code, 422)
        self.assertEqual(self.client.get("/api/pocket", params={"kind": "bogus"}).status_code, 422)
        self.assertEqual(len(self._events("pocket_add")), 1)

    def test_list_filters_and_search(self) -> None:
        text1 = self._create_text("Jdeme do školy")
        text2 = self._create_text("Pražské jaro", "Na hradě se koná festival. Lidé se baví.")
        jdeme = self._add(
            kind="word",
            text="jdeme",
            lemma="jít",
            translation="идём",
            context="Dnes jdeme do školy.",
            note="несовершенный вид",
            source_text_id=text1,
        ).json()
        skola = self._add(
            kind="word",
            text="školy",
            lemma="škola",
            translation="школа",
            context="Dnes jdeme do školy.",
            source_text_id=text1,
        ).json()
        phrase = self._add(
            kind="phrase",
            text="Dnes jdeme do školy.",
            translation="Сегодня мы идём в школу.",
            context="Dnes jdeme do školy.",
            source_text_id=text1,
        ).json()
        hrad = self._add(
            kind="word",
            text="hrady",
            lemma="hrad",
            translation="замок",
            context="Na hradě se koná festival.",
            source_text_id=text2,
        ).json()
        self.assertEqual(self._patch(hrad["id"], {"status": "known"}).status_code, 200)

        all_items = self._items()
        self.assertEqual([item["id"] for item in all_items], [hrad["id"], phrase["id"], skola["id"], jdeme["id"]])

        self.assertEqual([item["id"] for item in self._items(status="learning")], [phrase["id"], skola["id"], jdeme["id"]])
        self.assertEqual([item["id"] for item in self._items(status="known")], [hrad["id"]])
        self.assertEqual([item["id"] for item in self._items(kind="phrase")], [phrase["id"]])
        self.assertEqual([item["id"] for item in self._items(kind="word")], [hrad["id"], skola["id"], jdeme["id"]])
        self.assertEqual(
            [item["id"] for item in self._items(status="known", kind="word")], [hrad["id"]]
        )

        # Case-insensitive Unicode search across text, lemma, translation, note, context and source title.
        self.assertEqual([item["id"] for item in self._items(q="ИДЁМ")], [phrase["id"], jdeme["id"]])
        self.assertEqual([item["id"] for item in self._items(q="замок")], [hrad["id"]])
        self.assertEqual([item["id"] for item in self._items(q="JARO")], [hrad["id"]])
        self.assertEqual([item["id"] for item in self._items(q="несовершенный")], [jdeme["id"]])
        self.assertEqual(
            [item["id"] for item in self._items(q="jdeme školy")], [phrase["id"], skola["id"], jdeme["id"]]
        )
        self.assertEqual(self._items(q="   "), all_items)
        self.assertEqual(self._items(q="нет такого"), [])
        self.assertEqual(self._items(q="замок", status="learning"), [])
        self.assertEqual([item["id"] for item in self._items(q="jdeme", kind="phrase")], [phrase["id"]])

    def test_patch_translation_and_note(self) -> None:
        item = self._add(
            kind="word",
            text="jdeme",
            lemma="jít",
            translation="идём",
            note="старая заметка",
        ).json()

        updated = self._patch(item["id"], {"translation": "  идти пешком  ", "note": "  новая\nзаметка  "})
        self.assertEqual(updated.status_code, 200, updated.text)
        data = updated.json()
        self.assertEqual(data["translation"], "идти пешком")
        self.assertEqual(data["note"], "новая\nзаметка")

        only_translation = self._patch(item["id"], {"translation": "шагаем"}).json()
        self.assertEqual(only_translation["translation"], "шагаем")
        self.assertEqual(only_translation["note"], "новая\nзаметка")
        only_note = self._patch(item["id"], {"note": "только заметка"}).json()
        self.assertEqual(only_note["translation"], "шагаем")
        self.assertEqual(only_note["note"], "только заметка")

        cleared = self._patch(item["id"], {"translation": "   ", "note": ""}).json()
        self.assertIsNone(cleared["translation"])
        self.assertIsNone(cleared["note"])
        self.assertEqual(self._items()[0]["translation"], None)

        # Editing translation/note must not create study events.
        self.assertEqual([event["type"] for event in self._events()], ["pocket_add"])
        too_long = self._patch(item["id"], {"note": "x" * 1001})
        self.assertEqual(too_long.status_code, 422)
        # A no-op PATCH returns the item unchanged.
        self.assertEqual(self._patch(item["id"], {}).status_code, 200)

    def test_status_transitions_and_events(self) -> None:
        text_id = self._create_text()
        word = self._add(kind="word", text="jdeme", lemma="jít", source_text_id=text_id).json()
        phrase = self._add(kind="phrase", text="Dnes jdeme do školy.", source_text_id=text_id).json()

        known = self._patch(word["id"], {"status": "known"})
        self.assertEqual(known.status_code, 200)
        known_item = known.json()
        self.assertEqual(known_item["status"], "known")
        self.assertIsNotNone(known_item["known_at"])
        first_known_at = known_item["known_at"]
        known_events = self._events("pocket_known")
        self.assertEqual(len(known_events), 1)
        self.assertEqual(known_events[0]["lemma"], "jít")
        self.assertEqual(known_events[0]["text_id"], text_id)
        self.assertEqual(known_events[0]["day"], datetime.now().strftime("%Y-%m-%d"))
        self.assertEqual(
            json.loads(known_events[0]["meta"]), {"kind": "word", "text": "jdeme", "item_id": word["id"]}
        )

        # Marking known again does not duplicate the event or reset known_at.
        again = self._patch(word["id"], {"status": "known"}).json()
        self.assertEqual(again["known_at"], first_known_at)
        self.assertEqual(len(self._events("pocket_known")), 1)

        reopened = self._patch(word["id"], {"status": "learning"}).json()
        self.assertEqual(reopened["status"], "learning")
        self.assertIsNone(reopened["known_at"])
        reopen_events = self._events("pocket_reopen")
        self.assertEqual(len(reopen_events), 1)
        self.assertEqual(reopen_events[0]["lemma"], "jít")
        # Reopening again is a no-op.
        self._patch(word["id"], {"status": "learning"})
        self.assertEqual(len(self._events("pocket_reopen")), 1)
        # The word is still in the pocket and can be marked known again.
        self.assertIn(word["id"], [item["id"] for item in self._items()])
        self.assertEqual(self._patch(word["id"], {"status": "known"}).json()["status"], "known")
        self.assertEqual(len(self._events("pocket_known")), 2)

        # Editing fields together with a status change updates everything at once.
        combined = self._patch(phrase["id"], {"status": "known", "note": "фраза выучена"}).json()
        self.assertEqual(combined["status"], "known")
        self.assertEqual(combined["note"], "фраза выучена")
        self.assertIsNotNone(combined["known_at"])
        phrase_events = [event for event in self._events("pocket_known") if event["lemma"] is None]
        self.assertEqual(len(phrase_events), 1)
        self.assertEqual(json.loads(phrase_events[0]["meta"])["kind"], "phrase")
        self.assertIsNone(phrase_events[0]["lemma"])

    def test_delete_and_source_text_deletion(self) -> None:
        text_id = self._create_text()
        word = self._add(kind="word", text="jdeme", lemma="jít", source_text_id=text_id).json()
        phrase = self._add(kind="phrase", text="Dnes jdeme do školy.", source_text_id=text_id).json()

        deleted = self.client.delete(f"/api/pocket/{word['id']}")
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(deleted.json(), {"ok": True, "id": word["id"]})
        self.assertEqual([item["id"] for item in self._items()], [phrase["id"]])
        self.assertEqual(self.client.delete(f"/api/pocket/{word['id']}").status_code, 404)
        # History survives deletion.
        self.assertTrue(any(event["lemma"] == "jít" for event in self._events("pocket_add")))

        self.assertEqual(self.client.delete(f"/api/texts/{text_id}").status_code, 200)
        remaining = self._items()
        self.assertEqual(len(remaining), 1)
        self.assertEqual(remaining[0]["id"], phrase["id"])
        self.assertIsNone(remaining[0]["source_text_id"])
        self.assertIsNone(remaining[0]["source_title"])
        self.assertEqual(self._patch(phrase["id"], {"note": "после удаления текста"}).status_code, 200)
        detail = self.client.get("/api/texts/99999")
        self.assertEqual(detail.status_code, 404)

    def test_finish_counts_looked_up_words_not_in_pocket_as_unknown(self) -> None:
        text_id = self._create_text(content="Dnes jdeme do školy.")
        self._add(kind="word", text="jdeme", lemma="jít", source_text_id=text_id)
        self._add(kind="word", text="školy", lemma="škola", source_text_id=text_id)
        other = self._add(kind="word", text="hrad", lemma="hrad").json()
        self._patch(other["id"], {"status": "known"})
        # Looked up in this text: jít (in pocket -> familiar), dnes and do (not in pocket -> unfamiliar).
        # škola was not looked up -> familiar automatically.
        for lemma, form in (("dnes", "Dnes"), ("jít", "jdeme"), ("do", "do")):
            self.assertEqual(
                self.client.post(
                    "/api/events/word-lookup", json={"text_id": text_id, "lemma": lemma, "form": form}
                ).status_code,
                200,
            )

        finished = self.client.post(f"/api/texts/{text_id}/finish")
        self.assertEqual(finished.status_code, 200)
        data = finished.json()
        self.assertEqual(data["status"], "finished")
        self.assertEqual(data["comprehension"], 0.5)
        self.assertEqual(data["unknown_count"], 2)
        self.assertEqual(data["word_count"], 4)


if __name__ == "__main__":
    unittest.main()
