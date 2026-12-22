"""«Что почитать»: fresh Czech articles from RSS feeds, offline complexity, shown history."""

from __future__ import annotations

import concurrent.futures
import html
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import httpx

from . import db, extract, morph
from .feed_config import (
    ARTICLE_TTL_HOURS,
    DISCOVER_TOPICS,
    FEED_TTL_MINUTES,
    MIN_ARTICLE_CHARS,
    USER_AGENT,
)

SEEN_KEY = "discover:seen"
BATCH_SIZE = 3
EXCERPT_LENGTH = 240
TRACKING_PARAMS = {"fbclid", "gclid", "yclid", "mc_cid", "mc_eid", "ref", "ref_src"}
XML_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
XML_ENCODING = re.compile(rb'<\?xml[^>]*encoding=["\']([A-Za-z0-9._-]+)["\']', re.I)
HTML_TAGS = re.compile(r"<[^>]+>")


class DiscoverError(RuntimeError):
    """User-facing discover problem with an HTTP status hint."""

    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.status_code = status_code


# ---------------------------------------------------------------------------
# URLs, text and dates
# ---------------------------------------------------------------------------


def clean_url(raw: str) -> str:
    """Strip fragments and tracking query params, keep the link usable for fetching."""
    value = (raw or "").strip()
    if not value:
        return ""
    if value.startswith("//"):
        value = "https:" + value
    if not value.lower().startswith(("http://", "https://")):
        return ""
    parts = urlsplit(value)
    scheme = parts.scheme.lower()
    if scheme not in ("http", "https"):
        return ""
    host = parts.netloc.lower()
    if not host or "." not in host:
        return ""
    query = []
    for key, val in parse_qsl(parts.query, keep_blank_values=True):
        low = key.lower()
        if low.startswith("utm_") or low in TRACKING_PARAMS:
            continue
        query.append((key, val))
    path = parts.path or "/"
    if path != "/":
        path = path.rstrip("/") or "/"
    return urlunsplit((scheme, host, path, urlencode(query), ""))


def url_key(raw: str) -> str:
    """Comparison key: same article with/without www, http/https or trailing slash is equal."""
    cleaned = clean_url(raw)
    if not cleaned:
        return ""
    parts = urlsplit(cleaned)
    host = parts.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    return urlunsplit(("https", host, parts.path.rstrip("/") or "/", parts.query, ""))


def _plain_text(raw: str) -> str:
    value = html.unescape(raw or "")
    value = HTML_TAGS.sub(" ", value)
    return " ".join(value.split()).strip()


def _make_excerpt(text: str, limit: int = EXCERPT_LENGTH) -> str:
    value = " ".join((text or "").split()).strip()
    if len(value) <= limit:
        return value
    cut = value[:limit]
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip(" ,.;:—-") + "…"


