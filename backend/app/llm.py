"""LLM integration: Google Gemini + OpenAI-compatible providers, prompts, cache and .env keys."""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx

from . import db

PROMPT_VERSION = 1
ENV_FILENAME = ".env"
DEFAULT_PROVIDER = "gemini"

PROVIDERS: dict[str, dict[str, str]] = {
    "gemini": {
        "label": "Google Gemini",
        "env_key": "GEMINI_API_KEY",
        "default_model": "gemini-2.5-flash",
    },
    "openai": {
        "label": "OpenRouter (OpenAI-совместимый)",
        "env_key": "OPENROUTER_API_KEY",
        "default_model": "meta-llama/llama-3.3-70b-instruct:free",
        "base_url": "https://openrouter.ai/api/v1",
        "base_url_env": "OPENAI_BASE_URL",
    },
    "deepseek": {
        "label": "DeepSeek",
        "env_key": "DEEPSEEK_API_KEY",
        "default_model": "deepseek-chat",
        "base_url": "https://api.deepseek.com/v1",
        "base_url_env": "DEEPSEEK_BASE_URL",
    },
}

GEMINI_API_URL = "https://generativelanguage.googleapis.com/v1beta/models"
DEFAULT_OPENAI_BASE_URL = "https://openrouter.ai/api/v1"

TEMPERATURE = 0.2
REQUEST_TIMEOUT = httpx.Timeout(60.0, connect=10.0)

SYSTEM_PROMPT = (
    "Ты — опытный преподаватель чешского языка для русскоязычных учеников. "
    "Отвечай только валидным JSON без Markdown и без пояснений вокруг JSON."
)

# Tests replace this with httpx.MockTransport; production keeps None.
_transport: httpx.BaseTransport | None = None


class LLMError(RuntimeError):
    """A user-facing LLM failure with an HTTP status hint."""

    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.status_code = status_code


class LLMNotConfigured(LLMError):
    """The selected provider has no API key yet."""

    def __init__(self, message: str = "LLM не настроен: укажи API-ключ в разделе «Настройки».") -> None:
        super().__init__(message, 503)


@dataclass
class LLMResult:
    text: str
    tokens_in: int
    tokens_out: int
    provider: str
    model: str


# ---------------------------------------------------------------------------
# Local .env storage and settings
# ---------------------------------------------------------------------------


def env_path() -> Path:
    """Path to the local .env file (KAPSA_ENV_PATH overrides it in tests)."""
    override = os.environ.get("KAPSA_ENV_PATH")
    return Path(override) if override else db.BACKEND_DIR.parent / ENV_FILENAME


def _read_env_file() -> dict[str, str]:
    path = env_path()
    if not path.is_file():
        return {}
    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if key:
            values[key] = value
    return values


def _update_env_file(updates: dict[str, str | None]) -> None:
    """Update or remove keys in .env, preserving comments and unrelated lines."""
    path = env_path()
    lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    handled: set[str] = set()
    output: list[str] = []

    for raw in lines:
        stripped = raw.strip()
        probe = stripped[7:].strip() if stripped.startswith("export ") else stripped
        key = None
        if probe and not probe.startswith("#") and "=" in probe:
            key = probe.split("=", 1)[0].strip()
        if key in updates:
            if key in handled:
                continue
            handled.add(key)
            value = updates[key]
            if value is not None:
                output.append(f"{key}={value}")
            continue
        output.append(raw)

    for key, value in updates.items():
        if key not in handled and value is not None:
            output.append(f"{key}={value}")

    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(output) + ("\n" if output else ""), encoding="utf-8")
    except OSError as exc:
        raise LLMError("Не удалось сохранить API-ключ в локальный файл .env.", 500) from exc


def get_api_key(provider: str) -> str:
    env_name = PROVIDERS[provider]["env_key"]
    value = _read_env_file().get(env_name, "")
    if not value:
        value = os.environ.get(env_name, "")
    return value.strip()


def set_api_key(provider: str, api_key: str) -> None:
    env_name = PROVIDERS[provider]["env_key"]
    value = api_key.strip()
    if not value:
        raise LLMError("Пустой API-ключ.", 422)
    if "\n" in value or "\r" in value:
        raise LLMError("API-ключ должен быть одной строкой.", 422)
    _update_env_file({env_name: value})
    os.environ[env_name] = value


