"""Local progress statistics for «Прогресс» (summary, heatmap, comprehension, vocabulary, history)."""

from __future__ import annotations

import json
from collections import Counter
from datetime import date, timedelta
from typing import Any

from . import db

# A study day is a day with at least one of these events (text_opened/pocket_reopen do not count).
STUDY_EVENT_TYPES = (
    "word_lookup",
    "phrase_translate",
    "pocket_add",
    "pocket_known",
    "text_finished",
)
HEATMAP_WEEKS = 12
RECENT_FINISHED_LIMIT = 10
HISTORY_LIMIT = 20
STICKY_MIN_LOOKUPS = 3
STICKY_LIMIT = 12


def _day_str(day: date) -> str:
    return day.isoformat()


def _parse_day(value: Any) -> date | None:
    try:
        return date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        return None


def _event_kind(meta: Any) -> str | None:
    try:
        data = json.loads(meta or "{}")
    except (TypeError, ValueError):
        return None
    if isinstance(data, dict):
        value = data.get("kind")
        return str(value) if value is not None else None
    return None


def text_comprehension(conn: Any, text_id: int, analysis: dict[str, Any]) -> tuple[float | None, int | None]:
    """Comprehension of a finished text under the current rule.

    Familiar words = lemmas in the pocket (any status) + every word that was NOT looked up in this
    text. Unfamiliar words = looked-up lemmas of this text that are not in the pocket.
    """
    tokens = [
        token
        for paragraph in analysis.get("paragraphs", [])
        for token in paragraph
        if token.get("word")
    ]
    if not tokens:
        return None, None
    pocket = {
        str(row["lemma"]).strip().casefold()
        for row in conn.execute(
            "SELECT lemma FROM pocket_items WHERE lemma IS NOT NULL AND lemma <> ''"
        ).fetchall()
        if str(row["lemma"]).strip()
    }
    looked_up = {
        str(row["lemma"]).strip().casefold()
        for row in conn.execute(
            "SELECT DISTINCT lemma FROM events WHERE text_id = ? AND type = 'word_lookup' "
            "AND lemma IS NOT NULL AND lemma <> ''",
            (text_id,),
        ).fetchall()
        if str(row["lemma"]).strip()
    }
    unknown = 0
    for token in tokens:
        lemma = str(token.get("lemma") or token.get("form") or "").strip().casefold()
        if lemma and lemma in looked_up and lemma not in pocket:
            unknown += 1
    comprehension = round((len(tokens) - unknown) / len(tokens), 4)
    return comprehension, unknown


def _study_days(conn: Any) -> set[date]:
    placeholders = ",".join("?" for _ in STUDY_EVENT_TYPES)
    rows = conn.execute(
        f"SELECT DISTINCT day FROM events WHERE type IN ({placeholders})", STUDY_EVENT_TYPES
    ).fetchall()
    days: set[date] = set()
    for row in rows:
        parsed = _parse_day(row["day"])
        if parsed is not None:
            days.add(parsed)
    return days


def _streaks(days: set[date], today: date) -> tuple[int, int]:
    """Current streak (today or yesterday as its last day) and the longest streak ever."""
    current = 0
    cursor = today if today in days else today - timedelta(days=1)
    while cursor in days:
        current += 1
        cursor -= timedelta(days=1)

    best = 0
    run = 0
    previous: date | None = None
    for day in sorted(days):
        if previous is not None and day - previous == timedelta(days=1):
            run += 1
        else:
            run = 1
        if run > best:
            best = run
        previous = day
    return current, best


def _summary(
    conn: Any, today: date, study_days: set[date], current_streak: int, best_streak: int
) -> dict[str, int]:
    finished_total = conn.execute(
        "SELECT COUNT(*) FROM texts WHERE status = 'finished'"
    ).fetchone()[0]
    week_start = _day_str(today - timedelta(days=6))
    finished_week = conn.execute(
        "SELECT COUNT(*) FROM texts WHERE status = 'finished' AND finished_at IS NOT NULL "
        "AND substr(finished_at, 1, 10) >= ? AND substr(finished_at, 1, 10) <= ?",
        (week_start, _day_str(today)),
    ).fetchone()[0]
    pocket_words = conn.execute(
        "SELECT COUNT(*) FROM pocket_items WHERE kind = 'word'"
    ).fetchone()[0]
    pocket_known = conn.execute(
        "SELECT COUNT(*) FROM pocket_items WHERE kind = 'word' AND status = 'known'"
    ).fetchone()[0]
    looked_up_rows = conn.execute(
        "SELECT DISTINCT lemma FROM events WHERE type = 'word_lookup' "
        "AND lemma IS NOT NULL AND lemma <> ''"
    ).fetchall()
    looked_up = {str(row["lemma"]).strip().casefold() for row in looked_up_rows if str(row["lemma"]).strip()}
    return {
        "texts_finished_total": int(finished_total),
        "texts_finished_week": int(finished_week),
        "pocket_words": int(pocket_words),
        "pocket_known": int(pocket_known),
        "unique_words_looked_up": len(looked_up),
        "streak_days": current_streak,
        "best_streak_days": best_streak,
        "study_days_total": len(study_days),
    }