def _iso_from_datetime(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


def parse_date(raw: str) -> str | None:
    text = (raw or "").strip()
    if not text:
        return None
    try:
        return _iso_from_datetime(parsedate_to_datetime(text))
    except (TypeError, ValueError, IndexError):
        pass
    try:
        return _iso_from_datetime(datetime.fromisoformat(text.replace("Z", "+00:00")))
    except ValueError:
        return None


def _timestamp(iso_value: str | None) -> float:
    if not iso_value:
        return 0.0
    try:
        dt = datetime.fromisoformat(iso_value)
    except ValueError:
        return 0.0
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.timestamp()


# ---------------------------------------------------------------------------
# RSS / Atom parsing
# ---------------------------------------------------------------------------


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def _item_link(item: ET.Element) -> str:
    fallback = ""
    for child in item:
        if _local(child.tag) != "link":
            continue
        href = (child.attrib.get("href") or child.text or "").strip()
        if not href:
            continue
        typ = (child.attrib.get("type") or "").lower()
        rel = (child.attrib.get("rel") or "").lower()
        if typ.startswith(("audio/", "image/", "video/")) or href.lower().endswith(
            (".mp3", ".jpg", ".jpeg", ".png", ".gif")
        ):
            fallback = fallback or href
            continue
        if rel in ("", "alternate"):
            return href
        fallback = fallback or href
    return fallback


def _decode_xml(xml_bytes: bytes) -> str:
    """Decode feed bytes using the encoding from the XML declaration (some Czech feeds use windows-1250)."""
    match = XML_ENCODING.search(xml_bytes[:300])
    encoding = match.group(1).decode("ascii", errors="ignore") if match else "utf-8"
    try:
        text = xml_bytes.decode(encoding, errors="replace")
    except LookupError:
        text = xml_bytes.decode("utf-8", errors="replace")
    return XML_CONTROL_CHARS.sub("", text.lstrip("\ufeff")).strip()


def parse_feed(xml_bytes: bytes, *, feed_name: str = "") -> list[dict[str, Any]]:
    """Parse RSS 2.0 or Atom bytes into feed items; broken XML gives an empty list."""
    text = _decode_xml(xml_bytes)
    if not text:
        return []
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return []

    items = [element for element in root.iter() if _local(element.tag) == "item"]
    if not items:
        items = [element for element in root.iter() if _local(element.tag) == "entry"]

    result: list[dict[str, Any]] = []
    for item in items:
        title = summary = raw_date = ""
        for child in item:
            name = _local(child.tag)
            if name == "title" and not title:
                title = _plain_text("".join(child.itertext()))
            elif name in ("description", "summary", "content") and not summary:
                summary = _plain_text("".join(child.itertext()))
            elif name in ("pubdate", "published", "updated", "date") and not raw_date:
                raw_date = "".join(child.itertext()).strip()
        url = clean_url(_item_link(item))
        if not url or not title:
            continue
        result.append(
            {
                "title": title,
                "url": url,
                "excerpt": _make_excerpt(summary),
                "published_at": parse_date(raw_date),
                "source": feed_name,
            }
        )
    return result


# ---------------------------------------------------------------------------
# Cache and network
# ---------------------------------------------------------------------------


def _now_local() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def read_cache(key: str, max_age_seconds: int | None) -> Any:
    """Read a JSON value from feed_cache; max_age_seconds=None ignores age."""
    with db.get_conn() as conn:
        row = conn.execute(
            "SELECT value, fetched_at FROM feed_cache WHERE key = ?", (key,)
        ).fetchone()
    if row is None:
        return None
    if max_age_seconds is not None:
        try:
            fetched = datetime.strptime(str(row["fetched_at"]), "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return None
        if (datetime.now() - fetched).total_seconds() > max_age_seconds:
            return None
    try:
        return json.loads(row["value"])
    except (TypeError, ValueError):
        return None


def write_cache(key: str, value: Any) -> None:
    with db.get_conn() as conn:
        conn.execute(
            "INSERT INTO feed_cache (key, value, fetched_at) VALUES (?, ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value, fetched_at = excluded.fetched_at",
            (key, json.dumps(value, ensure_ascii=False), _now_local()),
        )


def download_feed(url: str) -> bytes:
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*",
    }
    with httpx.Client(
        follow_redirects=True, timeout=httpx.Timeout(12.0, connect=6.0), headers=headers
    ) as client:
        response = client.get(url)
        response.raise_for_status()
        return response.content


def fetch_article_data(url: str) -> dict[str, Any]:
    return extract.fetch_article(url)


def _load_feed(feed: dict[str, str]) -> list[dict[str, Any]]:
    url = str(feed["url"])
    cache_key = f"feed:{url_key(url) or url}"
    cached = read_cache(cache_key, FEED_TTL_MINUTES * 60)
    if isinstance(cached, list):
        return cached
    try:
        items = parse_feed(download_feed(url), feed_name=str(feed.get("name") or ""))
    except Exception:  # noqa: BLE001 - a broken/unreachable feed is skipped silently
        return []
    if items:
        write_cache(cache_key, items)
    return items


def _load_topic_feeds(topic_cfg: dict[str, Any]) -> list[dict[str, Any]]:
    feeds: list[dict[str, str]] = list(topic_cfg["feeds"])  # type: ignore[arg-type]
    if not feeds:
        return []
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(6, len(feeds))) as pool:
        nested = list(pool.map(_load_feed, feeds))
    merged: list[dict[str, Any]] = []
    for items in nested:
        merged.extend(items)
    return merged