def clear_api_key(provider: str) -> None:
    env_name = PROVIDERS[provider]["env_key"]
    _update_env_file({env_name: None})
    os.environ.pop(env_name, None)


def _saved_settings() -> tuple[str, str]:
    with db.get_conn() as conn:
        rows = {
            row["key"]: row["value"]
            for row in conn.execute(
                "SELECT key, value FROM settings WHERE key IN ('llm_provider', 'llm_model')"
            ).fetchall()
        }
    provider = rows.get("llm_provider", DEFAULT_PROVIDER)
    if provider not in PROVIDERS:
        provider = DEFAULT_PROVIDER
    model = (rows.get("llm_model") or "").strip() or PROVIDERS[provider]["default_model"]
    return provider, model


def _save_provider_settings(provider: str, model: str) -> None:
    if provider not in PROVIDERS:
        raise LLMError("Неизвестный провайдер LLM.", 422)
    clean_model = model.strip() or PROVIDERS[provider]["default_model"]
    with db.get_conn() as conn:
        for key, value in (("llm_provider", provider), ("llm_model", clean_model)):
            conn.execute(
                "INSERT INTO settings (key, value, updated_at) VALUES (?, ?, datetime('now', 'localtime')) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
                (key, value),
            )


def save_settings(provider: str, model: str, api_key: str | None = None) -> None:
    if provider not in PROVIDERS:
        raise LLMError("Неизвестный провайдер LLM.", 422)
    if api_key and api_key.strip():
        set_api_key(provider, api_key)
    _save_provider_settings(provider, model)


def usage_stats() -> dict[str, int]:
    with db.get_conn() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS requests, COALESCE(SUM(tokens_in), 0) AS tokens_in, "
            "COALESCE(SUM(tokens_out), 0) AS tokens_out FROM lookups"
        ).fetchone()
    return {
        "requests": int(row["requests"]),
        "tokens_in": int(row["tokens_in"]),
        "tokens_out": int(row["tokens_out"]),
    }


def settings_view() -> dict[str, Any]:
    provider, model = _saved_settings()
    keys = {provider_id: bool(get_api_key(provider_id)) for provider_id in PROVIDERS}
    return {
        "provider": provider,
        "model": model,
        "default_model": PROVIDERS[provider]["default_model"],
        "has_key": keys.get(provider, False),
        "keys": keys,
        "usage": usage_stats(),
        "providers": [
            {"id": provider_id, "label": meta["label"], "default_model": meta["default_model"]}
            for provider_id, meta in PROVIDERS.items()
        ],
    }


# ---------------------------------------------------------------------------
# Provider adapters
# ---------------------------------------------------------------------------


def _openai_base_url(provider: str = "openai") -> str:
    meta = PROVIDERS[provider]
    env_name = meta.get("base_url_env", "")
    env_file = _read_env_file()
    configured = (
        (os.environ.get(env_name) if env_name else None)
        or (env_file.get(env_name) if env_name else None)
        or meta.get("base_url")
        or DEFAULT_OPENAI_BASE_URL
    )
    return configured.rstrip("/")


def _extract_error(resp: httpx.Response) -> str:
    try:
        data = resp.json()
    except ValueError:
        return (resp.text or "").strip()[:300]
    if isinstance(data, dict):
        error = data.get("error")
        if isinstance(error, dict) and error.get("message"):
            return str(error["message"])[:300]
        if isinstance(error, str):
            return error[:300]
        if data.get("message"):
            return str(data["message"])[:300]
    return (resp.text or "").strip()[:300]


def _raise_for_status(resp: httpx.Response, model: str) -> None:
    if resp.status_code < 400:
        return
    detail = _extract_error(resp)
    lower = detail.lower()
    if resp.status_code in (401, 403) or "api key" in lower or "api_key" in lower or "invalid key" in lower:
        raise LLMError("LLM отклонил API-ключ. Проверь ключ в разделе «Настройки».", 502)
    if resp.status_code == 429:
        raise LLMError("Лимит запросов или квота LLM исчерпаны. Попробуй позже.", 429)
    if resp.status_code == 404:
        raise LLMError(
            f"Модель «{model}» не найдена у провайдера. Проверь название модели в «Настройках».", 502
        )
    if detail:
        if len(detail) > 240:
            detail = detail[:240].rstrip() + "…"
        raise LLMError(f"LLM ответил ошибкой {resp.status_code}: {detail}", 502)
    raise LLMError(f"LLM ответил ошибкой {resp.status_code}. Попробуй ещё раз.", 502)


