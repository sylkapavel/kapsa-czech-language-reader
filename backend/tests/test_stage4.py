"""Tests for stage 4: LLM providers, settings, prompts, cache and usage."""

from __future__ import annotations

import json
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
os.environ["KAPSA_DB_PATH"] = str(Path(_TMP_DIR.name) / "stage4.db")
os.environ["KAPSA_ENV_PATH"] = str(Path(_TMP_DIR.name) / ".env")
os.environ.pop("OPENAI_BASE_URL", None)
os.environ.pop("DEEPSEEK_BASE_URL", None)

import httpx  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import db, llm  # noqa: E402
from app.main import app  # noqa: E402

WORD_JSON = {
    "translation": "идём",
    "other_meanings": ["идти", "ходить", "идти"],
    "note": "jít — несовершенный вид; jdeme = «мы идём».",
}
PHRASE_JSON = {
    "translation": "Сегодня мы идём в школу.",
    "note": "jít se používá s předložkou do + 2. pád.",
}


def openai_response(content: str, tokens_in: int = 100, tokens_out: int = 20) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "choices": [{"message": {"content": content}}],
            "usage": {"prompt_tokens": tokens_in, "completion_tokens": tokens_out},
        },
    )


def gemini_response(content: str, tokens_in: int = 90, tokens_out: int = 15) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "candidates": [{"content": {"parts": [{"text": content}]}}],
            "usageMetadata": {"promptTokenCount": tokens_in, "candidatesTokenCount": tokens_out},
        },
    )


def request_json(request: httpx.Request) -> dict:
    return json.loads(request.content.decode("utf-8"))


