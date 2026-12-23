"""The number lock: every number in an answer must come from executed output.

Allowed sources: the result the code produced (cells, dates and names in it, its row count)
and the user's own question. Everything else is reported, and the answer is rejected.
Handles rounding, %, thousand/million/lakh/crore, Hindi and Bengali digits, and the sign.

Known limit: a correct number next to the wrong label passes. The table is always shown
next to the answer for that reason.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Any

DIGITS = str.maketrans("०१२३४५६७८९০১২৩৪৫৬৭৮৯", "01234567890123456789")


def _nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s)


SCALES = {_nfc(k): v for k, v in {
    "thousand": 1e3, "million": 1e6, "billion": 1e9, "lakh": 1e5, "lakhs": 1e5, "crore": 1e7,
    "crores": 1e7, "k": 1e3, "K": 1e3, "M": 1e6, "bn": 1e9, "B": 1e9,
    "हज़ार": 1e3, "हजार": 1e3, "लाख": 1e5, "करोड़": 1e7, "मिलियन": 1e6,
    "হাজার": 1e3, "লাখ": 1e5, "লক্ষ": 1e5, "কোটি": 1e7, "মিলিয়ন": 1e6,
}.items()}
PERCENT = ["%", "percent", "per cent", "प्रतिशत", "फीसदी", "फ़ीसदी", "শতাংশ"]
# a positive number may describe a negative result only next to one of these
LOSS_WORDS = [_nfc(w) for w in (
    "loss", "lost", "lose", "negative", "declin", "decreas", "drop", "fell", "fall", "down",
    "lower", "less", "reduc", "shrank", "नुकसान", "नुक़सान", "घाटा", "घाटे", "हानि", "गिर", "कमी", "कम",
    "ঘাটা", "লোকসান", "ক্ষতি", "হ্রাস", "কম")]
NUMBER_WORDS = {_nfc(w): n for n, words in enumerate([
    "one एक এক", "two दो দুই দুটি", "three तीन তিন তিনটি", "four चार চার চারটি",
    "five पाँच पांच পাঁচ পাঁচটি", "six छह छः ছয়", "seven सात সাত", "eight आठ আট", "nine नौ নয়",
    "ten दस দশ", "eleven ग्यारह এগারো", "twelve बारह বারো"], start=1) for w in words.split()}

_units = "|".join(sorted(map(re.escape, [*SCALES, *map(_nfc, PERCENT)]), key=len, reverse=True))
NUMBER = re.compile(
    r"(?P<sign>(?<![\w.)])[-\u2212])?[$€£₹৳]?\s?(?P<num>\d[\d,]*(?:\.\d+)?)"
    rf"(?:\s?(?P<unit>{_units})(?![A-Za-z]))?")
LIST_MARK = re.compile(r"(?m)^\s*(\d{1,2})[.)]\s")


@dataclass(frozen=True)
class Found:
    text: str
    value: float
    decimals: int
    scale: float
    negative: bool
    percent: bool


def find_numbers(text: str) -> list[Found]:
    text = _nfc(text).translate(DIGITS)
    out = []
    for m in NUMBER.finditer(text):
        raw = m["num"].rstrip(",").replace(",", "")
        unit = m["unit"] or ""
        percent = unit in map(_nfc, PERCENT)
        out.append(Found(m[0].strip(), float(raw), len(raw.partition(".")[2]),
                         SCALES.get(unit, 1.0), bool(m["sign"]), percent))
    return out


def _collect(value: Any, numbers: set[float], names: set[str]) -> None:
    """Numbers and strings in a sandbox result (plain JSON)."""
    if isinstance(value, bool) or value is None:
        return
    if isinstance(value, (int, float)):
        numbers.add(float(value))
    elif isinstance(value, str):
        names.add(value)
    elif isinstance(value, dict):
        if value.get("type") == "table":
            numbers.add(float(value["total_rows"]))
            names.update(value["columns"])
            _collect(value["rows"], numbers, names)
        else:
            for k, v in value.items():
                names.add(str(k))
                _collect(v, numbers, names)
    elif isinstance(value, list):
        for v in value:
            _collect(v, numbers, names)


def _matches(n: Found, value: float) -> bool:
    """Is `n` a rounded form of `value`?"""
    tolerance = 0.5 * 10 ** -n.decimals + 1e-9
    candidates = [value / n.scale] + ([value * 100] if n.percent else [])
    return any(abs(abs(c) - n.value) <= tolerance for c in candidates)


def unsupported_numbers(answer: str, result: Any, question: str) -> list[str]:
    """Numbers in `answer` that come from neither the result nor the question."""
    numbers: set[float] = set()
    names: set[str] = set()
    _collect(result, numbers, names)

    text = _nfc(answer).translate(DIGITS)
    rows = result.get("total_rows", 0) if isinstance(result, dict) else 0
    text = LIST_MARK.sub(lambda m: " " if int(m[1]) <= max(rows, 1) else m[0], text)
    # names from the data ("Canon 2200 Copier") are quoted, not calculated
    for name in sorted((s for s in names if len(s) >= 3 and re.search(r"[^\d.,\s-]", s)),
                       key=len, reverse=True):
        text = re.sub(re.escape(_nfc(name).translate(DIGITS)), " ", text, flags=re.I)

    # whole numbers inside names, dates and the question: 2017-10-01 supports 2017, 10 and 1
    pieces = {float(p) for s in names for p in re.findall(r"\d+", s.translate(DIGITS))}
    asked = {f.value * f.scale for f in find_numbers(question)}
    words = re.findall(r"[^\s.,!?।]+", _nfc(question).lower())
    asked |= {float(NUMBER_WORDS[w]) for w in words if w in NUMBER_WORDS}

    lowered = text.lower()
    loss_word = any(w in lowered for w in LOSS_WORDS)
    bad = []
    for n in find_numbers(text):
        if n.decimals == 0 and not n.negative and n.value * n.scale in pieces:
            continue
        if not n.negative and n.value * n.scale in asked:
            continue
        hits = [v for v in numbers if _matches(n, v)]
        if n.negative:
            hits = [v for v in hits if v < 0]
        elif not loss_word:
            hits = [v for v in hits if v >= 0]
        if not hits:
            bad.append(n.text)
    return list(dict.fromkeys(bad))