def _post_json(url: str, headers: dict[str, str], payload: dict[str, Any]) -> httpx.Response:
    try:
        with httpx.Client(timeout=REQUEST_TIMEOUT, transport=_transport) as client:
            return client.post(url, headers=headers, json=payload)
    except httpx.TimeoutException as exc:
        raise LLMError("Сервис LLM не ответил вовремя. Проверь интернет и попробуй ещё раз.", 504) from exc
    except httpx.HTTPError as exc:
        raise LLMError("Не удалось связаться с сервисом LLM. Проверь интернет и попробуй ещё раз.", 502) from exc


def _call_gemini(api_key: str, model: str, system: str, user: str) -> LLMResult:
    url = f"{GEMINI_API_URL}/{quote(model, safe='-._')}:generateContent"
    payload = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": user}]}],
        "generationConfig": {
            "temperature": TEMPERATURE,
            "responseMimeType": "application/json",
            "maxOutputTokens": 1024,
        },
    }
    headers = {"x-goog-api-key": api_key, "Content-Type": "application/json"}
    resp = _post_json(url, headers, payload)
    _raise_for_status(resp, model)
    try:
        data = resp.json()
    except ValueError as exc:
        raise LLMError("LLM вернул неожиданный ответ. Попробуй ещё раз.") from exc

    candidates = data.get("candidates") if isinstance(data, dict) else None
    if not candidates:
        feedback = data.get("promptFeedback") if isinstance(data, dict) else None
        if isinstance(feedback, dict) and feedback.get("blockReason"):
            raise LLMError("LLM заблокировал запрос. Попробуй другой фрагмент текста.", 502)
        raise LLMError("LLM вернул пустой ответ. Попробуй ещё раз.", 502)

    parts = (candidates[0].get("content") or {}).get("parts") or []
    text = "".join(
        str(part.get("text") or "") for part in parts if isinstance(part, dict)
    ).strip()
    if not text:
        finish_reason = candidates[0].get("finishReason")
        extra = f" (причина: {finish_reason})" if finish_reason else ""
        raise LLMError(f"LLM вернул пустой ответ{extra}. Попробуй ещё раз.", 502)

    usage = data.get("usageMetadata") or {}
    return LLMResult(
        text=text,
        tokens_in=int(usage.get("promptTokenCount") or 0),
        tokens_out=int(usage.get("candidatesTokenCount") or 0),
        provider="gemini",
        model=model,
    )


def _call_openai(provider: str, api_key: str, model: str, system: str, user: str) -> LLMResult:
    url = f"{_openai_base_url(provider)}/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "X-Title": "Kapsa",
    }
    payload: dict[str, Any] = {
        "model": model,
        "temperature": TEMPERATURE,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "response_format": {"type": "json_object"},
    }
    resp = _post_json(url, headers, payload)
    # Some OpenAI-compatible models do not support response_format: retry once without it.
    if resp.status_code == 400 and "response_format" in _extract_error(resp).lower():
        payload.pop("response_format", None)
        resp = _post_json(url, headers, payload)
    _raise_for_status(resp, model)
    try:
        data = resp.json()
    except ValueError as exc:
        raise LLMError("LLM вернул неожиданный ответ. Попробуй ещё раз.") from exc

    choices = data.get("choices") if isinstance(data, dict) else None
    if not choices:
        raise LLMError("LLM вернул пустой ответ. Попробуй ещё раз.", 502)
    message = choices[0].get("message") or {}
    content = message.get("content")
    if isinstance(content, list):
        text = "".join(
            str(part.get("text") or "") for part in content if isinstance(part, dict)
        ).strip()
    else:
        text = str(content or "").strip()
    if not text:
        finish_reason = choices[0].get("finish_reason")
        extra = f" (причина: {finish_reason})" if finish_reason else ""
        raise LLMError(f"LLM вернул пустой ответ{extra}. Попробуй ещё раз.", 502)

    usage = data.get("usage") or {}
    return LLMResult(
        text=text,
        tokens_in=int(usage.get("prompt_tokens") or 0),
        tokens_out=int(usage.get("completion_tokens") or 0),
        provider=provider,
        model=model,
    )