class LlmUnitTest(unittest.TestCase):
    def test_word_prompt_contains_context_and_schema(self) -> None:
        prompt = llm.build_word_prompt(
            lemma="jít",
            form="jdeme",
            context="Dnes jdeme do školy.",
            pos_ru="глагол",
            labels=["множественное число", "1-е лицо"],
        )
        self.assertIn("jdeme", prompt)
        self.assertIn("jít", prompt)
        self.assertIn("Dnes jdeme do školy.", prompt)
        self.assertIn("глагол", prompt)
        self.assertIn("множественное число", prompt)
        self.assertIn('"translation"', prompt)
        self.assertIn('"other_meanings"', prompt)
        self.assertIn('"note"', prompt)
        self.assertIn("(предложение не указано)", llm.build_word_prompt(lemma="jít"))

    def test_phrase_prompt_contains_phrase_and_schema(self) -> None:
        prompt = llm.build_phrase_prompt("Dnes jdeme do školy.")
        self.assertIn("«Dnes jdeme do školy.»", prompt)
        self.assertIn('"translation"', prompt)
        self.assertIn('"note"', prompt)

    def test_parse_json_object(self) -> None:
        self.assertEqual(llm.parse_json_object('{"translation": "идём"}'), {"translation": "идём"})
        self.assertEqual(
            llm.parse_json_object('```json\n{"translation": "идём"}\n```'), {"translation": "идём"}
        )
        self.assertEqual(
            llm.parse_json_object('Вот ответ: {"translation": "идём"} — готово'), {"translation": "идём"}
        )
        for broken in ("", "не json", "[1, 2]", '{"translation": '):
            with self.assertRaises(llm.LLMError):
                llm.parse_json_object(broken)

    def test_normalize_word_result(self) -> None:
        result = llm.normalize_word_result(
            {
                "translation": "  идём ",
                "other_meanings": ["Идём", "идти", "ходить", "", 42, "идти"],
                "note": "  строка\n с   переносом ",
            }
        )
        self.assertEqual(result["translation"], "идём")
        self.assertEqual(result["other_meanings"], ["идти", "ходить"])
        self.assertEqual(result["note"], "строка с переносом")

        as_string = llm.normalize_word_result(
            {"translation": "идём", "other_meanings": "идти; ходить\nехать", "note": None}
        )
        self.assertEqual(as_string["other_meanings"], ["идти", "ходить", "ехать"])
        self.assertEqual(as_string["note"], "")
        self.assertEqual(
            llm.normalize_word_result(
                {"translation": "a", "other_meanings": [f"m{i}" for i in range(10)]}
            )["other_meanings"],
            ["m0", "m1", "m2", "m3", "m4"],
        )
        with self.assertRaises(llm.LLMError):
            llm.normalize_word_result({"translation": "   ", "other_meanings": [], "note": ""})

    def test_normalize_phrase_result(self) -> None:
        result = llm.normalize_phrase_result({"translation": " Мы   идём. ", "note": "заметка"})
        self.assertEqual(result, {"translation": "Мы идём.", "note": "заметка"})
        with self.assertRaises(llm.LLMError):
            llm.normalize_phrase_result({"translation": "", "note": "x"})

    def test_cache_key_depends_on_kind_and_context(self) -> None:
        a = llm._cache_key("word", "jít", "jdeme", "dnes jdeme do školy.")
        b = llm._cache_key("word", "jít", "jdeme", "dnes jdeme do školy.")
        c = llm._cache_key("word", "jít", "jdeme", "zítra jdeme domů.")
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)
        self.assertNotEqual(a, llm._cache_key("phrase", "jít", "jdeme", "dnes jdeme do školy."))

    def test_openai_base_url_override(self) -> None:
        previous = os.environ.pop("OPENAI_BASE_URL", None)
        previous_deepseek = os.environ.pop("DEEPSEEK_BASE_URL", None)
        try:
            self.assertEqual(llm._openai_base_url(), llm.DEFAULT_OPENAI_BASE_URL)
            self.assertEqual(llm._openai_base_url("deepseek"), "https://api.deepseek.com/v1")
            self.assertEqual(llm.PROVIDERS["deepseek"]["env_key"], "DEEPSEEK_API_KEY")
            self.assertEqual(llm.PROVIDERS["deepseek"]["default_model"], "deepseek-chat")
            os.environ["OPENAI_BASE_URL"] = "http://127.0.0.1:9999/v1/"
            os.environ["DEEPSEEK_BASE_URL"] = "http://127.0.0.1:9998/v1/"
            self.assertEqual(llm._openai_base_url(), "http://127.0.0.1:9999/v1")
            self.assertEqual(llm._openai_base_url("deepseek"), "http://127.0.0.1:9998/v1")
        finally:
            if previous is None:
                os.environ.pop("OPENAI_BASE_URL", None)
            else:
                os.environ["OPENAI_BASE_URL"] = previous
            if previous_deepseek is None:
                os.environ.pop("DEEPSEEK_BASE_URL", None)
            else:
                os.environ["DEEPSEEK_BASE_URL"] = previous_deepseek


class LlmApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._client_cm = TestClient(app)
        cls.client = cls._client_cm.__enter__()

    @classmethod
    def tearDownClass(cls) -> None:
        cls._client_cm.__exit__(None, None, None)
        _TMP_DIR.cleanup()

    def setUp(self) -> None:
        llm._transport = None
        path = llm.env_path()
        if path.exists():
            path.unlink()
        for provider, meta in llm.PROVIDERS.items():
            os.environ.pop(meta["env_key"], None)
            env_name = meta.get("base_url_env")
            if env_name:
                os.environ.pop(env_name, None)
        with db.get_conn() as conn:
            conn.execute("DELETE FROM lookups")
            conn.execute("DELETE FROM settings WHERE key LIKE 'llm_%'")

    def tearDown(self) -> None:
        llm._transport = None

    def _save(self, provider: str = "openai", model: str = "mock-model", api_key: str | None = "test-key"):
        payload: dict[str, object] = {"provider": provider, "model": model}
        if api_key is not None:
            payload["api_key"] = api_key
        res = self.client.put("/api/llm/settings", json=payload)
        self.assertEqual(res.status_code, 200, res.text)
        return res.json()

    def _word(self, **overrides):
        payload = {
            "lemma": "jít",
            "form": "jdeme",
            "context": "Dnes jdeme do školy.",
            "pos_ru": "глагол",
            "labels": ["множественное число", "1-е лицо"],
        }
        payload.update(overrides)
        return self.client.post("/api/llm/translate-word", json=payload)

    def _phrase(self, text: str = "Dnes jdeme do školy."):
        return self.client.post("/api/llm/translate-phrase", json={"text": text})

    def _lookup_rows(self) -> list[dict]:
        with db.get_conn() as conn:
            return [dict(row) for row in conn.execute("SELECT * FROM lookups ORDER BY id").fetchall()]

    def test_settings_keys_and_env_file(self) -> None:
        path = llm.env_path()
        path.write_text("# комментарий пользователя\nOTHER_SETTING=keep\n", encoding="utf-8")

        initial = self.client.get("/api/llm/settings")
        self.assertEqual(initial.status_code, 200)
        data = initial.json()
        self.assertEqual(data["provider"], "gemini")
        self.assertEqual(data["model"], data["default_model"])
        self.assertFalse(data["has_key"])
        self.assertEqual(data["keys"], {"gemini": False, "openai": False, "deepseek": False})
        self.assertEqual(data["usage"], {"requests": 0, "tokens_in": 0, "tokens_out": 0})
        self.assertEqual([item["id"] for item in data["providers"]], ["gemini", "openai", "deepseek"])

        res = self.client.put(
            "/api/llm/settings",
            json={"provider": "gemini", "model": "gemini-test", "api_key": "secret-gemini-key"},
        )
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.json()["has_key"])
        self.assertEqual(res.json()["keys"], {"gemini": True, "openai": False, "deepseek": False})
        self.assertNotIn("secret-gemini-key", res.text)
        env_text = path.read_text(encoding="utf-8")
        self.assertIn("GEMINI_API_KEY=secret-gemini-key", env_text)
        self.assertIn("OTHER_SETTING=keep", env_text)
        self.assertIn("# комментарий пользователя", env_text)

        # Saving another provider keeps both keys; an empty api_key does not erase the stored one.
        self._save("openai", "openai-test", "secret-openai-key")
        self._save("openai", "openai-test-2", "")
        env_text = path.read_text(encoding="utf-8")
        self.assertIn("GEMINI_API_KEY=secret-gemini-key", env_text)
        self.assertIn("OPENROUTER_API_KEY=secret-openai-key", env_text)
        self.assertEqual(llm.get_api_key("openai"), "secret-openai-key")
        current = self.client.get("/api/llm/settings").json()
        self.assertEqual(current["provider"], "openai")
        self.assertEqual(current["model"], "openai-test-2")
        self.assertTrue(current["has_key"])
        self.assertEqual(current["keys"], {"gemini": True, "openai": True, "deepseek": False})
        self.assertNotIn("secret-", json.dumps(current))

        cleared = self.client.delete("/api/llm/key", params={"provider": "openai"})
        self.assertEqual(cleared.status_code, 200)
        self.assertFalse(cleared.json()["has_key"])
        env_text = path.read_text(encoding="utf-8")
        self.assertNotIn("OPENROUTER_API_KEY", env_text)
        self.assertIn("GEMINI_API_KEY=secret-gemini-key", env_text)
        self.assertEqual(llm.get_api_key("openai"), "")

        self.client.delete("/api/llm/key", params={"provider": "gemini"})
        env_text = path.read_text(encoding="utf-8")
        self.assertNotIn("GEMINI_API_KEY", env_text)
        self.assertIn("OTHER_SETTING=keep", env_text)

        # Empty model falls back to the provider default.
        self.assertEqual(self._save("gemini", "   ", None)["model"], llm.PROVIDERS["gemini"]["default_model"])
        self.assertEqual(
            self.client.put("/api/llm/settings", json={"provider": "unknown", "model": "x"}).status_code, 422
        )
        self.assertEqual(self.client.delete("/api/llm/key", params={"provider": "unknown"}).status_code, 422)
        self.assertEqual(
            self.client.put(
                "/api/llm/settings", json={"provider": "gemini", "model": "x", "api_key": "bad\nkey"}
            ).status_code,
            422,
        )

    def test_test_connection(self) -> None:
        self._save("openai", "mock-model", "test-key")
        calls: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            calls.append(request)
            assert str(request.url) == "https://openrouter.ai/api/v1/chat/completions"
            assert request.headers["authorization"] == "Bearer test-key"
            body = request_json(request)
            assert body["model"] == "mock-model"
            assert body["temperature"] == llm.TEMPERATURE
            assert body["messages"][0]["role"] == "system"
            assert "проверка связи" in body["messages"][1]["content"]
            return openai_response('{"ok": true, "message": "связь есть"}', 12, 5)

        llm._transport = httpx.MockTransport(handler)
        res = self.client.post("/api/llm/test")
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()
        self.assertTrue(data["ok"])
        self.assertEqual(data["provider"], "openai")
        self.assertEqual(data["model"], "mock-model")
        self.assertIsInstance(data["latency_ms"], int)
        self.assertEqual(len(calls), 1)
        # Test requests are not translations and do not fill the translation cache/usage.
        self.assertEqual(self._lookup_rows(), [])
        self.assertEqual(self.client.get("/api/llm/settings").json()["usage"]["requests"], 0)

        llm._transport = httpx.MockTransport(
            lambda request: httpx.Response(401, json={"error": {"message": "User not found."}})
        )
        failed = self.client.post("/api/llm/test")
        self.assertEqual(failed.status_code, 502)
        self.assertIn("ключ", failed.json()["detail"].lower())

        llm._transport = httpx.MockTransport(lambda request: openai_response('{"ok": false}'))
        unconfirmed = self.client.post("/api/llm/test")
        self.assertEqual(unconfirmed.status_code, 502)
        self.assertIn("не подтвердил", unconfirmed.json()["detail"])

    def test_translate_word_cached_and_usage(self) -> None:
        self._save("openai", "mock-model", "test-key")
        calls: list[dict] = []
        responses = [
            "```json\n" + json.dumps(WORD_JSON, ensure_ascii=False) + "\n```",
            json.dumps({"translation": "ходить", "other_meanings": [], "note": ""}, ensure_ascii=False),
        ]

        def handler(request: httpx.Request) -> httpx.Response:
            calls.append(request_json(request))
            return openai_response(responses[len(calls) - 1], 120, 30)

        llm._transport = httpx.MockTransport(handler)

        first = self._word()
        self.assertEqual(first.status_code, 200, first.text)
        data = first.json()
        self.assertEqual(data["translation"], "идём")
        self.assertEqual(data["other_meanings"], ["идти", "ходить"])
        self.assertEqual(data["note"], WORD_JSON["note"])
        self.assertFalse(data["cached"])
        self.assertEqual(data["provider"], "openai")
        self.assertEqual(data["model"], "mock-model")
        self.assertEqual(len(calls), 1)
        user_prompt = calls[0]["messages"][1]["content"]
        for fragment in ("jdeme", "jít", "Dnes jdeme do školy.", "глагол", "множественное число", "1-е лицо"):
            self.assertIn(fragment, user_prompt)

        second = self._word()
        self.assertEqual(second.status_code, 200)
        self.assertTrue(second.json()["cached"])
        self.assertEqual(second.json()["translation"], "идём")
        self.assertEqual(len(calls), 1)

        rows = self._lookup_rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["kind"], "word")
        self.assertEqual(rows[0]["lemma"], "jít")
        self.assertEqual(rows[0]["provider"], "openai")
        self.assertEqual(rows[0]["model"], "mock-model")
        self.assertEqual((rows[0]["tokens_in"], rows[0]["tokens_out"]), (120, 30))
        self.assertEqual(json.loads(rows[0]["response_json"])["translation"], "идём")

        # Same word in another sentence is a separate cache entry and a new LLM request.
        other = self._word(context="Zítra jdeme domů.")
        self.assertEqual(other.status_code, 200)
        self.assertFalse(other.json()["cached"])
        self.assertEqual(other.json()["translation"], "ходить")
        self.assertEqual(len(calls), 2)

        usage = self.client.get("/api/llm/settings").json()["usage"]
        self.assertEqual(usage, {"requests": 2, "tokens_in": 240, "tokens_out": 60})

    def test_translate_phrase_cached(self) -> None:
        self._save("openai", "mock-model", "test-key")
        calls: list[dict] = []

        def handler(request: httpx.Request) -> httpx.Response:
            calls.append(request_json(request))
            return openai_response(json.dumps(PHRASE_JSON, ensure_ascii=False), 80, 25)

        llm._transport = httpx.MockTransport(handler)

        first = self._phrase("  Dnes   jdeme do školy. ")
        self.assertEqual(first.status_code, 200, first.text)
        data = first.json()
        self.assertEqual(data["translation"], PHRASE_JSON["translation"])
        self.assertEqual(data["note"], PHRASE_JSON["note"])
        self.assertFalse(data["cached"])
        self.assertIn("«Dnes jdeme do školy.»", calls[0]["messages"][1]["content"])

        second = self._phrase("Dnes jdeme do školy.")
        self.assertEqual(second.status_code, 200)
        self.assertTrue(second.json()["cached"])
        self.assertEqual(len(calls), 1)

        rows = self._lookup_rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["kind"], "phrase")
        self.assertIsNone(rows[0]["lemma"])
        self.assertEqual((rows[0]["tokens_in"], rows[0]["tokens_out"]), (80, 25))

        usage = self.client.get("/api/llm/settings").json()["usage"]
        self.assertEqual(usage, {"requests": 1, "tokens_in": 80, "tokens_out": 25})

        self.assertEqual(self._phrase("   ").status_code, 422)
        self.assertEqual(self._phrase("a" * 601).status_code, 422)

    def test_translate_without_key_and_validation(self) -> None:
        missing_word = self._word()
        self.assertEqual(missing_word.status_code, 503)
        self.assertIn("Настройки", missing_word.json()["detail"])
        missing_phrase = self._phrase()
        self.assertEqual(missing_phrase.status_code, 503)
        self.assertIn("Настройки", missing_phrase.json()["detail"])
        self.assertEqual(self._word(lemma="   ").status_code, 422)
        self.assertEqual(self._lookup_rows(), [])

    def test_translate_errors_are_friendly_and_not_cached(self) -> None:
        self._save("openai", "mock-model", "test-key")

        llm._transport = httpx.MockTransport(
            lambda request: openai_response("это совсем не JSON", 10, 3)
        )
        bad_json = self._word()
        self.assertEqual(bad_json.status_code, 502)
        self.assertIn("JSON", bad_json.json()["detail"])

        def timeout_handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("too slow", request=request)

        llm._transport = httpx.MockTransport(timeout_handler)
        timeout = self._word()
        self.assertEqual(timeout.status_code, 504)
        self.assertIn("вовремя", timeout.json()["detail"])

        llm._transport = httpx.MockTransport(
            lambda request: httpx.Response(429, json={"error": {"message": "rate limit"}})
        )
        limited = self._word()
        self.assertEqual(limited.status_code, 429)
        self.assertIn("Лимит", limited.json()["detail"])

        llm._transport = httpx.MockTransport(
            lambda request: httpx.Response(404, json={"error": {"message": "model not found"}})
        )
        no_model = self._word()
        self.assertEqual(no_model.status_code, 502)
        self.assertIn("не найдена", no_model.json()["detail"])

        llm._transport = httpx.MockTransport(
            lambda request: openai_response('{"translation": "", "other_meanings": [], "note": ""}')
        )
        empty = self._word()
        self.assertEqual(empty.status_code, 502)
        self.assertIn("пустой перевод", empty.json()["detail"])

        self.assertEqual(self._lookup_rows(), [])

    def test_gemini_provider(self) -> None:
        self._save("gemini", "gemini-test", "gemini-secret")
        calls: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            calls.append(request)
            assert (
                str(request.url)
                == "https://generativelanguage.googleapis.com/v1beta/models/gemini-test:generateContent"
            )
            assert request.headers["x-goog-api-key"] == "gemini-secret"
            assert "authorization" not in request.headers
            body = request_json(request)
            assert body["systemInstruction"]["parts"][0]["text"] == llm.SYSTEM_PROMPT
            assert "jdeme" in body["contents"][0]["parts"][0]["text"]
            config = body["generationConfig"]
            assert config["temperature"] == llm.TEMPERATURE
            assert config["responseMimeType"] == "application/json"
            return gemini_response(json.dumps(WORD_JSON, ensure_ascii=False), 90, 15)

        llm._transport = httpx.MockTransport(handler)
        res = self._word()
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()
        self.assertEqual(data["translation"], "идём")
        self.assertEqual(data["provider"], "gemini")
        self.assertEqual(data["model"], "gemini-test")
        self.assertEqual(len(calls), 1)

        rows = self._lookup_rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["provider"], "gemini")
        self.assertEqual((rows[0]["tokens_in"], rows[0]["tokens_out"]), (90, 15))

    def test_deepseek_provider(self) -> None:
        # DeepSeek reuses the OpenAI-compatible adapter with its own URL and key.
        self.assertEqual(self._save("deepseek", "   ", "deepseek-secret")["model"], "deepseek-chat")
        env_text = llm.env_path().read_text(encoding="utf-8")
        self.assertIn("DEEPSEEK_API_KEY=deepseek-secret", env_text)
        saved = self._save("deepseek", "deepseek-4.1-flash", None)
        self.assertEqual(saved["provider"], "deepseek")
        self.assertEqual(saved["model"], "deepseek-4.1-flash")
        self.assertTrue(saved["has_key"])
        self.assertNotIn("deepseek-secret", json.dumps(saved))

        calls: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            calls.append(request)
            assert str(request.url) == "https://api.deepseek.com/v1/chat/completions"
            assert request.headers["authorization"] == "Bearer deepseek-secret"
            body = request_json(request)
            assert body["model"] == "deepseek-4.1-flash"
            assert body["temperature"] == llm.TEMPERATURE
            assert body["messages"][0]["role"] == "system"
            assert "jdeme" in body["messages"][1]["content"]
            assert body["response_format"] == {"type": "json_object"}
            return openai_response(json.dumps(WORD_JSON, ensure_ascii=False), 110, 35)

        llm._transport = httpx.MockTransport(handler)
        res = self._word()
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()
        self.assertEqual(data["translation"], "идём")
        self.assertEqual(data["provider"], "deepseek")
        self.assertEqual(data["model"], "deepseek-4.1-flash")
        self.assertFalse(data["cached"])
        self.assertEqual(len(calls), 1)

        rows = self._lookup_rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["provider"], "deepseek")
        self.assertEqual(rows[0]["model"], "deepseek-4.1-flash")
        self.assertEqual((rows[0]["tokens_in"], rows[0]["tokens_out"]), (110, 35))

        # The second call is served from the cache.
        cached = self._word()
        self.assertTrue(cached.json()["cached"])
        self.assertEqual(len(calls), 1)

        cleared = self.client.delete("/api/llm/key", params={"provider": "deepseek"})
        self.assertEqual(cleared.status_code, 200)
        self.assertFalse(cleared.json()["keys"]["deepseek"])
        self.assertNotIn("DEEPSEEK_API_KEY", llm.env_path().read_text(encoding="utf-8"))

    def test_test_connection_deepseek(self) -> None:
        self._save("deepseek", "deepseek-chat", "deepseek-secret")
        seen: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(str(request.url))
            return openai_response('{"ok": true}', 10, 4)

        llm._transport = httpx.MockTransport(handler)
        res = self.client.post("/api/llm/test")
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(res.json()["provider"], "deepseek")
        self.assertEqual(seen, ["https://api.deepseek.com/v1/chat/completions"])

    def test_openai_retries_without_response_format(self) -> None:
        self._save("openai", "mock-model", "test-key")
        calls: list[dict] = []

        def handler(request: httpx.Request) -> httpx.Response:
            body = request_json(request)
            calls.append(body)
            if "response_format" in body:
                return httpx.Response(
                    400, json={"error": {"message": "response_format is not supported by this model"}}
                )
            return openai_response(json.dumps(WORD_JSON, ensure_ascii=False), 50, 10)

        llm._transport = httpx.MockTransport(handler)
        res = self._word()
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(len(calls), 2)
        self.assertIn("response_format", calls[0])
        self.assertNotIn("response_format", calls[1])
        self.assertEqual(res.json()["translation"], "идём")


if __name__ == "__main__":
    unittest.main()
