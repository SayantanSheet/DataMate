"""Two more checks on the answer text, next to the number lock.

Label check: the names that answer the question (the winner, or the first N if N were asked
for) must be in the text. It can't know which name belongs to which number.
Wording: a negative change is a fall ("grew -0.22%" -> "fell 0.22%") and a negative profit is a
loss ("profit fell to -5" -> "profit came to a loss of 5").
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from ..data.profiler import HIDDEN
from .numbers import DIGITS, NUMBER_WORDS

MAX_LIST = 10          # a plain list of up to 10 names must be repeated completely
_ID_NAME = re.compile(r"(^|[\s_-])(id|ids|code|number|no|zip|postal|sku)($|[\s_-])", re.I)
_NOTE_NAME = re.compile(r"note|assumption|measure|metric|unit|comment|description|period|reason", re.I)
_DATE = re.compile(r"\d{4}([-/ ]?(Q[1-4]|\d\d?).*)?|(\d{4}[-/ ]?)?Q[1-4]([-/ ]?\d{4})?|[\d\s.,:%/-]+|"
                   r"((jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*[\s,-]*\d{0,4})|"
                   r"(mon|tues?|wed(nes)?|thu(rs)?|fri|sat(ur)?|sun)(day)?", re.I)
# "the last 3 months" is a period, not a number of names
_ASKED = re.compile(
    r"(?<![\w.,-])(\d{1,2})(?![\d.,%-])(?!\s*(?:day|week|month|quarter|year|hour|दिन|हफ़?्त|महीन|माह|"
    r"तिमाही|साल|वर्ष|দিন|সপ্তাহ|মাস|ত্রৈমাসিক|বছর|%|percent))", re.I)


_INDIC = r"\u0900-\u0963\u0966-\u097f\u0980-\u09ff"     # with vowel signs, which \w leaves out


def normalise(text: str) -> str:
    """Lower-case words separated by single spaces, with a space at both ends."""
    text = unicodedata.normalize("NFKC", text).translate(DIGITS).casefold()
    text = unicodedata.normalize("NFD", text)
    text = re.sub(r"[\u0300-\u036f\u093c\u09bc\u200c\u200d]", "", text)      # accents, nukta, joiners
    # a Hindi/Bengali ending glued to a Latin name is a separate word
    return " " + " ".join(re.findall(rf"[{_INDIC}]+|[^\W{_INDIC}]+", text)) + " "


def position(label: str, normal_text: str) -> int:
    """Where the name starts in normalised text, or -1. Whole words only, but a Hindi or
    Bengali name may carry an ending."""
    needle = normalise(label).rstrip()
    if not needle:
        return -1
    end = "" if re.search(f"[{_INDIC}]$", needle) else " "
    return normal_text.find(needle + end)


def mentioned(label: str, text: str) -> bool:
    return not normalise(label).strip() or position(label, normalise(text)) >= 0


def _is_name(value: Any) -> bool:
    return (isinstance(value, str) and 1 < len(value.strip()) <= 200 and "\n" not in value
            and HIDDEN not in value and not _DATE.fullmatch(value.strip()))


def asked_count(question: str) -> int:
    """How many names the question asks for: "top 5 states" -> 5, otherwise 1."""
    text = unicodedata.normalize("NFC", question).translate(DIGITS).lower()
    text = re.sub(r"[^\s.,!?।-]+", lambda m: str(NUMBER_WORDS[m[0]])
                  if NUMBER_WORDS.get(m[0], 1) > 1 else m[0], text)
    found = [int(n) for n in _ASKED.findall(text) if 1 < int(n) <= MAX_LIST]
    return found[0] if found else 1


def _table_labels(table: dict, question: str) -> list[list[str]]:
    """Groups of names: at least one group must be completely in the answer."""
    columns, rows = table["columns"], table["rows"]
    if not rows:
        return []
    text_cols = []
    for j, name in enumerate(columns):
        values = [r[j] for r in rows]
        if _ID_NAME.search(name) or _NOTE_NAME.search(name) or not any(map(_is_name, values)):
            continue
        if len(rows) > 1 and len({str(v) for v in values}) == 1:
            continue          # the same in every row: it answers nothing
        text_cols.append(j)
    if not text_cols:
        return []

    def names(row: list) -> list[str]:
        return [row[j] for j in text_cols if _is_name(row[j]) and not mentioned(row[j], question)]

    def measure(j: int) -> list[float] | None:
        v = [r[j] for r in rows]
        if not all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v):
            return None
        steps = {b - a for a, b in zip(v, v[1:], strict=False)}
        return None if len(v) > 1 and steps == {1} else v     # 1, 2, 3...: a rank or a month

    measures = [m for m in map(measure, range(len(columns))) if m]
    if len(rows) == 1:
        return [names(rows[0])]
    if not measures:
        return [[n for r in rows for n in names(r)]] if len(rows) <= MAX_LIST else []
    keys = [str(r[text_cols[0]]) for r in rows]
    by_value = any(v in (sorted(v), sorted(v, reverse=True)) for v in measures)
    if by_value and keys != sorted(keys):
        count = min(asked_count(question), len(rows))
        return [[n for r in rows[:count] for n in names(r)]]
    # not sorted by a value: the winner is a row with the highest or lowest value
    ends = {v.index(pick(v)) for v in measures for pick in (max, min)}
    return [names(rows[i]) for i in sorted(ends)]


def key_labels(result: Any, question: str) -> list[list[str]]:
    """Requirements for the text; each is a list of options of which one must be complete."""
    if _is_name(result):
        return [[result]]
    if isinstance(result, list):
        found = [v for v in result if _is_name(v)]
        return [found] if 0 < len(found) <= MAX_LIST else []
    if not isinstance(result, dict):
        return []
    if result.get("type") == "table":
        return _table_labels(result, question)
    direct = [v for k, v in result.items() if _is_name(v) and not _NOTE_NAME.search(k)
              and not _ID_NAME.search(k) and not mentioned(v, question)]
    return [direct] if direct else []


def missing_labels(answer: str, result: Any, question: str) -> list[str]:
    """Names that must be in the answer but aren't. [] means the check passed."""
    options = key_labels(result, question)
    missing = [[n for n in dict.fromkeys(names) if not mentioned(n, answer)] for names in options]
    return min(missing, key=len) if missing and all(missing) else []


