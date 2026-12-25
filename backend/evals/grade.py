"""Grading in code: pass or fail, a failure type and a reason. No LLM judges anything.

What is graded is what a user would see: the answer text, with the result table next to it.
If a lock replaced the text by the table, that counts as a failure ("lock rejection"), even
when the table is right.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from datamate.agent.graph import SCRIPTS
from datamate.agent.labels import normalise, position
from datamate.agent.numbers import LOSS_WORDS, Found, find_numbers

from .spec import AnyOf, AskBack, Check, Items, Label, Number, Pairs, Question, Refuse, Winner

WRONG_VALUE = {"filter": "wrong filter", "date logic": "date logic", "grouping": "wrong grouping",
               "ratio": "wrong ratio", "distinct count": "wrong count", "ranking": "wrong ranking",
               "total": "wrong total", "statistics": "wrong statistics"}

# "There is no second-highest state because the result contains only New York": the right name
# and number are in the text, but it denies the answer
DENIAL = re.compile(
    r"\bthere (?:is|was) no\b|\b(?:result|data|dataset|table|file)\b[^.]{0,30}"
    r"\b(?:contains? only|only (?:contains?|includes?|shows?|has)|does not (?:contain|include|show))\b|"
    r"\b(?:cannot|can't|could not) be (?:determined|calculated|answered|identified)\b|"
    r"संभव नहीं|उपलब्ध नहीं|সম্ভব নয়|উপলব্ধ নয়", re.I)


@dataclass(frozen=True)
class Grade:
    passed: bool
    type: str = ""       # failure type
    reason: str = "correct"


# --- numbers ---------------------------------------------------------------------------------

def same_value(got: Any, want: float, percent: bool = False) -> bool:
    """A computed value: exact for whole numbers, 0.01% (or rounding to 2 decimals) otherwise."""
    if isinstance(got, bool) or not isinstance(got, (int, float)):
        return False
    if isinstance(want, int):
        return got == want
    options = [got, got * 100] if percent else [got]
    return any(abs(g - want) <= max(0.0051, abs(want) * 1e-4) for g in options)


def says_value(n: Found, want: float, percent: bool, text: str) -> bool:
    """A number in the text: a correct rounding, at most 1% off, with the right sign."""
    if n.percent and not percent:
        return False
    if want < 0 and not n.negative and not any(w in text.lower() for w in LOSS_WORDS):
        return False
    if want > 0 and n.negative:
        return False
    stated, target = n.value * n.scale, abs(want)
    if isinstance(want, int):
        return stated == target
    error = abs(stated - target)
    return error <= 0.5 * 10 ** -n.decimals * n.scale + 1e-9 and (
        error <= 0.01 * target or n.decimals >= 2)


def in_text(text: str, want: float, percent: bool = False) -> bool:
    return any(says_value(n, want, percent, text) for n in find_numbers(text))


# --- names -----------------------------------------------------------------------------------

def spellings(label: Label) -> tuple[str, ...]:
    return (label,) if isinstance(label, str) else label


def main_name(label: Label) -> str:
    return spellings(label)[0]


def mentions(text: str, among: Sequence[Label]) -> list[str]:
    """Names from `among` in the order they first appear. Longer names are found first, so
    "West Virginia" is not also counted as "Virginia"."""
    text, found = normalise(text), {}
    options = [(s, main_name(label)) for label in among for s in spellings(label)]
    for spelling, name in sorted(options, key=lambda o: len(normalise(o[0])), reverse=True):
        size = len(normalise(spelling).strip())
        while (at := position(spelling, text)) >= 0:
            found[name] = min(at, found.get(name, at))
            text = text[:at + 1] + "\0" * size + text[at + 1 + size:]
    return sorted(found, key=found.get)


def rows_of(result: Any) -> list[list[Any]]:
    """The result as rows: table rows, or [key, value(s)] for dicts."""
    if isinstance(result, dict):
        if result.get("type") == "table":
            return result["rows"]
        out = []
        for k, v in result.items():
            if isinstance(v, dict) and v.get("type") != "table":
                out.append([k, *v.values()])
            out += rows_of(v) if isinstance(v, (dict, list)) else [[k, v]]
        return out
    if isinstance(result, list):
        return [v if isinstance(v, list) else [v] for v in result]
    return [[result]]


def names_in_row(row: list[Any], among: Sequence[Label]) -> list[str]:
    cells = {normalise(c) for c in row if isinstance(c, str)}
    return [main_name(x) for x in among if any(normalise(s) in cells for s in spellings(x))]


# --- one check ---------------------------------------------------------------------------------

def _number(c: Number, text: str, rows: list) -> str:
    if in_text(text, c.value, c.percent):
        return ""
    computed = any(same_value(v, c.value, c.percent) for r in rows for v in r)
    return f"expected {_show(c.value)}" + ("; it was computed but not stated" if computed else "")


def _winner(c: Winner, text: str, rows: list) -> str:
    want = main_name(c.label)
    said = mentions(text, c.among or (c.label,))
    if want not in said:
        return f"expected {want}, the answer names {said[:3] or 'nothing'}"
    if said[0] != want:
        return f"expected {want} first, the answer starts with {said[0]}"
    if c.value is not None and not in_text(text, c.value, True) and not any(
            same_value(v, c.value, True) for r in rows for v in r):
        return f"{want} is right, but its value {_show(c.value)} is nowhere"
    return ""


def _items(c: Items, text: str, rows: list) -> str:
    want = [main_name(x) for x in c.labels]
    said = mentions(text, c.among)
    table = list(dict.fromkeys(n for r in rows for n in names_in_row(r, c.among)))
    if extra := [n for n in said if n not in want]:
        return f"not expected: {extra[:5]}"
    if set(said) != set(want) and set(table) != set(want):
        return f"missing: {[n for n in want if n not in said][:5]}"
    if c.ordered:
        if said != [n for n in want if n in said]:
            return f"wrong order: {said}"
        if set(said) != set(want) and table != want:
            return f"wrong order in the table: {table}"
    for name, value in zip(want, c.values or (), strict=False):
        in_table = any(name in names_in_row(r, c.among) and
                       any(same_value(v, value, c.percent) for v in r) for r in rows)
        if not in_table and not in_text(text, value, c.percent):
            return f"wrong value for {name}, expected {_show(value)}"
    return ""


def _pairs(c: Pairs, text: str, rows: list) -> str:
    groups = tuple(g for g, _ in c.pairs)
    in_table = {g: {n for r in rows if g in names_in_row(r, groups) for n in names_in_row(r, c.among)}
                for g in groups}
    table_ok = all(in_table[g] == {n} for g, n in c.pairs)
    # "East: Phones; West: Chairs" -> the name closest after each group
    parts, spoken = normalise(text), {}
    at = sorted((position(g, parts), g) for g in groups if position(g, parts) >= 0)
    for i, (start, g) in enumerate(at):
        end = at[i + 1][0] if i + 1 < len(at) else len(parts)
        if named := mentions(parts[start:end], c.among):
            spoken[g] = named[0]
    if spoken == dict(c.pairs):
        return ""
    unsaid = [n for _, n in c.pairs if n not in mentions(text, c.among)]
    if table_ok and not unsaid:
        return ""
    wrong = [f"{g}: {n}" for g, n in c.pairs if spoken.get(g) != n]
    return f"expected {wrong}"


def _show(v: float) -> str:
    return f"{v:,}" if isinstance(v, int) else f"{v:,.2f}"


CHECKS = {Number: _number, Winner: _winner, Items: _items, Pairs: _pairs}


def first_problem(checks: Sequence[Check], text: str, result: Any) -> str:
    rows = rows_of(result)
    return next((p for c in checks if (p := CHECKS[type(c)](c, text, rows))), "")


def result_as_text(result: Any) -> str:
    """The result written out, to test it without the answer text."""
    return "\n".join(" ; ".join(str(v) for v in r) for r in rows_of(result))


# --- one question --------------------------------------------------------------------------------

def grade(q: Question, checks: Sequence[Check], out: dict) -> Grade:
    if any(isinstance(c, AnyOf) for c in checks):
        grades = [grade(q, option, out) for c in checks for option in c.options]
        return next((g for g in grades if g.passed), grades[0])
    outcome, text = out["outcome"], out["answer"]
    if any(isinstance(c, AskBack) for c in checks):
        return Grade(outcome == "clarify", "" if outcome == "clarify" else "did not ask back")
    if any(isinstance(c, Refuse) for c in checks):
        if outcome != "cannot_answer":
            return Grade(False, "missed refusal", f"the data can't answer this, but the outcome was '{outcome}'")
        checks = ()
    elif outcome == "cannot_answer":
        return Grade(False, "wrong refusal", f"said the data can't answer it: {text[:150]}")
    elif outcome == "clarify":
        return Grade(False, "needless question", f"asked back: {text[:150]}")
    elif outcome != "answered":
        last = out["attempts"][-1] if out["attempts"] else {"status": outcome, "error": text}
        return Grade(False, "code failed", f"{last['status']}: {last['error'][:150]}")
    elif out["answer_source"] == "code":
        state = first_problem(checks, result_as_text(out["result"]), out["result"])
        return Grade(False, "lock rejection", f"{out['number_check'][:200]} (the table is "
                     f"{'wrong too: ' + state if state else 'right'})")
    if q.lang in SCRIPTS and not SCRIPTS[q.lang].search(text):
        return Grade(False, "language", f"the answer is not in {q.lang}")
    problem = first_problem(checks, text, out["result"])
    if checks and (denial := DENIAL.search(text)):
        problem = f"the text denies that there is an answer: '{denial[0]}'"
    if not problem:
        return Grade(True)
    if "computed but not stated" in problem or not first_problem(
            checks, result_as_text(out["result"]), out["result"]):
        return Grade(False, "answer text", problem + " (the result was right)")
    return Grade(False, WRONG_VALUE.get(q.skill, q.skill), problem)