def _complete(system: str, user: str) -> LLMResult:
    provider, model = _saved_settings()
    api_key = get_api_key(provider)
    if not api_key:
        raise LLMNotConfigured()
    if provider == "gemini":
        return _call_gemini(api_key, model, system, user)
    # OpenRouter and DeepSeek both speak the OpenAI chat-completions protocol.
    return _call_openai(provider, api_key, model, system, user)


# ---------------------------------------------------------------------------
# Prompts, parsing and cache
# ---------------------------------------------------------------------------


def build_word_prompt(
    *,
    lemma: str,
    form: str = "",
    context: str = "",
    pos_ru: str = "",
    labels: list[str] | tuple[str, ...] = (),
) -> str:
    lines = [
        "Переведи чешское слово в контексте предложения и коротко объясни его употребление по-русски.",
        "",
        f"Слово в тексте: {form or lemma}",
        f"Начальная форма: {lemma}",
    ]
    morph = [part for part in (pos_ru, ", ".join(labels)) if part]
    if morph:
        lines.append("Морфология: " + "; ".join(morph))
    lines.append(f"Предложение: {context or '(предложение не указано)'}")
    lines.extend(
        [
            "",
            "Верни JSON строго такого вида:",
            '{"translation": "перевод слова именно в этом предложении (1–3 слова)", '
            '"other_meanings": ["другие значения слова вне этого контекста"], '
            '"note": "1–2 коротких предложения об употреблении: управление, падеж, вид глагола, сочетаемость или стилистическая тонкость"}',
            "",
            "Правила:",
            "- translation — только перевод слова, не всего предложения;",
            "- other_meanings — до 4 других значений, не подходящих в этом контексте (можно пустой список);",
            "- note — по-русски, коротко и по делу; если пояснять нечего, пустая строка;",
            "- не добавляй поля кроме translation, other_meanings и note.",
        ]
    )
    return "\n".join(lines)


def build_phrase_prompt(text: str) -> str:
    return "\n".join(
        [
            "Переведи чешскую фразу или предложение на естественный русский язык и при необходимости "
            "коротко поясни грамматику или употребление.",
            "",
            f"Фраза: «{text}»",
            "",
            "Верни JSON строго такого вида:",
            '{"translation": "естественный перевод на русский", '
            '"note": "0–2 коротких предложения с пояснением по-русски; пустая строка, если пояснять нечего"}',
            "",
            "Правила:",
            "- translation — полный естественный перевод, без пересказа и лишних комментариев;",
            "- note — по-русски, только если есть что пояснить (грамматика, управление, идиома);",
            "- не добавляй поля кроме translation и note.",
        ]
    )


