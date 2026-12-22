"""Tests for stage 7: «Что почитать» — RSS parsing, batches, cache, seen history, saving."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
import warnings
from pathlib import Path
from unittest import mock
from xml.sax.saxutils import escape

warnings.filterwarnings("ignore", message="Using `httpx` with `starlette.testclient`")

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

_TMP_DIR = tempfile.TemporaryDirectory()
os.environ["KAPSA_DB_PATH"] = str(Path(_TMP_DIR.name) / "stage7.db")
os.environ["KAPSA_ENV_PATH"] = str(Path(_TMP_DIR.name) / ".env")

from fastapi.testclient import TestClient  # noqa: E402

from app import db, discover, extract, feed_config  # noqa: E402
from app.main import app  # noqa: E402

# Long enough for MIN_ARTICLE_CHARS; 16 × 4 words = 64 words.
ARTICLE_A = ("Dnes jdeme do školy. " * 16).strip()
ARTICLE_B = ("Zítra pojedeme na výlet. " * 16).strip()


def rss_bytes(channel_title: str, items: list[tuple[str, str, str, str]]) -> bytes:
    parts = [
        '<?xml version="1.0" encoding="utf-8"?><rss version="2.0"><channel>',
        f"<title>{escape(channel_title)}</title>",
    ]
    for title, link, description, pub_date in items:
        parts.append("<item>")
        parts.append(f"<title>{escape(title)}</title>")
        parts.append(f"<link>{escape(link)}</link>")
        parts.append(f"<description>{escape(description)}</description>")
        if pub_date:
            parts.append(f"<pubDate>{escape(pub_date)}</pubDate>")
        parts.append("</item>")
    parts.append("</channel></rss>")
    return "".join(parts).encode("utf-8")


def feed_urls(topic: str) -> list[str]:
    feeds = feed_config.DISCOVER_TOPICS[topic]["feeds"]
    return [str(feed["url"]) for feed in feeds]  # type: ignore[index]


def feed_names(topic: str) -> list[str]:
    feeds = feed_config.DISCOVER_TOPICS[topic]["feeds"]
    return [str(feed["name"]) for feed in feeds]  # type: ignore[index]


def article(title: str, content: str = ARTICLE_A) -> dict[str, str]:
    return {
        "title": title,
        "content": content,
        "url": "https://example.invalid/article",
        "source": "ignored-source",
        "published_at": "2026-12-22",
    }


class DiscoverUnitTest(unittest.TestCase):
    def test_clean_url_and_key(self) -> None:
        cleaned = discover.clean_url(
            "HTTPS://WWW.Example.cz/clanek/?utm_source=rss&id=5&fbclid=abc#section"
        )
        self.assertEqual(cleaned, "https://www.example.cz/clanek?id=5")
        self.assertEqual(
            discover.url_key("http://www.example.cz/clanek?utm_source=x"),
            discover.url_key("https://example.cz/clanek/"),
        )
        self.assertEqual(discover.clean_url("//example.cz/a"), "https://example.cz/a")
        self.assertEqual(discover.clean_url("ftp://example.cz/a"), "")
        self.assertEqual(discover.clean_url("https://example/a"), "")
        self.assertEqual(discover.url_key(""), "")

    def test_parse_feed_rss(self) -> None:
        xml = rss_bytes(
            "Test feed",
            [
                (
                    "  Nový <b>článek</b> &amp; komentář ",
                    "https://example.cz/a?utm_source=rss&id=1#top",
                    "<p>První <i>odstavec</i> &amp; anotace.</p>",
                    "Tue, 22 Dec 2026 15:30:00 +0100",
                ),
                ("Без даты", "https://example.cz/b", "Anotace", ""),
                ("Без ссылки", "", "Anotace", "Tue, 22 Dec 2026 10:00:00 +0100"),
            ],
        )
        items = discover.parse_feed(xml, feed_name="Test.cz")
        self.assertEqual(len(items), 2)
        first = items[0]
        self.assertEqual(first["title"], "Nový článek & komentář")
        self.assertEqual(first["url"], "https://example.cz/a?id=1")
        self.assertEqual(first["excerpt"], "První odstavec & anotace.")
        self.assertEqual(first["source"], "Test.cz")
        self.assertEqual(first["published_at"], "2026-12-22T14:30:00+00:00")
        self.assertIsNone(items[1]["published_at"])

    def test_parse_feed_atom_skips_enclosure(self) -> None:
        atom = """<?xml version="1.0" encoding="utf-8"?>
        <feed xmlns="http://www.w3.org/2005/Atom">
          <title>Atom feed</title>
          <entry>
            <title>Atom článek</title>
            <link rel="enclosure" type="audio/mpeg" href="https://example.cz/sound.mp3"/>
            <link rel="alternate" type="text/html" href="https://www.example.cz/atom/1"/>
            <published>2026-12-22T08:45:00Z</published>
            <summary type="html">&lt;p&gt;Atom anotace&lt;/p&gt;</summary>
          </entry>
        </feed>"""
        items = discover.parse_feed(atom.encode("utf-8"), feed_name="Atom.cz")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["url"], "https://www.example.cz/atom/1")
        self.assertEqual(items[0]["title"], "Atom článek")
        self.assertEqual(items[0]["excerpt"], "Atom anotace")
        self.assertEqual(items[0]["published_at"], "2026-12-22T08:45:00+00:00")

    def test_parse_feed_honours_declared_encoding(self) -> None:
        xml = (
            '<?xml version="1.0" encoding="windows-1250"?>'
            "<rss version=\"2.0\"><channel><title>Test</title><item>"
            "<title>Příliš žluťoučký kůň</title>"
            "<link>https://example.cz/encoded</link>"
            "<description>Vánoční světýlka a řetězy</description>"
            "</item></channel></rss>"
        ).encode("cp1250")
        items = discover.parse_feed(xml, feed_name="Kurzy.cz")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["title"], "Příliš žluťoučký kůň")
        self.assertEqual(items[0]["excerpt"], "Vánoční světýlka a řetězy")

    def test_parse_feed_broken_xml_and_dates(self) -> None:
        self.assertEqual(discover.parse_feed(b"<rss><channel><item>"), [])
        self.assertEqual(discover.parse_feed(b""), [])
        self.assertEqual(discover.parse_date("2026-12-22T08:45:00Z"), "2026-12-22T08:45:00+00:00")
        self.assertIsNone(discover.parse_date("not a date"))
        self.assertIsNone(discover.parse_date(""))

    def test_excerpt_truncation(self) -> None:
        text = "slovo " * 100
        excerpt = discover._make_excerpt(text, limit=40)
        self.assertLessEqual(len(excerpt), 41)
        self.assertTrue(excerpt.endswith("…"))
        self.assertEqual(discover._make_excerpt("  krátký   text  "), "krátký text")

    def test_exception_status(self) -> None:
        self.assertEqual(discover.DiscoverError("x").status_code, 502)
        self.assertEqual(discover.DiscoverError("x", 422).status_code, 422)


class DiscoverApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        isolated_db = Path(_TMP_DIR.name) / "stage7_isolated.db"
        if isolated_db.exists():
            isolated_db.unlink()
        os.environ["KAPSA_DB_PATH"] = str(isolated_db)
        os.environ["KAPSA_ENV_PATH"] = str(Path(_TMP_DIR.name) / "stage7_isolated.env")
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

    def _patch_topic(
        self,
        topic: str,
        feeds: dict[str, bytes | Exception],
        articles: dict[str, dict[str, str] | Exception],
        *,
        default_feed_items: list[tuple[str, str, str, str]] | None = None,
    ) -> tuple[list[str], list[str]]:
        """Patch discover network calls for every feed of a topic; never touches the network."""
        feed_calls: list[str] = []
        article_calls: list[str] = []
        default_xml = rss_bytes("Empty", default_feed_items or [])

        def fake_download(url: str) -> bytes:
            feed_calls.append(url)
            value = feeds.get(url, default_xml)
            if isinstance(value, Exception):
                raise value
            return value

        def fake_article(url: str) -> dict[str, str]:
            article_calls.append(url)
            value = articles.get(url)
            if value is None:
                raise extract.ExtractError("На странице не нашлось текста статьи.")
            if isinstance(value, Exception):
                raise value
            return value

        for patcher in (
            mock.patch.object(discover, "download_feed", side_effect=fake_download),
            mock.patch.object(discover, "fetch_article_data", side_effect=fake_article),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        return feed_calls, article_calls

    def _add_to_pocket(self, text: str, lemma: str, status: str = "learning") -> None:
        res = self.client.post("/api/pocket", json={"kind": "word", "text": text, "lemma": lemma})
        self.assertEqual(res.status_code, 200, res.text)
        if status == "known":
            item_id = res.json()["id"]
            self.assertEqual(self.client.patch(f"/api/pocket/{item_id}", json={"status": "known"}).status_code, 200)

    def _discover(self, topic: str = "news"):
        return self.client.get("/api/discover", params={"topic": topic})

    def _setup_three_news_feeds(self):
        f0, f1, f2 = feed_urls("news")
        feeds = {
            f0: rss_bytes(
                "Forum24",
                [
                    ("A1", "https://www.forum24.cz/a1?utm_source=rss", "Анонс <b>A1</b>", "Tue, 22 Dec 2026 15:00:00 +0100"),
                    ("A2", "https://www.forum24.cz/a2", "Анонс A2", "Mon, 21 Dec 2026 12:00:00 +0100"),
                    ("A3", "https://www.forum24.cz/a3", "Анонс A3", "Sun, 20 Dec 2026 12:00:00 +0100"),
                ],
            ),
            f1: rss_bytes(
                "Ahaonline",
                [
                    ("B1", "https://www.ahaonline.cz/b1", "Анонс B1", "Tue, 22 Dec 2026 14:00:00 +0100"),
                    ("B1 duplicate", "https://forum24.cz/a1/", "Дубль", "Mon, 21 Dec 2026 09:00:00 +0100"),
                    ("B2", "https://www.ahaonline.cz/b2", "Анонс B2", "Sun, 20 Dec 2026 10:00:00 +0100"),
                    ("B3", "https://www.ahaonline.cz/b3", "Анонс B3", "Sat, 19 Dec 2026 10:00:00 +0100"),
                ],
            ),
            f2: rss_bytes(
                "Super",
                [
                    ("C1", "https://www.super.cz/c1", "Анонс C1", "Tue, 22 Dec 2026 13:00:00 +0100"),
                    ("C2", "https://www.super.cz/c2", "Анонс C2", "Mon, 21 Dec 2026 11:00:00 +0100"),
                    ("C3", "https://www.super.cz/c3", "Анонс C3", "Sun, 20 Dec 2026 11:00:00 +0100"),
                ],
            ),
        }
        articles = {
            "https://www.forum24.cz/a1": article("A1 titulek"),
            "https://www.forum24.cz/a2": article("A2 titulek", ARTICLE_B),
            "https://www.forum24.cz/a3": article("A3 titulek"),
            "https://www.ahaonline.cz/b1": extract.ExtractError("timeout"),
            "https://www.ahaonline.cz/b2": article("B2 titulek"),
            "https://www.ahaonline.cz/b3": article("B3 titulek", ARTICLE_B),
            "https://www.super.cz/c1": article("C1 titulek", ARTICLE_B),
            "https://www.super.cz/c2": article("C2 titulek"),
            "https://www.super.cz/c3": article("C3 titulek", ARTICLE_B),
        }
        return feeds, articles

    def test_topics_endpoint(self) -> None:
        res = self.client.get("/api/discover/topics")
        self.assertEqual(res.status_code, 200)
        topics = res.json()
        self.assertEqual(
            [topic["id"] for topic in topics],
            ["news", "culture", "science", "sport", "economy", "games"],
        )
        self.assertEqual(
            [topic["label"] for topic in topics],
            ["Новости", "Культура", "Наука и техника", "Спорт", "Экономика", "Компьютерные игры"],
        )
        for topic in topics:
            self.assertTrue(set(topic) == {"id", "label"})

    def test_batches_distinct_sources_complexity_seen_and_cache(self) -> None:
        self._add_to_pocket("jdeme", "jít")
        self._add_to_pocket("školy", "škola", "known")
        feeds, articles = self._setup_three_news_feeds()
        feed_calls, article_calls = self._patch_topic("news", feeds, articles)

        first = self._discover("news")
        self.assertEqual(first.status_code, 200, first.text)
        data = first.json()
        self.assertEqual(data["topic"], "news")
        self.assertFalse(data["exhausted"])
        self.assertEqual(len(data["articles"]), 3)
        items = data["articles"]
        self.assertEqual([item["url"] for item in items], [
            "https://www.forum24.cz/a1",
            "https://www.super.cz/c1",
            "https://www.ahaonline.cz/b2",
        ])
        self.assertEqual([item["source"] for item in items], ["Forum24", "Super.cz", "Ahaonline.cz"])
        self.assertEqual([item["title"] for item in items], ["A1 titulek", "C1 titulek", "B2 titulek"])
        self.assertEqual(items[0]["excerpt"], "Анонс A1")
        self.assertEqual(items[0]["published_at"], "2026-12-22T14:00:00+00:00")
        self.assertEqual(items[1]["published_at"], "2026-12-22T12:00:00+00:00")
        # A1 and B2 use ARTICLE_A (64 words, 32 unfamiliar); C1 uses ARTICLE_B (64 words, all unfamiliar).
        self.assertEqual((items[0]["word_count"], items[0]["unknown_count"]), (64, 32))
        self.assertEqual((items[1]["word_count"], items[1]["unknown_count"]), (64, 64))
        self.assertEqual((items[2]["word_count"], items[2]["unknown_count"]), (64, 32))
        for item in items:
            self.assertNotIn("content", item)
            self.assertEqual(set(item), {"url", "title", "excerpt", "source", "published_at", "word_count", "unknown_count"})
        self.assertEqual(len(feed_calls), 3)
        # A1, C1, B2 succeeded; B1 failed and was skipped; A2/A3/C2/C3 were not fetched due to same source.
        self.assertEqual(
            article_calls,
            [
                "https://www.forum24.cz/a1",
                "https://www.ahaonline.cz/b1",
                "https://www.super.cz/c1",
                "https://www.ahaonline.cz/b2",
            ],
        )
        self.assertEqual(len(discover._load_seen()), 3)
        with db.get_conn() as conn:
            cached_feeds = {row["key"] for row in conn.execute("SELECT key FROM feed_cache").fetchall()}
        self.assertIn("discover:seen", cached_feeds)
        self.assertIn("article:https://forum24.cz/a1", cached_feeds)

        # "Другие варианты": feeds come from cache, previously shown/failed items behave as expected.
        feed_calls.clear()
        article_calls.clear()
        second = self._discover("news").json()
        self.assertFalse(second["exhausted"])
        self.assertEqual([item["url"] for item in second["articles"]], [
            "https://www.forum24.cz/a2",
            "https://www.super.cz/c2",
            "https://www.ahaonline.cz/b3",
        ])
        self.assertEqual([item["source"] for item in second["articles"]], ["Forum24", "Super.cz", "Ahaonline.cz"])
        self.assertEqual(len(article_calls), 4)  # B1 retried, then A2, C2, B3
        self.assertEqual(feed_calls, [])
        self.assertEqual(len(discover._load_seen()), 6)

        # Only two more usable articles remain (A3, C3): return them and flag exhaustion.
        third = self._discover("news").json()
        self.assertTrue(third["exhausted"])
        self.assertEqual([item["url"] for item in third["articles"]], [
            "https://www.forum24.cz/a3",
            "https://www.super.cz/c3",
        ])
        fourth = self._discover("news").json()
        self.assertTrue(fourth["exhausted"])
        self.assertEqual(fourth["articles"], [])

    def test_feed_cache_ttl(self) -> None:
        feeds, articles = self._setup_three_news_feeds()
        feed_calls, article_calls = self._patch_topic("news", feeds, articles)
        self.assertEqual(len(self._discover("news").json()["articles"]), 3)
        self.assertEqual(len(feed_calls), 3)
        self.assertEqual(len(self._discover("news").json()["articles"]), 3)
        self.assertEqual(len(feed_calls), 3)

        with db.get_conn() as conn:
            conn.execute("UPDATE feed_cache SET fetched_at = '2000-01-01 00:00:00' WHERE key LIKE 'feed:%'")
        article_calls.clear()
        third = self._discover("news").json()
        self.assertEqual(len(feed_calls), 6)
        self.assertTrue(len(third["articles"]) >= 1)
        # Freshly cached articles are not downloaded again.
        self.assertNotIn("https://www.forum24.cz/a2", article_calls)
        self.assertNotIn("https://www.super.cz/c2", article_calls)
        self.assertNotIn("https://www.ahaonline.cz/b3", article_calls)

    def test_open_article_saves_to_library_and_dedups(self) -> None:
        science_feeds = feed_urls("science")
        only_url = "https://www.root.cz/clanky/test-clanek/?utm_source=rss"
        feeds = {
            science_feeds[0]: rss_bytes(
                "Root.cz",
                [("Testovací článek", only_url, "Анонс статьи", "Tue, 22 Dec 2026 09:00:00 +0100")],
            )
        }
        articles = {"https://www.root.cz/clanky/test-clanek": article("Testovací článek")}
        feed_calls, article_calls = self._patch_topic("science", feeds, articles)

        batch = self._discover("science").json()
        self.assertEqual(len(batch["articles"]), 1)
        self.assertTrue(batch["exhausted"])
        card = batch["articles"][0]
        self.assertEqual(card["url"], "https://www.root.cz/clanky/test-clanek")
        self.assertEqual(len(article_calls), 1)

        opened = self.client.post("/api/discover/open", json={"url": card["url"], "topic": "science"})
        self.assertEqual(opened.status_code, 200, opened.text)
        saved = opened.json()
        self.assertEqual(saved["title"], "Testovací článek")
        self.assertEqual(saved["status"], "new")
        self.assertEqual(saved["url"], "https://www.root.cz/clanky/test-clanek")
        self.assertEqual(saved["source"], "Root.cz")
        self.assertEqual(saved["word_count"], 64)
        self.assertEqual(len(article_calls), 1)  # article text comes from the cache

        with db.get_conn() as conn:
            row = conn.execute("SELECT * FROM texts WHERE id = ?", (saved["id"],)).fetchone()
        self.assertEqual(row["topic"], "science")
        self.assertEqual(row["published_at"], "2026-12-22T08:00:00+00:00")
        self.assertEqual(row["content"], ARTICLE_A)
        self.assertIsNotNone(row["analysis_json"])
        detail = self.client.get(f"/api/texts/{saved['id']}").json()
        self.assertEqual(detail["content"], ARTICLE_A)
        self.assertEqual(detail["analysis"]["paragraphs"][0][0]["form"], "Dnes")
        self.assertEqual(detail["status"], "new")

        # Same article (with tracking/www variations) returns the existing library item.
        again = self.client.post(
            "/api/discover/open",
            json={"url": "https://root.cz/clanky/test-clanek?utm_source=other", "topic": "science"},
        )
        self.assertEqual(again.status_code, 200)
        self.assertEqual(again.json()["id"], saved["id"])
        with db.get_conn() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM texts").fetchone()[0], 1)

        # Library URL and seen history both exclude it from future suggestions.
        article_calls.clear()
        feed_calls.clear()
        after = self._discover("science").json()
        self.assertEqual(after["articles"], [])
        self.assertTrue(after["exhausted"])
        self.assertNotIn(science_feeds[0], feed_calls)  # the feed with articles is cached
        self.assertEqual(article_calls, [])

    def test_existing_library_url_is_not_suggested(self) -> None:
        feeds, articles = self._setup_three_news_feeds()
        # Add an article URL to the library manually (as if added from a link earlier).
        created = self.client.post(
            "/api/texts",
            json={
                "title": "Уже в библиотеке",
                "content": "Dnes jdeme do školy. Toto je již uložený text v knihovně.",
                "url": "https://www.forum24.cz/a1?utm_source=old",
            },
        )
        self.assertEqual(created.status_code, 201, created.text)

        _feed_calls, article_calls = self._patch_topic("news", feeds, articles)
        batch = self._discover("news").json()
        self.assertEqual(len(batch["articles"]), 3)
        for item in batch["articles"]:
            self.assertNotEqual(discover.url_key(item["url"]), discover.url_key("https://www.forum24.cz/a1"))
        self.assertNotIn("https://www.forum24.cz/a1?utm_source=rss", article_calls)
        self.assertNotIn("https://www.forum24.cz/a1", article_calls)

    def test_broken_feeds_and_short_articles_are_skipped(self) -> None:
        game_feeds = feed_urls("games")
        ok_url = "https://gamesmag.cz/ok-clanek"
        feeds = {
            game_feeds[0]: b"<rss><channel><item>broken",
            game_feeds[1]: ConnectionError("network down"),
            game_feeds[2]: rss_bytes(
                "Gamepark.cz",
                [
                    ("Short", "https://www.gamepark.cz/short", "Short", "Tue, 22 Dec 2026 12:00:00 +0100"),
                    ("Locked", "https://www.gamepark.cz/locked", "Locked", "Tue, 22 Dec 2026 11:00:00 +0100"),
                ],
            ),
            game_feeds[3]: rss_bytes(
                "Herniarchiv.cz",
                [("OK článek", ok_url, "Анонс OK", "Mon, 21 Dec 2026 10:00:00 +0000")],
            ),
        }
        articles = {
            "https://www.gamepark.cz/short": article("Short", "Krátké."),
            "https://www.gamepark.cz/locked": extract.ExtractError("платный контент"),
            ok_url: article("OK článek"),
        }
        self._patch_topic("games", feeds, articles)
        res = self._discover("games")
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()
        self.assertTrue(data["exhausted"])
        self.assertEqual(len(data["articles"]), 1)
        self.assertEqual(data["articles"][0]["url"], ok_url)
        self.assertEqual(data["articles"][0]["source"], "Herniarchiv.cz")

    def test_validation_and_open_errors(self) -> None:
        self.assertEqual(self._discover("unknown").status_code, 422)
        self.assertEqual(self._discover("   ").status_code, 422)
        self.assertEqual(self.client.get("/api/discover").status_code, 422)

        no_articles = {}
        self._patch_topic("news", {}, no_articles)
        # Opening an article that cannot be fetched fails clearly and creates no text.
        failed = self.client.post(
            "/api/discover/open",
            json={"url": "https://www.forum24.cz/missing", "topic": "news"},
        )
        self.assertEqual(failed.status_code, 502)
        self.assertIn("Не удалось получить текст", failed.json()["detail"])
        self.assertEqual(
            self.client.post(
                "/api/discover/open", json={"url": "https://www.forum24.cz/a", "topic": "unknown"}
            ).status_code,
            422,
        )
        self.assertEqual(
            self.client.post(
                "/api/discover/open", json={"url": "ftp://bad", "topic": "news"}
            ).status_code,
            422,
        )
        with db.get_conn() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM texts").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM feed_cache WHERE key LIKE 'discover:seen'").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
