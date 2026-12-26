"""Lakh and crore next to big numbers, for Hindi and Bengali. Added by code after the number
lock has accepted the answer, so it is always the exact value, rounded to 2 decimals."""

from __future__ import annotations

import re
from typing import Any

from .numbers import DIGITS, NUMBER, _collect, _matches, find_numbers, nfc

UNITS = {"hi": ("लाख", nfc("करोड़")), "bn": ("লাখ", "কোটি")}
_LOCAL = {"hi": str.maketrans("0123456789", "०१२३४५६७८९"), "bn": str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")}


def in_lakh(value: float, language: str) -> str:
    """'22.97 लाख' for 2297200.86; '' for small numbers and other languages."""
    if language not in UNITS or abs(value) < 1e5:
        return ""
    lakh, crore = UNITS[language]
    big = round(abs(value) / 1e5, 2) >= 100
    return f"{value / (1e7 if big else 1e5):,.2f} {crore if big else lakh}"


def cell_text(v: object, language: str = "en") -> str:
    """A result value as people read it: 1,234.50, and lakh/crore for Hindi and Bengali."""
    if v is None:
        return "-"
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return str(v)
    lakh = in_lakh(v, language)
    return (f"{v:,.2f}" if isinstance(v, float) else str(v)) + (f" ({lakh})" if lakh else "")


def add_lakh(answer: str, result: Any, language: str) -> str:
    """"22,97,200.86" -> "22,97,200.86 (22.97 लाख)", for numbers of the result only."""
    if language not in UNITS:
        return answer
    numbers: set[float] = set()
    _collect(result, numbers, set())
    answer = nfc(answer)

    def note(m: re.Match) -> str:
        original = answer[m.start():m.end()]
        found = find_numbers(m[0])
        if m["unit"] or len(found) != 1 or re.match(rf"\s*[(]?[\d.,]*\s*({'|'.join(UNITS[language])})",
                                                     plain[m.end():]):
            return original
        n = found[0]
        text = in_lakh(-n.value if n.negative else n.value, language)
        if not text or not any(_matches(n, v) for v in numbers):
            return original
        local = original.translate(DIGITS) != original          # keep the digits the writer used
        return f"{original} ({text.translate(_LOCAL[language]) if local else text})"

    plain = answer.translate(DIGITS)      # same length: one digit for one digit
    out, last = [], 0
    for m in NUMBER.finditer(plain):
        out += [answer[last:m.start()], note(m)]
        last = m.end()
    return "".join(out) + answer[last:]
