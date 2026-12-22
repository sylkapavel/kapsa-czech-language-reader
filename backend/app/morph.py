"""Czech morphology via UDPipe 2 (model czech-pdt-ud-2.5) with Russian labels."""

from __future__ import annotations

import threading
from typing import Any

import ufal.udpipe as udpipe

from . import db

MODEL_PATH = db.BACKEND_DIR / "data" / "czech-pdt-ud-2.5-191206.udpipe"
ANALYSIS_VERSION = 1

POS_RU: dict[str, str] = {
    "ADJ": "прилагательное",
    "ADP": "предлог",
    "ADV": "наречие",
    "AUX": "вспомогательный глагол",
    "CCONJ": "сочинительный союз",
    "DET": "местоименное слово",
    "INTJ": "междометие",
    "NOUN": "существительное",
    "NUM": "числительное",
    "PART": "частица",
    "PRON": "местоимение",
    "PROPN": "имя собственное",
    "PUNCT": "знак препинания",
    "SCONJ": "подчинительный союз",
    "SYM": "символ",
    "VERB": "глагол",
    "X": "другое",
}

# Order of features in a word card.
FEATURE_ORDER = [
    "Case",
    "Number",
    "Gender",
    "Animacy",
    "Person",
    "Tense",
    "Aspect",
    "Mood",
    "Voice",
    "VerbForm",
    "Degree",
    "Polarity",
    "Poss",
]

# Features not listed here are ignored in the card (they add noise for a learner).
FEATURE_VALUES: dict[str, dict[str, str]] = {
    "Case": {
        "Nom": "именительный падеж",
        "Gen": "родительный падеж",
        "Dat": "дательный падеж",
        "Acc": "винительный падеж",
        "Voc": "звательный падеж",
        "Loc": "предложный падеж",
        "Ins": "творительный падеж",
    },
    "Number": {
        "Sing": "единственное число",
        "Plur": "множественное число",
    },
    "Gender": {
        "Masc": "мужской род",
        "Fem": "женский род",
        "Neut": "средний род",
    },
    "Animacy": {
        "Anim": "одушевлённое",
        "Inan": "неодушевлённое",
    },
    "Person": {
        "1": "1-е лицо",
        "2": "2-е лицо",
        "3": "3-е лицо",
    },
    "Tense": {
        "Pres": "настоящее время",
        "Past": "прошедшее время",
        "Fut": "будущее время",
    },
    "Aspect": {
        "Imp": "несовершенный вид",
        "Perf": "совершенный вид",
    },
    "Mood": {
        "Ind": "изъявительное наклонение",
        "Imp": "повелительное наклонение",
        "Cnd": "условное наклонение",
    },
    "Voice": {
        "Act": "действительный залог",
        "Pass": "страдательный залог",
    },
    "VerbForm": {
        "Fin": "личная форма",
        "Inf": "инфинитив",
        "Part": "причастие",
        "Conv": "деепричастие",
    },
    "Degree": {
        "Pos": "положительная степень",
        "Cmp": "сравнительная степень",
        "Sup": "превосходная степень",
    },
    "Polarity": {
        "Pos": "утвердительная форма",
        "Neg": "отрицание",
    },
    "Poss": {
        "Yes": "притяжательное",
    },
}

# Default (unmarked) values are skipped to keep the card short.
DEFAULT_VALUES: dict[str, set[str]] = {
    "Polarity": {"Pos"},
    "Degree": {"Pos"},
}

# The PDT model leaves Aspect empty for many frequent verbs; fill it from a small list.
ASPECT_FALLBACK: dict[str, str] = {
    "být": "Imp", "mít": "Imp", "chtít": "Imp", "jít": "Imp", "jet": "Imp",
    "muset": "Imp", "vědět": "Imp", "vidět": "Imp", "slyšet": "Imp", "dát": "Perf",
    "vzít": "Perf", "brát": "Imp", "jíst": "Imp", "pít": "Imp", "spát": "Imp",
    "sedět": "Imp", "ležet": "Imp", "žít": "Imp", "přijít": "Perf", "odejít": "Perf",
    "odjít": "Perf", "najít": "Perf", "začít": "Perf", "myslet": "Imp", "ptát": "Imp",
    "moci": "Imp", "hrát": "Imp", "číst": "Imp", "psát": "Imp", "napsat": "Perf",
    "platit": "Imp", "bydlet": "Imp", "smát": "Imp", "běžet": "Imp", "nést": "Imp",
    "vést": "Imp", "otevřít": "Perf", "zavřít": "Perf", "stát": "Imp", "začínat": "Imp",
    "končit": "Imp", "skončit": "Perf", "učit": "Imp", "naučit": "Perf", "koupit": "Perf",
    "kupovat": "Imp", "dávat": "Imp", "říkat": "Imp", "říct": "Perf", "říci": "Perf",
}


