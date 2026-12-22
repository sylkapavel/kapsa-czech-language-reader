"""Fetch a web article and extract its main text (trafilatura)."""

from __future__ import annotations

import json
from urllib.parse import urlparse

import httpx
import trafilatura

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0 Safari/537.36 Kapsa/1.0.0"
)
TIMEOUT = httpx.Timeout(30.0, connect=10.0)
MIN_TEXT_LENGTH = 100


class ExtractError(ValueError):
    """A user-facing extraction problem (message is shown in the UI)."""


def normalize_url(raw: str) -> str:
    url = (raw or "").strip()
    if not url:
        raise ExtractError("Вставь ссылку на статью.")
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    parsed = urlparse(url)
    if not parsed.netloc or "." not in parsed.netloc:
        raise ExtractError("Это не похоже на ссылку. Пример: https://example.com/article")
    return url


def extract_from_html(html: str, url: str) -> dict[str, str | None]:
    """Extract title/text/metadata from HTML; separated from the network for tests."""
    try:
        raw = trafilatura.extract(
            html,
            url=url,
            output_format="json",
            with_metadata=True,
            include_comments=False,
            include_tables=False,
        )
    except Exception as exc:  # trafilatura can raise various parser errors
        raise ExtractError("Не удалось разобрать страницу.") from exc

    if not raw:
        raise ExtractError("На странице не нашлось текста статьи.")

    data = json.loads(raw)
    text = (data.get("text") or "").strip()
    if len(text) < MIN_TEXT_LENGTH:
        raise ExtractError("На странице слишком мало текста — похоже, это не статья.")

    hostname = data.get("hostname") or urlparse(url).netloc.removeprefix("www.")
    title = (data.get("title") or data.get("excerpt") or "").strip() or None
    return {
        "title": title,
        "content": text,
        "source": data.get("sitename") or hostname,
        "url": url,
        "published_at": data.get("date") or None,
    }


def fetch_article(raw_url: str) -> dict[str, str | None]:
    url = normalize_url(raw_url)
    try:
        with httpx.Client(follow_redirects=True, timeout=TIMEOUT, headers={"User-Agent": USER_AGENT}) as client:
            response = client.get(url)
            response.raise_for_status()
    except httpx.TimeoutException as exc:
        raise ExtractError("Сайт не ответил вовремя. Попробуй позже или вставь текст вручную.") from exc
    except httpx.HTTPStatusError as exc:
        code = exc.response.status_code
        raise ExtractError(f"Сайт ответил ошибкой {code}. Попробуй другую ссылку или вставь текст вручную.") from exc
    except httpx.HTTPError as exc:
        raise ExtractError("Не удалось открыть ссылку. Проверь адрес или вставь текст вручную.") from exc

    content_type = response.headers.get("content-type", "")
    if content_type and "html" not in content_type and "xml" not in content_type:
        raise ExtractError("По ссылке не веб-страница. Нужна ссылка на статью или можно вставить текст вручную.")

    return extract_from_html(response.text, str(response.url))