# --- wording of negative changes and totals -----------------------------------------------------
# Only words and minus signs are changed here. fix_wording compares the digits before and after,
# and gives the text back untouched if they differ.

_NUM = r"[$€£₹৳]?\d[\d,]*(?:\.\d+)?"
_MINUS = rf"[-\u2212]\s?(?={_NUM})"
_FALL_OF = r"(?:an?\s+)?(?:fall|drop|decrease|decline|reduction)\s+of\s+[-\u2212]?\s?"
_VERBS = {"grew": "fell", "grow": "fall", "grows": "falls", "grown": "fallen", "rose": "fell",
          "increased": "decreased", "increase": "decrease", "increases": "decreases",
          "gained": "lost", "climbed": "fell"}
_UP_NOUN = re.compile(rf"\b(?:an?\s+)?(?:growth|increase|rise|gain)\s+of\s+{_MINUS}", re.I)
_UP_EN = re.compile(rf"\b({'|'.join(_VERBS)})(\s+by|\s+of)?(\s+(?:about|around))?\s+(?:{_MINUS}|{_FALL_OF})",
                    re.I)
_DOWN_EN = re.compile(r"\b(fell|fall|fallen|dropped|drop|declined|decline|decreased|decrease|shrank)"
                      rf"(\s+by|\s+of)?\s+{_MINUS}", re.I)
# "grew in Central by a fall of 0.22%, in East by 17.93%, and in West by 33.42%"
_ITEM = rf"(?:in|for)\s+[^,;.\d\n]+?\s+by\s+(?:{_FALL_OF}|{_MINUS})?{_NUM}\s?%?"
_SEP = r",?\s+(?:and\s+)?"
_CHAIN = re.compile(rf"\b(grew|rose|increased)\s+({_ITEM}(?:{_SEP}{_ITEM})*)", re.I)
_CHAIN_PART = re.compile(rf"(?P<sep>{_SEP}|^)(?P<place>(?:in|for)\s+[^,;.\d\n]+?\s+by\s+)"
                         rf"(?P<fall>{_FALL_OF}|{_MINUS})?(?P<num>{_NUM}\s?%?)", re.I)

_UP_ANY = re.compile(r"\b(grew|grow|grown|growth|ris(e|es|en|ing)|rose|increas\w*|gain\w*|climb\w*)\b|"
                     r"बढ़|बढ|वृद्धि|বেড়|বাড়|বৃদ্ধি", re.I)
_CLAUSE = re.compile(r"[;।!?\n]|[.,](?!\d)|\b(?:and|while|but|whereas)\b|\s(?:और|जबकि|लेकिन|এবং|আর|কিন্তু)\s")

_SENTENCE = re.compile(r"(?<=[.;!?।])\s+|\n")
_FELL_TO = re.compile(r"\b(?:fell|dropped|declined|decreased|sank|went\s+down)\s+to\s+(?=[-\u2212]?\s?[$€£₹৳]?\d)",
                      re.I)
_NOT_PERCENT = rf"(?={_NUM}(?![\d.,]*\d)\s?(?!\s?(?:%|percent|per cent)))"
_PROFIT_OF = re.compile(rf"\bprofit\s+of\s+[-\u2212]\s?{_NOT_PERCENT}", re.I)
_PROFIT_IS = re.compile(rf"(\bprofits?\b(?:(?![,;]\s).)*?\b(?:is|was|are|were|to|at))\s+[-\u2212]\s?{_NOT_PERCENT}",
                        re.I)
_LOSS_MINUS = re.compile(rf"(\b(?:loss|losses|lost)\b(?:\s+(?:of|was|is|were|are|about|money))*\s+|"
                         rf"(?:घाटा|घाटे|नुकसान|नुक़सान|हानि|লোকসান|ক্ষতি)[^\d;।\n]{{0,30}}?\s){_MINUS}", re.I)