def _activity(conn: Any, today: date) -> dict[str, Any]:
    current_monday = today - timedelta(days=today.weekday())
    start = current_monday - timedelta(weeks=HEATMAP_WEEKS - 1)
    end = current_monday + timedelta(days=6)
    placeholders = ",".join("?" for _ in STUDY_EVENT_TYPES)
    rows = conn.execute(
        f"SELECT day, COUNT(*) AS cnt FROM events WHERE type IN ({placeholders}) "
        "AND day >= ? AND day <= ? GROUP BY day",
        (*STUDY_EVENT_TYPES, _day_str(start), _day_str(today)),
    ).fetchall()
    counts = {str(row["day"]): int(row["cnt"]) for row in rows}
    days: list[dict[str, Any]] = []
    cursor = start
    while cursor <= end:
        key = _day_str(cursor)
        days.append({"date": key, "count": counts.get(key, 0) if cursor <= today else 0})
        cursor += timedelta(days=1)
    return {
        "start": _day_str(start),
        "end": _day_str(end),
        "today": _day_str(today),
        "days": days,
    }


def _comprehension(conn: Any) -> dict[str, Any]:
    rows = conn.execute(
        "SELECT comprehension FROM texts WHERE status = 'finished' AND comprehension IS NOT NULL "
        "ORDER BY finished_at DESC, id DESC LIMIT ?",
        (RECENT_FINISHED_LIMIT,),
    ).fetchall()
    if not rows:
        return {"average_percent": None, "texts_count": 0}
    values = [float(row["comprehension"]) for row in rows]
    average = round(sum(values) / len(values) * 100, 1)
    return {"average_percent": average, "texts_count": len(values)}


def _vocabulary(conn: Any, today: date) -> dict[str, Any]:
    rows = conn.execute(
        "SELECT type, lemma, meta, day FROM events "
        "WHERE type IN ('pocket_add', 'pocket_known') AND lemma IS NOT NULL AND lemma <> '' "
        "ORDER BY day, id"
    ).fetchall()
    added_first: dict[str, date] = {}
    known_first: dict[str, date] = {}
    for row in rows:
        lemma = str(row["lemma"]).strip().casefold()
        day = _parse_day(row["day"])
        if not lemma or day is None:
            continue
        if row["type"] == "pocket_add":
            kind = _event_kind(row["meta"])
            if kind and kind != "word":
                continue
            added_first.setdefault(lemma, day)
        else:
            known_first.setdefault(lemma, day)

    if not added_first and not known_first:
        return {"series": [], "total_added": 0, "total_known_ever": 0}

    start = min(list(added_first.values()) + list(known_first.values()))
    if start > today:
        start = today
    added_by_day = Counter(added_first.values())
    known_by_day = Counter(known_first.values())
    added_total = 0
    known_total = 0
    series: list[dict[str, Any]] = []
    cursor = start
    while cursor <= today:
        added_total += added_by_day.get(cursor, 0)
        known_total += known_by_day.get(cursor, 0)
        series.append({"date": _day_str(cursor), "added": added_total, "known": known_total})
        cursor += timedelta(days=1)
    return {
        "series": series,
        "total_added": len(added_first),
        "total_known_ever": len(known_first),
    }


def _history(conn: Any) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT id, title, source, status, finished_at, comprehension, word_count, unknown_count, added_at "
        "FROM texts WHERE status = 'finished' ORDER BY finished_at DESC, id DESC LIMIT ?",
        (HISTORY_LIMIT,),
    ).fetchall()
    return [dict(row) for row in rows]


def _sticky_words(conn: Any) -> list[dict[str, Any]]:
    pocket_lemmas = {
        str(row["lemma"]).strip().casefold()
        for row in conn.execute(
            "SELECT DISTINCT lemma FROM pocket_items WHERE lemma IS NOT NULL AND lemma <> ''"
        ).fetchall()
        if str(row["lemma"]).strip()
    }
    added_lemmas: set[str] = set()
    for row in conn.execute(
        "SELECT lemma, meta FROM events WHERE type = 'pocket_add' AND lemma IS NOT NULL AND lemma <> ''"
    ).fetchall():
        kind = _event_kind(row["meta"])
        if kind and kind != "word":
            continue
        added_lemmas.add(str(row["lemma"]).strip().casefold())

    rows = conn.execute(
        "SELECT lemma, COUNT(*) AS lookups, MAX(day) AS last_day FROM events "
        "WHERE type = 'word_lookup' AND lemma IS NOT NULL AND lemma <> '' "
        "GROUP BY lemma HAVING COUNT(*) >= ? ORDER BY lookups DESC, last_day DESC, lemma ASC",
        (STICKY_MIN_LOOKUPS,),
    ).fetchall()
    sticky: list[dict[str, Any]] = []
    for row in rows:
        lemma = str(row["lemma"])
        key = lemma.strip().casefold()
        if not key or key in pocket_lemmas or key in added_lemmas:
            continue
        sticky.append({"lemma": lemma, "lookups": int(row["lookups"]), "last_day": str(row["last_day"])})
        if len(sticky) >= STICKY_LIMIT:
            break
    return sticky


def build_progress() -> dict[str, Any]:
    today = date.today()
    with db.get_conn() as conn:
        study_days = _study_days(conn)
        current_streak, best_streak = _streaks(study_days, today)
        return {
            "summary": _summary(conn, today, study_days, current_streak, best_streak),
            "activity": _activity(conn, today),
            "comprehension": _comprehension(conn),
            "vocabulary": _vocabulary(conn, today),
            "history": _history(conn),
            "sticky_words": _sticky_words(conn),
        }
