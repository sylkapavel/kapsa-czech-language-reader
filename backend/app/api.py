"""JSON API for texts, reader events, pocket, LLM and settings."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from . import db, dictionary, discover, extract, llm, morph, progress

router = APIRouter(prefix="/api")

ALLOWED_SETTINGS = {"tts_voice"}
MIN_TEXT_LENGTH = 10
POCKET_SELECT = (
    "SELECT p.*, t.title AS source_title FROM pocket_items p "
    "LEFT JOIN texts t ON t.id = p.source_text_id"
)


def _now_local() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


class TextCreate(BaseModel):
    title: str | None = None
    content: str | None = None
    url: str | None = None


class TextUpdate(BaseModel):
    last_position: int | None = Field(default=None, ge=0, le=100)


class WordLookupIn(BaseModel):
    text_id: int | None = None
    lemma: str
    form: str | None = None


class PhraseTranslateIn(BaseModel):
    text_id: int | None = None
    text: str


class SettingIn(BaseModel):
    value: str


class LlmSettingsIn(BaseModel):
    provider: str
    model: str = ""
    api_key: str | None = None


class WordTranslationIn(BaseModel):
    lemma: str
    form: str | None = None
    context: str | None = None
    pos_ru: str | None = None
    labels: list[str] = Field(default_factory=list)


class PhraseTranslationIn(BaseModel):
    text: str


class DiscoverOpenIn(BaseModel):
    url: str
    topic: str


class PocketCreate(BaseModel):
    kind: Literal["word", "phrase"]
    text: str
    lemma: str | None = None
    translation: str | None = None
    context: str | None = None
    source_text_id: int | None = None
    note: str | None = None


class PocketUpdate(BaseModel):
    translation: str | None = None
    note: str | None = None
    status: Literal["learning", "known"] | None = None


def _get_text(conn: Any, text_id: int) -> Any:
    return conn.execute("SELECT * FROM texts WHERE id = ?", (text_id,)).fetchone()


def _require_text(conn: Any, text_id: int) -> Any:
    row = _get_text(conn, text_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Текст не найден.")
    return row


def _summary(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "title": row["title"],
        "source": row["source"],
        "url": row["url"],
        "published_at": row["published_at"],
        "added_at": row["added_at"],
        "status": row["status"],
        "finished_at": row["finished_at"],
        "last_position": row["last_position"],
        "comprehension": row["comprehension"],
        "word_count": row["word_count"],
        "unknown_count": row["unknown_count"],
    }


def _looked_up(conn: Any, text_id: int) -> list[str]:
    rows = conn.execute(
        "SELECT DISTINCT lemma FROM events "
        "WHERE text_id = ? AND type = 'word_lookup' AND lemma IS NOT NULL ORDER BY lemma",
        (text_id,),
    ).fetchall()
    return [row["lemma"] for row in rows]


def _pocket_refs(conn: Any) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT id, kind, text, lemma, status FROM pocket_items ORDER BY id").fetchall()
    return [dict(row) for row in rows]


def _pocket_dict(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "kind": row["kind"],
        "text": row["text"],
        "lemma": row["lemma"],
        "translation": row["translation"],
        "context": row["context"],
        "source_text_id": row["source_text_id"],
        "source_title": row["source_title"],
        "status": row["status"],
        "created_at": row["created_at"],
        "known_at": row["known_at"],
        "note": row["note"],
    }


def _require_pocket(conn: Any, item_id: int) -> Any:
    row = conn.execute(POCKET_SELECT + " WHERE p.id = ?", (item_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Запись в кармане не найдена.")
    return row


def _clean_pocket_field(value: str | None, *, max_length: int, label: str) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if len(cleaned) > max_length:
        raise HTTPException(
            status_code=422,
            detail=f"Поле «{label}» слишком длинное (до {max_length} символов).",
        )
    return cleaned or None


def _detail(conn: Any, row: Any) -> dict[str, Any]:
    analysis = json.loads(row["analysis_json"] or "{}")
    return {
        **_summary(row),
        "content": row["content"],
        "analysis": analysis,
        "looked_up": _looked_up(conn, row["id"]),
        "pocket": _pocket_refs(conn),
    }


def _derive_title(content: str) -> str:
    lines = [line.strip() for line in content.splitlines() if line.strip()]
    first = (lines[0] if lines else "").lstrip("#").strip()
    if len(first) > 80:
        cut = first[:80]
        if " " in cut:
            cut = cut.rsplit(" ", 1)[0]
        first = cut.rstrip(" ,.;:—-") + "…"
    return first or "Без названия"


def _log_event(conn: Any, event_type: str, *, lemma: str | None = None, text_id: int | None = None, meta: dict[str, Any] | None = None) -> None:
    conn.execute(
        "INSERT INTO events (ts, day, type, lemma, text_id, meta) VALUES (?, ?, ?, ?, ?, ?)",
        (
            _now_local(),
            _today(),
            event_type,
            lemma,
            text_id,
            json.dumps(meta, ensure_ascii=False) if meta is not None else None,
        ),
    )


@router.post("/texts", status_code=201)
def create_text(payload: TextCreate) -> dict[str, Any]:
    title = (payload.title or "").strip()
    content = (payload.content or "").strip()
    url = (payload.url or "").strip() or None
    source: str | None = None
    published_at: str | None = None

    if not content:
        if not url:
            raise HTTPException(status_code=422, detail="Вставь текст или ссылку на статью.")
        try:
            article = extract.fetch_article(url)
        except extract.ExtractError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        content = (article["content"] or "").strip()
        url = article["url"]
        source = article["source"]
        published_at = article["published_at"]
        if not title:
            title = (article["title"] or "").strip()

    if len(content) < MIN_TEXT_LENGTH:
        raise HTTPException(status_code=422, detail="Текст слишком короткий — нужно хотя бы несколько предложений.")
    if not title:
        title = _derive_title(content)

    try:
        analysis = morph.analyze_text(content)
    except morph.MorphError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if analysis["word_count"] == 0:
        raise HTTPException(status_code=422, detail="В тексте не нашлось слов.")

    with db.get_conn() as conn:
        cursor = conn.execute(
            "INSERT INTO texts (title, content, url, source, published_at, status, word_count, analysis_json) "
            "VALUES (?, ?, ?, ?, ?, 'new', ?, ?)",
            (
                title,
                content,
                url,
                source,
                published_at,
                analysis["word_count"],
                json.dumps(analysis, ensure_ascii=False),
            ),
        )
        row = _require_text(conn, int(cursor.lastrowid))
        return _summary(row)


@router.get("/texts")
def list_texts() -> list[dict[str, Any]]:
    with db.get_conn() as conn:
        rows = conn.execute("SELECT * FROM texts ORDER BY added_at DESC, id DESC").fetchall()
        return [_summary(row) for row in rows]


@router.get("/texts/{text_id}")
def get_text(text_id: int) -> dict[str, Any]:
    with db.get_conn() as conn:
        row = _require_text(conn, text_id)
        return _detail(conn, row)


@router.post("/texts/{text_id}/open")
def open_text(text_id: int) -> dict[str, Any]:
    with db.get_conn() as conn:
        row = _require_text(conn, text_id)
        if row["status"] == "new":
            conn.execute("UPDATE texts SET status = 'reading' WHERE id = ?", (text_id,))
        _log_event(conn, "text_opened", text_id=text_id, meta={"title": row["title"]})
        row = _require_text(conn, text_id)
        return _detail(conn, row)


@router.patch("/texts/{text_id}")
def update_text(text_id: int, payload: TextUpdate) -> dict[str, Any]:
    with db.get_conn() as conn:
        _require_text(conn, text_id)
        if payload.last_position is not None:
            conn.execute("UPDATE texts SET last_position = ? WHERE id = ?", (payload.last_position, text_id))
        return _summary(_require_text(conn, text_id))


@router.post("/texts/{text_id}/finish")
def finish_text(text_id: int) -> dict[str, Any]:
    with db.get_conn() as conn:
        row = _require_text(conn, text_id)
        if row["status"] != "finished":
            analysis = json.loads(row["analysis_json"] or "{}")
            # Unfamiliar = looked up in this text and not in the pocket; everything else is familiar.
            comprehension, unknown_count = progress.text_comprehension(conn, text_id, analysis)
            conn.execute(
                "UPDATE texts SET status = 'finished', finished_at = ?, last_position = 100, "
                "comprehension = ?, unknown_count = ? WHERE id = ?",
                (_now_local(), comprehension, unknown_count, text_id),
            )
            _log_event(
                conn,
                "text_finished",
                text_id=text_id,
                meta={"title": row["title"], "comprehension": comprehension},
            )
            row = _require_text(conn, text_id)
        return _summary(row)


@router.delete("/texts/{text_id}")
def delete_text(text_id: int) -> dict[str, Any]:
    with db.get_conn() as conn:
        _require_text(conn, text_id)
        conn.execute("DELETE FROM texts WHERE id = ?", (text_id,))
    return {"ok": True, "id": text_id}


@router.post("/events/word-lookup")
def log_word_lookup(payload: WordLookupIn) -> dict[str, bool]:
    lemma = payload.lemma.strip()
    if not lemma:
        raise HTTPException(status_code=422, detail="Пустая лемма.")
    with db.get_conn() as conn:
        if payload.text_id is not None:
            _require_text(conn, payload.text_id)
        _log_event(conn, "word_lookup", lemma=lemma, text_id=payload.text_id, meta={"form": payload.form})
    return {"ok": True}


@router.post("/events/phrase-translate")
def log_phrase_translate(payload: PhraseTranslateIn) -> dict[str, bool]:
    phrase = " ".join(payload.text.split())
    if not phrase:
        raise HTTPException(status_code=422, detail="Пустая фраза.")
    with db.get_conn() as conn:
        if payload.text_id is not None:
            _require_text(conn, payload.text_id)
        _log_event(conn, "phrase_translate", text_id=payload.text_id, meta={"text": phrase[:500]})
    return {"ok": True}


def _discover_http_error(exc: discover.DiscoverError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=str(exc))


@router.get("/discover/topics")
def discover_topics() -> list[dict[str, str]]:
    return discover.topics_list()


@router.get("/discover")
def discover_articles(topic: str) -> dict[str, Any]:
    topic_id = topic.strip()
    if not topic_id:
        raise HTTPException(status_code=422, detail="Не выбрана тема.")
    try:
        return discover.get_batch(topic_id)
    except discover.DiscoverError as exc:
        raise _discover_http_error(exc) from exc


@router.post("/discover/open")
def discover_open(payload: DiscoverOpenIn) -> dict[str, Any]:
    try:
        text_id = discover.open_article(payload.url, payload.topic.strip())
    except discover.DiscoverError as exc:
        raise _discover_http_error(exc) from exc
    with db.get_conn() as conn:
        return _summary(_require_text(conn, text_id))


@router.get("/progress")
def get_progress() -> dict[str, Any]:
    return progress.build_progress()


@router.get("/pocket")
def list_pocket(q: str = "", status: str = "all", kind: str = "all") -> list[dict[str, Any]]:
    if status not in ("all", "learning", "known"):
        raise HTTPException(status_code=422, detail="Неизвестный фильтр статуса.")
    if kind not in ("all", "word", "phrase"):
        raise HTTPException(status_code=422, detail="Неизвестный фильтр типа.")
    with db.get_conn() as conn:
        rows = conn.execute(POCKET_SELECT + " ORDER BY p.created_at DESC, p.id DESC").fetchall()
    items = [_pocket_dict(row) for row in rows]
    if status != "all":
        items = [item for item in items if item["status"] == status]
    if kind != "all":
        items = [item for item in items if item["kind"] == kind]
    terms = [term.casefold() for term in q.split() if term]
    if terms:
        def haystack(item: dict[str, Any]) -> str:
            return " ".join(
                str(item[key] or "")
                for key in ("text", "lemma", "translation", "note", "context", "source_title")
            ).casefold()

        items = [item for item in items if all(term in haystack(item) for term in terms)]
    return items


@router.post("/pocket")
def create_pocket_item(payload: PocketCreate) -> dict[str, Any]:
    text = " ".join(payload.text.split())
    if not text:
        raise HTTPException(status_code=422, detail="Пустое слово или фраза.")
    if len(text) > 500:
        raise HTTPException(status_code=422, detail="Слишком длинная запись (до 500 символов).")

    kind = payload.kind
    lemma: str | None = None
    if kind == "word":
        lemma = " ".join((payload.lemma or "").split()) or text
        if len(lemma) > 120:
            raise HTTPException(status_code=422, detail="Слишком длинная начальная форма (до 120 символов).")
    translation = _clean_pocket_field(payload.translation, max_length=1000, label="Перевод")
    context = _clean_pocket_field(payload.context, max_length=1000, label="Контекст")
    if context:
        context = " ".join(context.split())
    note = _clean_pocket_field(payload.note, max_length=1000, label="Заметка")

    with db.get_conn() as conn:
        if payload.source_text_id is not None:
            _require_text(conn, payload.source_text_id)

        # One word is identified by its lemma; one phrase by its normalized text.
        existing_id: int | None = None
        if kind == "word":
            key = (lemma or text).casefold()
            rows = conn.execute("SELECT id, lemma, text FROM pocket_items WHERE kind = 'word'").fetchall()
            for row in rows:
                if str(row["lemma"] or row["text"]).casefold() == key:
                    existing_id = int(row["id"])
                    break
        else:
            key = text.casefold()
            rows = conn.execute("SELECT id, text FROM pocket_items WHERE kind = 'phrase'").fetchall()
            for row in rows:
                if " ".join(str(row["text"]).split()).casefold() == key:
                    existing_id = int(row["id"])
                    break

        if existing_id is not None:
            return {**_pocket_dict(_require_pocket(conn, existing_id)), "created": False}

        cursor = conn.execute(
            "INSERT INTO pocket_items (kind, text, lemma, translation, context, source_text_id, status, note) "
            "VALUES (?, ?, ?, ?, ?, ?, 'learning', ?)",
            (kind, text, lemma, translation, context, payload.source_text_id, note),
        )
        item_id = int(cursor.lastrowid)
        _log_event(
            conn,
            "pocket_add",
            lemma=lemma,
            text_id=payload.source_text_id,
            meta={"kind": kind, "text": text[:200], "item_id": item_id},
        )
        return {**_pocket_dict(_require_pocket(conn, item_id)), "created": True}


@router.patch("/pocket/{item_id}")
def update_pocket_item(item_id: int, payload: PocketUpdate) -> dict[str, Any]:
    with db.get_conn() as conn:
        row = _require_pocket(conn, item_id)
        fields = payload.model_fields_set
        updates: list[str] = []
        params: list[Any] = []

        if "translation" in fields:
            updates.append("translation = ?")
            params.append(_clean_pocket_field(payload.translation, max_length=1000, label="Перевод"))
        if "note" in fields:
            updates.append("note = ?")
            params.append(_clean_pocket_field(payload.note, max_length=1000, label="Заметка"))
        if "status" in fields and payload.status is not None and payload.status != row["status"]:
            new_status = payload.status
            updates.extend(["status = ?", "known_at = ?"])
            params.extend([new_status, _now_local() if new_status == "known" else None])
            _log_event(
                conn,
                "pocket_known" if new_status == "known" else "pocket_reopen",
                lemma=row["lemma"],
                text_id=row["source_text_id"],
                meta={"kind": row["kind"], "text": str(row["text"])[:200], "item_id": item_id},
            )

        if updates:
            conn.execute(f"UPDATE pocket_items SET {', '.join(updates)} WHERE id = ?", (*params, item_id))
        return _pocket_dict(_require_pocket(conn, item_id))


@router.delete("/pocket/{item_id}")
def delete_pocket_item(item_id: int) -> dict[str, Any]:
    with db.get_conn() as conn:
        _require_pocket(conn, item_id)
        conn.execute("DELETE FROM pocket_items WHERE id = ?", (item_id,))
    return {"ok": True, "id": item_id}


@router.get("/dictionary/lookup")
def dictionary_lookup(lemma: str) -> dict[str, Any]:
    query = lemma.strip()
    if not query:
        raise HTTPException(status_code=422, detail="Пустая лемма.")
    return dictionary.lookup(query)


def _llm_http_error(exc: llm.LLMError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=str(exc))


@router.get("/llm/settings")
def get_llm_settings() -> dict[str, Any]:
    return llm.settings_view()


@router.put("/llm/settings")
def put_llm_settings(payload: LlmSettingsIn) -> dict[str, Any]:
    provider = payload.provider.strip()
    if provider not in llm.PROVIDERS:
        raise HTTPException(status_code=422, detail="Неизвестный провайдер LLM.")
    try:
        llm.save_settings(provider, payload.model, payload.api_key)
    except llm.LLMError as exc:
        raise _llm_http_error(exc) from exc
    return llm.settings_view()


@router.delete("/llm/key")
def delete_llm_key(provider: str) -> dict[str, Any]:
    provider = provider.strip()
    if provider not in llm.PROVIDERS:
        raise HTTPException(status_code=422, detail="Неизвестный провайдер LLM.")
    try:
        llm.clear_api_key(provider)
    except llm.LLMError as exc:
        raise _llm_http_error(exc) from exc
    return llm.settings_view()


@router.post("/llm/test")
def test_llm_connection() -> dict[str, Any]:
    try:
        return llm.test_connection()
    except llm.LLMError as exc:
        raise _llm_http_error(exc) from exc


@router.post("/llm/translate-word")
def translate_word_llm(payload: WordTranslationIn) -> dict[str, Any]:
    lemma = payload.lemma.strip()
    if not lemma:
        raise HTTPException(status_code=422, detail="Пустая лемма.")
    if len(lemma) > 120:
        raise HTTPException(status_code=422, detail="Слишком длинная лемма.")
    context = (payload.context or "").strip()
    if len(context) > 1000:
        context = context[:1000]
    try:
        return llm.translate_word(
            lemma=lemma,
            form=(payload.form or "").strip()[:120],
            context=context,
            pos_ru=(payload.pos_ru or "").strip()[:80],
            labels=payload.labels[:20],
        )
    except llm.LLMError as exc:
        raise _llm_http_error(exc) from exc


@router.post("/llm/translate-phrase")
def translate_phrase_llm(payload: PhraseTranslationIn) -> dict[str, Any]:
    text = " ".join(payload.text.split())
    if not text:
        raise HTTPException(status_code=422, detail="Пустая фраза.")
    try:
        return llm.translate_phrase(text)
    except llm.LLMError as exc:
        raise _llm_http_error(exc) from exc


@router.get("/settings")
def get_settings() -> dict[str, str]:
    with db.get_conn() as conn:
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
    return {row["key"]: row["value"] for row in rows}


@router.put("/settings/{key}")
def put_setting(key: str, payload: SettingIn) -> dict[str, str]:
    if key not in ALLOWED_SETTINGS:
        raise HTTPException(status_code=400, detail="Неизвестная настройка.")
    value = payload.value.strip()
    with db.get_conn() as conn:
        conn.execute(
            "INSERT INTO settings (key, value, updated_at) VALUES (?, ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
            (key, value, _now_local()),
        )
    return {"key": key, "value": value}