# a sentence about one of these is not about a total: -0.2 is then no "loss of 0.2"
_NOT_A_TOTAL = re.compile(r"\b(change\w*|differen\w*|growth|grew|correlat\w*|coefficient|slope|margins?|ratio|"
                          r"rate|share|varia\w*|gap|score|index|percent\w*|minimum|lower|higher|less|more)\b", re.I)
_OVER_TIME = re.compile(r"\b(chang\w*|grow\w*|grew|trend\w*|compar\w*|increas\w*|decreas\w*|declin\w*|fall|fell|"
                        r"drop\w*|over time|earlier|previous|since|from)\b", re.I)


def _verb(old: str, new: str) -> str:
    return new.capitalize() if old[0].isupper() else new


def _fix_chain(m: re.Match) -> str:
    """Each place gets the verb that fits it; a verb is written again when the direction turns."""
    parts, current, out = list(_CHAIN_PART.finditer(m[2])), "", ""
    if not any(p["fall"] for p in parts) or "".join(p[0] for p in parts) != m[2]:
        return m[0]
    for p in parts:
        verb = _VERBS[m[1].lower()] if p["fall"] else m[1].lower()
        out += p["sep"] + ("" if verb == current else verb + " ") + p["place"] + p["num"]
        current = verb
    return out[0].upper() + out[1:] if m[1][0].isupper() else out


def _over_time(sentence: str, question: str, result: Any) -> bool:
    """Is a change between two points in time being described?"""
    if _OVER_TIME.search(question) or re.search(r"\bfrom\s+[-\u2212]?[$€£₹৳]?\d", sentence, re.I):
        return True
    return len(set(re.findall(r"(?<!\d)(?:19|20)\d\d(?!\d)(?!\.\d)", f"{question} {_names(result)}"))) > 1


def _names(result: Any) -> str:
    """Column names, keys and text values, without the numbers."""
    if isinstance(result, dict):
        if result.get("type") == "table":
            return " ".join([*map(str, result["columns"]), *(_names(v) for r in result["rows"] for v in r)])
        return " ".join(f"{k} {_names(v)}" for k, v in result.items())
    if isinstance(result, list):
        return " ".join(map(_names, result))
    return result if isinstance(result, str) else ""


def _fix_total(sentence: str, question: str, result: Any) -> str:
    """"profit fell to -125.5" -> "profit came to a loss of 125.5"."""
    if not _over_time(sentence, question, result):
        sentence = _FELL_TO.sub("came to ", sentence)
    if not _NOT_A_TOTAL.search(sentence):
        sentence = _PROFIT_OF.sub("loss of ", sentence)
        sentence = _PROFIT_IS.sub(r"\1 a loss of ", sentence)
    return _LOSS_MINUS.sub(lambda m: m[1], sentence)


def fix_wording(answer: str, question: str = "", result: Any = None) -> str:
    """Negative changes read as a fall, negative profit totals as a loss. Digits never change."""
    text = _CHAIN.sub(_fix_chain, answer)
    text = _UP_NOUN.sub("a fall of ", text)
    text = _UP_EN.sub(lambda m: _verb(m[1], _VERBS[m[1].lower()]) + (m[2] or "") + (m[3] or "") + " ", text)
    text = _DOWN_EN.sub(lambda m: m[1] + (m[2] or "") + " ", text)
    pieces = re.split(rf"({_SENTENCE.pattern})", text)
    text = "".join(_fix_total(p, question, result) if i % 2 == 0 else p for i, p in enumerate(pieces))
    return text if re.findall(r"\d", text) == re.findall(r"\d", answer) else answer


# --- currency ----------------------------------------------------------------------------------

_SYMBOL = r"[$€£₹৳]"
_CURRENCY_WORD = r"(?:US\s?dollars?|dollars?|USD|euros?|EUR|rupees?|INR|डॉलर|रुपये|रुपए|रुपयों|ডলার|টাকা|রুপি)"


def drop_currency(answer: str, known: str) -> str:
    """Remove a currency the model made up: nothing in the file or the question (`known`) names one."""
    if re.search(rf"{_SYMBOL}|\b{_CURRENCY_WORD}|currency", known, re.I):
        return answer
    answer = re.sub(rf"{_SYMBOL}\s?(?=\d)", "", answer)
    return re.sub(rf"(?<=\d)\s?{_SYMBOL}|(?<=\d)\s{_CURRENCY_WORD}(?![^\W\d_])", "", answer, flags=re.I)


def bad_wording(answer: str) -> str:
    """A clause that calls a negative number growth, or ''."""
    for clause in _CLAUSE.split(unicodedata.normalize("NFC", answer)):
        if clause and _UP_ANY.search(clause) and (
                re.search(r"(?<![\w.)])" + _MINUS, clause)
                or re.search(rf"\bby\s+{_FALL_OF}", clause, re.I)):
            return clause.strip()
    return ""