class MorphError(RuntimeError):
    """Raised when the UDPipe model is missing or cannot be used."""


_model: Any = None
_lock = threading.Lock()
_analyze_lock = threading.Lock()


def get_model() -> Any:
    global _model
    if _model is None:
        with _lock:
            if _model is None:
                if not MODEL_PATH.is_file():
                    raise MorphError(f"Не найдена модель UDPipe: {MODEL_PATH}")
                loaded = udpipe.Model.load(str(MODEL_PATH))
                if loaded is None:
                    raise MorphError(f"Не удалось загрузить модель UDPipe: {MODEL_PATH}")
                _model = loaded
    return _model


def parse_feats(raw: str) -> dict[str, str]:
    feats: dict[str, str] = {}
    for part in raw.split("|"):
        if "=" in part:
            key, value = part.split("=", 1)
            feats[key] = value
    return feats


def feat_labels(feats: dict[str, str]) -> list[str]:
    """Turn UD features into Russian labels in a stable, human-friendly order."""
    labels: list[str] = []
    for key in FEATURE_ORDER:
        value = feats.get(key)
        if not value:
            continue
        if value in DEFAULT_VALUES.get(key, set()):
            continue
        if key == "Animacy" and not feats.get("Gender", "").startswith("Masc"):
            continue
        mapping = FEATURE_VALUES.get(key, {})
        parts = [mapping.get(part, part) for part in value.split(",")]
        if parts:
            labels.append(" / ".join(parts))
    return labels


def _label_token(form: str, lemma: str, upos: str, raw_feats: str) -> tuple[dict[str, str], list[str]]:
    feats = parse_feats(raw_feats)
    if upos == "VERB" and "Aspect" not in feats:
        aspect = ASPECT_FALLBACK.get(lemma.lower())
        if aspect:
            feats["Aspect"] = aspect
    return feats, feat_labels(feats)


def _is_word(form: str) -> bool:
    return any(ch.isalpha() for ch in form)


def analyze_text(text: str) -> dict[str, Any]:
    """Tokenize and tag Czech text; return paragraphs of tokens for the reader."""
    model = get_model()
    normalized = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not normalized:
        return {"version": ANALYSIS_VERSION, "paragraphs": [], "word_count": 0, "token_count": 0}

    paragraphs: list[list[dict[str, Any]]] = []
    word_count = 0
    token_index = 0

    with _analyze_lock:
        tokenizer = model.newTokenizer(udpipe.Model.DEFAULT)
        tokenizer.setText(normalized)
        sentence = udpipe.Sentence()
        while tokenizer.nextSentence(sentence):
            model.tag(sentence, udpipe.Model.DEFAULT)
            if sentence.getNewPar() or not paragraphs:
                paragraphs.append([])
            paragraph = paragraphs[-1]
            for word in sentence.words[1:]:
                form = word.form
                upos = word.upostag
                lemma = word.lemma or form
                feats, labels = _label_token(form, lemma, upos, word.feats)
                is_word = _is_word(form)
                if is_word:
                    word_count += 1
                token: dict[str, Any] = {
                    "i": token_index,
                    "form": form,
                    "lemma": lemma,
                    "upos": upos,
                    "pos_ru": POS_RU.get(upos, upos),
                    "feats": feats,
                    "labels": labels,
                    "word": is_word,
                    "space": word.getSpacesAfter() != "",
                }
                paragraph.append(token)
                token_index += 1

    return {
        "version": ANALYSIS_VERSION,
        "paragraphs": paragraphs,
        "word_count": word_count,
        "token_count": token_index,
    }