def _load_article(candidate: dict[str, Any]) -> dict[str, Any] | None:
    url = str(candidate.get("url") or "")
    key = url_key(url)
    if not key:
        return None
    cache_key = f"article:{key}"
    cached = read_cache(cache_key, ARTICLE_TTL_HOURS * 3600)
    if isinstance(cached, dict) and cached.get("content"):
        if not cached.get("excerpt"):
            cached["excerpt"] = candidate.get("excerpt") or _make_excerpt(str(cached["content"]), 220)
        return cached

    try:
        article = fetch_article_data(url)
    except Exception:  # noqa: BLE001 - unreachable / paywalled / not an article -> skip silently
        stale = read_cache(cache_key, None)
        if isinstance(stale, dict) and stale.get("content"):
            if not stale.get("excerpt"):
                stale["excerpt"] = _make_excerpt(str(stale["content"]), 220)
            return stale
        return None

    content = str(article.get("content") or "").strip()
    if len(content) < MIN_ARTICLE_CHARS:
        return None
    data = {
        "title": str(article.get("title") or "").strip() or str(candidate.get("title") or ""),
        "content": content,
        "excerpt": str(candidate.get("excerpt") or "") or _make_excerpt(content, 220),
        "url": url,
        "source": str(candidate.get("source") or article.get("source") or "").strip(),
        "published_at": candidate.get("published_at") or article.get("published_at"),
    }
    write_cache(cache_key, data)
    return data


# ---------------------------------------------------------------------------
# Public operations
# ---------------------------------------------------------------------------


def topics_list() -> list[dict[str, str]]:
    return [
        {"id": topic_id, "label": str(cfg["label"])}
        for topic_id, cfg in DISCOVER_TOPICS.items()
    ]


def _complexity(content: str, known: set[str]) -> tuple[int, int]:
    analysis = morph.analyze_text(content)
    tokens = [
        token
        for paragraph in analysis.get("paragraphs", [])
        for token in paragraph
        if token.get("word")
    ]
    word_count = len(tokens)
    unknown = sum(
        1
        for token in tokens
        if str(token.get("lemma") or token.get("form") or "").lower() not in known
    )
    return word_count, unknown


