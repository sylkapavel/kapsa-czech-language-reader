"""Topic -> RSS feed config for «Что почитать».

Checked from this machine on 2026-12-22. Many Czech news sites (ČT24, iRozhlas,
Seznam Zprávy, Novinky, Aktuálně, iDNES article pages behind consent) were
unreachable or unusable here, so working alternatives with direct article links
are configured instead. Keep this file as the only place to change feeds/topics.
"""

from __future__ import annotations

FEED_TTL_MINUTES = 45
ARTICLE_TTL_HOURS = 6
MIN_ARTICLE_CHARS = 300

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0 Safari/537.36 Kapsa/1.0.1"
)

DISCOVER_TOPICS: dict[str, dict[str, object]] = {
    "news": {
        "label": "Новости",
        "feeds": [
            {"name": "Forum24", "url": "https://www.forum24.cz/feed"},
            {"name": "Ahaonline.cz", "url": "https://www.ahaonline.cz/rss"},
            {"name": "Super.cz", "url": "https://www.super.cz/rss"},
        ],
    },
    "culture": {
        "label": "Культура",
        "feeds": [
            {"name": "Kultura21", "url": "https://kultura21.cz/feed/"},
            {"name": "Vltava", "url": "https://vltava.rozhlas.cz/rss.xml"},
            {"name": "Wave", "url": "https://wave.rozhlas.cz/rss.xml"},
            {"name": "Plus", "url": "https://plus.rozhlas.cz/rss.xml"},
            {"name": "Proglas", "url": "https://www.proglas.cz/?rss=1"},
        ],
    },
    "science": {
        "label": "Наука и техника",
        "feeds": [
            {"name": "Root.cz", "url": "https://www.root.cz/rss/clanky/"},
            {"name": "Lupa.cz", "url": "https://www.lupa.cz/rss/clanky/"},
            {"name": "CNews.cz", "url": "https://www.cnews.cz/rss/clanky/"},
            {"name": "Diit.cz", "url": "https://diit.cz/rss"},
        ],
    },
    "sport": {
        "label": "Спорт",
        "feeds": [
            {"name": "Sport.cz", "url": "https://www.sport.cz/rss"},
            {"name": "Sportrevue", "url": "https://sportrevue.isport.blesk.cz/rss"},
            {"name": "7sport.cz", "url": "https://7sport.cz/feed/"},
        ],
    },
    "economy": {
        "label": "Экономика",
        "feeds": [
            {"name": "E15", "url": "https://www.e15.cz/rss"},
            {"name": "Finance.cz", "url": "https://www.finance.cz/rss/clanky/"},
            {"name": "Měšec.cz", "url": "https://www.mesec.cz/rss/clanky/"},
            {"name": "Podnikatel.cz", "url": "https://www.podnikatel.cz/rss/clanky/"},
            {"name": "Kurzy.cz", "url": "https://www.kurzy.cz/zpravy/util/forext.dat?type=rss"},
        ],
    },
    "games": {
        "label": "Компьютерные игры",
        "feeds": [
            {"name": "CNews Hry", "url": "https://www.cnews.cz/rss/clanky/r/hry/"},
            {"name": "Gamesmag.cz", "url": "https://gamesmag.cz/feed/"},
            {"name": "Gamepark.cz", "url": "https://www.gamepark.cz/feed/"},
            {"name": "Herniarchiv.cz", "url": "https://herniarchiv.cz/feed.xml"},
        ],
    },
}
