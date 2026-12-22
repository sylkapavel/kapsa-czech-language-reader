"""Offline Czech -> Russian dictionary (FreeDict ces-rus, TEI P5)."""

from __future__ import annotations

import json
import sqlite3
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from . import db

NS = "{http://www.tei-c.org/ns/1.0}"
DICT_SOURCE = db.BACKEND_DIR / "data" / "freedict" / "ces-rus.tei"

# Russian translations in FreeDict carry stress marks (combining acute/grave).
STRESS_MARKS = ("\u0301", "\u0300")

POS_RU: dict[str, str] = {
    "n": "существительное",
    "adj": "прилагательное",
    "v": "глагол",
    "adv": "наречие",
    "idiom": "идиома",
    "setPhrase": "устойчивое выражение",
    "abbreviation": "сокращение",
    "conjunction": "союз",
    "proverb": "пословица",
    "interjection": "междометие",
    "particle": "частица",
}


def clean_text(raw: str) -> str:
    text = unicodedata.normalize("NFC", raw)
    for mark in STRESS_MARKS:
        text = text.replace(mark, "")
    return " ".join(text.split())


def normalize_key(raw: str) -> str:
    return clean_text(raw).lower()


def _translations_from_sense(sense: ET.Element) -> list[str]:
    """Russian translations directly attached to a sense element."""
    result: list[str] = []
    for cit in sense.findall(f"{NS}cit"):
        if cit.get("type") != "trans":
            continue
        for quote in cit.findall(f"{NS}quote"):
            value = clean_text("".join(quote.itertext()))
            if value and value not in result:
                result.append(value)
    return result


def _collect_senses(sense: ET.Element) -> list[list[str]]:
    """Top-level senses of an entry -> list of translation variants."""
    direct = _translations_from_sense(sense)
    if direct:
        return [direct]
    nested: list[list[str]] = []
    for sub in sense.findall(f"{NS}sense"):
        nested.extend(_collect_senses(sub))
    return nested


def parse_entries(root: ET.Element) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for entry in root.findall(f".//{NS}entry"):
        orth = entry.find(f"{NS}form/{NS}orth")
        if orth is None:
            continue
        headword = clean_text("".join(orth.itertext()))
        if not headword:
            continue
        pos_el = entry.find(f"{NS}gramGrp/{NS}pos")
        pos = clean_text(pos_el.text or "") if pos_el is not None else ""

        senses: list[list[str]] = []
        for sense in entry.findall(f"{NS}sense"):
            for variants in _collect_senses(sense):
                if variants and variants not in senses:
                    senses.append(variants)
        if not senses:
            continue
        entries.append(
            {
                "headword": headword,
                "headword_lower": normalize_key(headword),
                "pos": pos,
                "senses": senses,
            }
        )
    return entries


def parse_tei(path: Path) -> list[dict[str, Any]]:
    return parse_entries(ET.parse(path).getroot())


def parse_tei_xml(xml_text: str) -> list[dict[str, Any]]:
    """Same as parse_tei but from an XML string (used in tests)."""
    return parse_entries(ET.fromstring(xml_text))


def import_tei(conn: sqlite3.Connection, path: Path = DICT_SOURCE) -> int:
    """Replace the dictionary table contents with the FreeDict TEI source."""
    entries = parse_tei(path)
    conn.execute("DELETE FROM dictionary")
    conn.executemany(
        "INSERT INTO dictionary (headword, headword_lower, pos, senses_json) VALUES (?, ?, ?, ?)",
        [
            (item["headword"], item["headword_lower"], item["pos"], json.dumps(item["senses"], ensure_ascii=False))
            for item in entries
        ],
    )
    return len(entries)


def dictionary_count() -> int:
    with db.get_conn() as conn:
        return int(conn.execute("SELECT COUNT(*) FROM dictionary").fetchone()[0])


def ensure_imported() -> int:
    """Import the bundled dictionary once, when the table is empty."""
    if not DICT_SOURCE.is_file():
        return 0
    with db.get_conn() as conn:
        count = int(conn.execute("SELECT COUNT(*) FROM dictionary").fetchone()[0])
        if count:
            return count
        return import_tei(conn, DICT_SOURCE)


def _candidates(lemma: str) -> list[str]:
    base = normalize_key(lemma)
    if not base:
        return []
    candidates = [base]
    reflexive_suffix = next((suffix for suffix in (" se", " si") if base.endswith(suffix)), None)
    if reflexive_suffix:
        candidates.append(base[: -len(reflexive_suffix)])
    elif " " not in base:
        # FreeDict stores reflexive verbs as "dívat se", "bát se"...
        candidates.extend([f"{base} se", f"{base} si"])
    unique: list[str] = []
    for item in candidates:
        if item not in unique:
            unique.append(item)
    return unique


def lookup(lemma: str) -> dict[str, Any]:
    """Find dictionary entries for a lemma (with a reflexive-verb fallback)."""
    candidates = _candidates(lemma)
    with db.get_conn() as conn:
        for candidate in candidates:
            rows = conn.execute(
                "SELECT headword, pos, senses_json FROM dictionary WHERE headword_lower = ? ORDER BY id",
                (candidate,),
            ).fetchall()
            if rows:
                return {
                    "lemma": lemma,
                    "matched": candidate,
                    "found": True,
                    "entries": [
                        {
                            "headword": row["headword"],
                            "pos": row["pos"],
                            "pos_ru": POS_RU.get(row["pos"], row["pos"]),
                            "senses": json.loads(row["senses_json"]),
                        }
                        for row in rows
                    ],
                }
    return {"lemma": lemma, "matched": None, "found": False, "entries": []}