def _sorted_candidates(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    unique: dict[str, dict[str, Any]] = {}
    for item in items:
        key = url_key(str(item.get("url") or ""))
        if not key or key in unique:
            continue
        unique[key] = item
    result = list(unique.values())
    # Newest first; items without a parsed date keep their order after dated ones.
    indexed = list(enumerate(result))
    indexed.sort(key=lambda pair: (-_timestamp(pair[1].get("published_at")), pair[0]))
    return [item for _, item in indexed]


def _existing_text_keys() -> set[str]:
    with db.get_conn() as conn:
        rows = conn.execute("SELECT url FROM texts WHERE url IS NOT NULL").fetchall()
    return {url_key(str(row["url"])) for row in rows if url_key(str(row["url"]))}


def _known_lemmas() -> set[str]:
    with db.get_conn() as conn:
        rows = conn.execute(
            "SELECT lemma FROM pocket_items WHERE lemma IS NOT NULL AND lemma <> ''"
        ).fetchall()
    return {str(row["lemma"]).lower() for row in rows}


def _load_seen() -> list[str]:
    value = read_cache(SEEN_KEY, None)
    if not isinstance(value, list):
        return []
    return [key for key in (url_key(str(item)) for item in value) if key]


def _remember_seen(keys: list[str]) -> None:
    if not keys:
        return
    seen = _load_seen()
    known = set(seen)
    for key in keys:
        if key and key not in known:
            seen.append(key)
            known.add(key)
    write_cache(SEEN_KEY, seen)


def get_batch(topic_id: str) -> dict[str, Any]:
    """Return up to 3 unseen articles from distinct sources and remember them as shown."""
    topic = (topic_id or "").strip()
    if topic not in DISCOVER_TOPICS:
        raise DiscoverError("Неизвестная тема.", 422)

    feeds_items = _load_topic_feeds(DISCOVER_TOPICS[topic])
    candidates = _sorted_candidates(feeds_items)
    skip = _existing_text_keys() | set(_load_seen())
    known = _known_lemmas()

    articles: list[dict[str, Any]] = []
    chosen_keys: list[str] = []
    chosen_sources: set[str] = set()

    for candidate in candidates:
        if len(articles) >= BATCH_SIZE:
            break
        key = url_key(str(candidate.get("url") or ""))
        if not key or key in skip:
            continue
        source = str(candidate.get("source") or "").strip()
        source_key = source.casefold()
        if source_key in chosen_sources:
            continue
        article = _load_article(candidate)
        if article is None:
            continue
        try:
            word_count, unknown_count = _complexity(str(article["content"]), known)
        except Exception as exc:  # noqa: BLE001
            raise DiscoverError("Не удалось разобрать статью (UDPipe). Попробуй ещё раз.", 503) from exc
        if word_count <= 0:
            continue
        chosen_sources.add(source_key)
        chosen_keys.append(key)
        articles.append(
            {
                "url": article["url"],
                "title": article["title"],
                "excerpt": article["excerpt"],
                "source": article["source"] or source,
                "published_at": article.get("published_at"),
                "word_count": word_count,
                "unknown_count": unknown_count,
            }
        )

    _remember_seen(chosen_keys)
    return {"topic": topic, "articles": articles, "exhausted": len(articles) < BATCH_SIZE}


def _find_text_by_key(conn: Any, key: str) -> int | None:
    rows = conn.execute("SELECT id, url FROM texts WHERE url IS NOT NULL ORDER BY id").fetchall()
    for row in rows:
        if url_key(str(row["url"])) == key:
            return int(row["id"])
    return None


def open_article(raw_url: str, topic_id: str) -> int:
    """Save the chosen article to the library and return its text id (existing one if duplicate)."""
    topic = (topic_id or "").strip()
    if topic not in DISCOVER_TOPICS:
        raise DiscoverError("Неизвестная тема.", 422)
    url = clean_url(raw_url)
    key = url_key(url)
    if not key:
        raise DiscoverError("Некорректная ссылка на статью.", 422)

    with db.get_conn() as conn:
        existing = _find_text_by_key(conn, key)
    if existing is not None:
        return existing

    article = _load_article({"url": url, "source": ""})
    if article is None:
        raise DiscoverError("Не удалось получить текст статьи. Попробуй другой вариант.", 502)

    content = str(article["content"]).strip()
    title = str(article["title"]).strip() or "Без названия"
    try:
        analysis = morph.analyze_text(content)
    except Exception as exc:  # noqa: BLE001
        raise DiscoverError("Не удалось разобрать статью (UDPipe). Попробуй ещё раз.", 503) from exc
    if analysis["word_count"] == 0:
        raise DiscoverError("В статье не нашлось слов.", 422)

    with db.get_conn() as conn:
        existing = _find_text_by_key(conn, key)
        if existing is not None:
            return existing
        cursor = conn.execute(
            "INSERT INTO texts (title, content, url, source, topic, published_at, status, word_count, analysis_json) "
            "VALUES (?, ?, ?, ?, ?, ?, 'new', ?, ?)",
            (
                title,
                content,
                url,
                str(article.get("source") or "").strip() or None,
                topic,
                article.get("published_at"),
                analysis["word_count"],
                json.dumps(analysis, ensure_ascii=False),
            ),
        )
        return int(cursor.lastrowid)