def parse_json_object(raw: str) -> dict[str, Any]:
    text = (raw or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return data
    except json.JSONDecodeError:
        pass
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        try:
            data = json.loads(text[start : end + 1])
        except json.JSONDecodeError:
            data = None
        if isinstance(data, dict):
            return data
    raise LLMError("LLM вернул ответ не в формате JSON. Попробуй ещё раз.", 502)


def _clean_str(value: Any, max_length: int) -> str:
    if not isinstance(value, str):
        return ""
    return " ".join(value.split())[:max_length].strip()


def normalize_word_result(data: dict[str, Any]) -> dict[str, Any]:
    translation = _clean_str(data.get("translation"), 250)
    if not translation:
        raise LLMError("LLM вернул пустой перевод. Попробуй ещё раз.", 502)
    raw_others = data.get("other_meanings")
    if isinstance(raw_others, str):
        raw_others = [part for part in re.split(r"[;\n]", raw_others)]
    if not isinstance(raw_others, list):
        raw_others = []
    others: list[str] = []
    seen = {translation.casefold()}
    for item in raw_others:
        value = _clean_str(item, 120)
        if not value or value.casefold() in seen:
            continue
        seen.add(value.casefold())
        others.append(value)
        if len(others) >= 5:
            break
    return {
        "translation": translation,
        "other_meanings": others,
        "note": _clean_str(data.get("note"), 600),
    }


def normalize_phrase_result(data: dict[str, Any]) -> dict[str, Any]:
    translation = _clean_str(data.get("translation"), 1000)
    if not translation:
        raise LLMError("LLM вернул пустой перевод. Попробуй ещё раз.", 502)
    return {
        "translation": translation,
        "note": _clean_str(data.get("note"), 600),
    }


def _normalize_space(text: str) -> str:
    return " ".join((text or "").split())


def _cache_key(kind: str, *parts: str) -> str:
    payload = json.dumps([PROMPT_VERSION, kind, *parts], ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _cached(conn: Any, cache_key: str, kind: str) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT kind, response_json, provider, model FROM lookups WHERE cache_key = ?",
        (cache_key,),
    ).fetchone()
    if row is None or row["kind"] != kind:
        return None
    try:
        data = json.loads(row["response_json"])
    except (TypeError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    return {**data, "cached": True, "provider": row["provider"], "model": row["model"]}


def _store_cache(conn: Any, cache_key: str, kind: str, lemma: str | None, data: dict[str, Any], result: LLMResult) -> None:
    conn.execute(
        "INSERT INTO lookups (cache_key, kind, lemma, response_json, provider, model, tokens_in, tokens_out) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
        "ON CONFLICT(cache_key) DO UPDATE SET response_json = excluded.response_json, "
        "provider = excluded.provider, model = excluded.model, "
        "tokens_in = excluded.tokens_in, tokens_out = excluded.tokens_out, "
        "created_at = datetime('now', 'localtime')",
        (
            cache_key,
            kind,
            lemma,
            json.dumps(data, ensure_ascii=False),
            result.provider,
            result.model,
            result.tokens_in,
            result.tokens_out,
        ),
    )


def translate_word(
    *,
    lemma: str,
    form: str = "",
    context: str = "",
    pos_ru: str = "",
    labels: list[str] | tuple[str, ...] = (),
) -> dict[str, Any]:
    lemma = _normalize_space(lemma)
    if not lemma:
        raise LLMError("Пустая лемма.", 422)
    form = _normalize_space(form) or lemma
    context = _normalize_space(context)[:1000]
    labels = [str(label) for label in labels][:20]

    cache_key = _cache_key("word", lemma.casefold(), form.casefold(), context.casefold())
    with db.get_conn() as conn:
        cached = _cached(conn, cache_key, "word")
        if cached is not None:
            return cached

    prompt = build_word_prompt(
        lemma=lemma, form=form, context=context, pos_ru=_normalize_space(pos_ru), labels=labels
    )
    result = _complete(SYSTEM_PROMPT, prompt)
    data = normalize_word_result(parse_json_object(result.text))
    with db.get_conn() as conn:
        _store_cache(conn, cache_key, "word", lemma, data, result)
    return {**data, "cached": False, "provider": result.provider, "model": result.model}


def translate_phrase(text: str) -> dict[str, Any]:
    clean = _normalize_space(text)
    if not clean:
        raise LLMError("Пустая фраза.", 422)
    if len(clean) > 600:
        raise LLMError("Фраза слишком длинная — выдели фрагмент до 600 символов.", 422)

    cache_key = _cache_key("phrase", clean.casefold())
    with db.get_conn() as conn:
        cached = _cached(conn, cache_key, "phrase")
        if cached is not None:
            return cached

    result = _complete(SYSTEM_PROMPT, build_phrase_prompt(clean))
    data = normalize_phrase_result(parse_json_object(result.text))
    with db.get_conn() as conn:
        _store_cache(conn, cache_key, "phrase", None, data, result)
    return {**data, "cached": False, "provider": result.provider, "model": result.model}


def test_connection() -> dict[str, Any]:
    started = time.perf_counter()
    result = _complete(
        SYSTEM_PROMPT,
        'Это проверка связи. Верни JSON строго вида {"ok": true, "message": "связь есть"}.',
    )
    data = parse_json_object(result.text)
    if data.get("ok") is not True:
        raise LLMError("LLM ответил, но не подтвердил проверку связи. Попробуй ещё раз.", 502)
    return {
        "ok": True,
        "provider": result.provider,
        "model": result.model,
        "latency_ms": int((time.perf_counter() - started) * 1000),
        "tokens_in": result.tokens_in,
        "tokens_out": result.tokens_out,
    }
