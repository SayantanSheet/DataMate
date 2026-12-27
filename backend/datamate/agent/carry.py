"""Filters of the previous question stay in force in a follow-up. The prompt asks for it; this checks it.

For every filter of the previous code that is missing in the new code:
- the user removed it ("for all years"), or now groups by it: it stays out, and the answer says so;
- the question is a new topic: it stays out, and the answer says so;
- otherwise it is put back: a line `df = df[...]` in front of the new code.
What code can't repair (a value the user typed is not used, "top 3" got lost) goes back to the model once.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace

from .dates import date_limits
from .filters import CALCULATED, Filter, Reading, _calendar_list, read
from .labels import asked_count, mentioned
from .wording import (
    combines,
    is_follow_up,
    names_month,
    removes,
    removes_all,
    removes_limit,
    years_in,
)


@dataclass
class Carry:
    code: str
    restored: list[Filter] = field(default_factory=list)
    removed: list[Filter] = field(default_factory=list)      # on purpose
    lost: list[Filter] = field(default_factory=list)         # couldn't be put back
    new_topic: bool = False
    problems: list[str] = field(default_factory=list)        # for the model
    top: int = 0                                             # "top 3", also when carried over
    filters: list[Filter] = field(default_factory=list)      # what the code applies in the end


def _with_mentions(r: Reading, question: str, profile: dict) -> Reading:
    """Rows can also be picked by a label (totals.loc['West']). It counts if the user typed the value."""
    dates = [c["name"] for c in profile["columns"] if c["type"] == "date" and c["name"].casefold() in r.constants]
    known, extra = {(f.column, f.part) for f in r.filters}, []
    for c in profile["columns"]:
        name = c["name"]
        if c["type"] == "text" and name.casefold() in r.constants and (name, "value") not in known:
            hit = [v for v in c.get("values", {}) if v.casefold() in r.constants and mentioned(v, question)]
            if hit:
                extra.append(Filter(name, "value", frozenset(v.casefold() for v in hit),
                                    f"df[{name!r}].isin({hit!r})", True, frozenset(hit)))
    if dates and not any(f.column in dates and f.part in ("year", "date") for f in r.filters):
        if hit := r.years() & years_in(question):
            if len(hit) > 1:                # "from 2014 to 2017": the code lists the years in between too
                hit = {y for y in r.years() if min(hit) <= y <= max(hit)}
            extra.append(_calendar_list(dates[0], "year", sorted(map(int, hit)),
                                        f"df[{dates[0]!r}].dt.year.isin({sorted(map(int, hit))})"))
    # "west" in the code is shown as the file spells it
    spelled = {c["name"]: {v.casefold(): v for v in reversed(list(c.get("values", {})))} for c in profile["columns"]
               if c["type"] == "text"}
    own = [replace(f, values_shown=frozenset(spelled[f.column].get(v.casefold(), v) for v in f.values_shown))
           if f.column in spelled else f for f in r.filters]
    return replace(r, filters=[*own, *extra])


def filters_of(code: str, question: str, profile: dict) -> list[Filter]:
    types = {c["name"]: c["type"] for c in profile["columns"]}
    return _with_mentions(read(code, types, date_limits(profile)), question, profile).filters


def _is_applied(f: Filter, new: Reading, is_date: bool, values: list[str]) -> bool:
    """The new code still filters this column (with the old or a new value)."""
    same = [g for g in new.filters if g.column == f.column]
    if not is_date:
        return bool(same) or any(v.casefold() in new.constants for v in values)
    if any(g.part in (f.part, "date") for g in same) or f.part == "date" and same:
        return True
    return f.part in ("year", "date") and bool(new.years())


def _other_values(question: str, f: Filter, values: list[str]) -> list[str]:
    """Values of the same column that the user typed now: they replace the old one."""
    return [v for v in values if v.casefold() not in f.values and len(v) > 1 and mentioned(v, question)]


def carry(code: str, question: str, full_question: str, profile: dict, previous: dict) -> Carry:
    """`previous`: the last answered turn, {question, full_question, code, top}."""
    types = {c["name"]: c["type"] for c in profile["columns"]}
    values = {c["name"]: list(c.get("values", {})) for c in profile["columns"]}
    old = _with_mentions(read(previous["code"], types, date_limits(profile)), previous["full_question"], profile)
    new = _with_mentions(read(code, types, date_limits(profile)), full_question, profile)
    # "the best region" is worked out again by each program: there is no value to keep
    old = replace(old, filters=[f for f in old.filters if f.text != CALCULATED])
    out = Carry(code, filters=new.filters)
    own_top = asked_count(question)
    out.top = own_top if own_top > 1 else 0

    def dated(f: Filter) -> bool:
        return types.get(f.column) == "date"

    named = [f for f in old.filters if removes(question, f, list(types), dated(f))]
    everything = not named and removes_all(question)
    follow_up = bool(named) or everything or is_follow_up(question, full_question, old.filters)

    for f in old.filters:
        if _is_applied(f, new, dated(f), values[f.column] if f.column in values else []):
            if f in named and any(g.column == f.column and g.part == f.part and g.values == f.values
                                  for g in new.filters) and not years_in(question) & f.values:
                out.problems.append(f"The user asked to remove the filter '{f.label}', but the code still uses it.")
            continue
        grouped = (f.column, "year" if f.part == "date" else f.part) in new.groups - old.groups
        typed = _other_values(question, f, values.get(f.column, []))
        if f in named or everything or grouped:
            out.removed.append(f)
        elif not follow_up:
            out.new_topic = True
            out.removed.append(f)
        elif typed or f.part == "month" and names_month(question):
            what = ", ".join(typed) or "the months"
            out.problems.append(f"The question names {what}, but the code does not filter '{f.column}' by it.")
        elif f.source:
            out.restored.append(f)
        else:
            out.lost.append(f)
            out.problems.append(f"The filter of the previous question on '{f.column}' ({f.label}) is missing. "
                                "Keep it, the user did not remove it.")
    if follow_up:
        if everything and old.filters and not out.removed:
            out.problems.append("The user asked for the overall figure: remove the filters of the previous question.")
        if unused := years_in(question) - new.years():
            out.problems.append(f"The question names {', '.join(sorted(unused))}, but the code does not use it.")
        out.problems += _still_old(question, old, new)
        out.problems += _top(out, question, old, new, previous)
    if out.restored:
        out.code = restore(code, out.restored)
        # without the limits: "the latest date" of the rows that are left is not known here
        out.filters = [*out.restored, *_with_mentions(read(code, types), full_question, profile).filters]
    return out


def _still_old(question: str, old: Reading, new: Reading) -> list[str]:
    """"and in 2016?" means 2016 instead of 2017, not both."""
    problems = []
    for f in old.filters:
        for g in new.filters:
            if (f.column, f.part) == (g.column, g.part) and f.equal and g.equal and f.values < g.values \
                    and not combines(question) and not any(mentioned(v, question) for v in f.values_shown):
                problems.append(f"The question replaces '{f.label}': use only the new value of '{f.column}', not both.")
    return problems


def _top(out: Carry, question: str, old: Reading, new: Reading, previous: dict) -> list[str]:
    """The number of a "top 3" also stays, as long as the new question ranks something."""
    before = previous.get("top") or asked_count(previous["full_question"])
    if out.top or before < 2 or before not in old.limits or new.picks_one or not new.groups \
            or removes_limit(question):
        return []
    out.top = before
    if before in new.limits:
        return []
    return [f"The previous question asked for {before} items. Keep that number: the new code does not."]


def restore(code: str, filters: list[Filter]) -> str:
    condition = " & ".join(f"({f.source})" for f in filters)
    labels = " ".join("; ".join(f.label for f in filters).split())
    return f"df = df[{condition}].copy()  # kept from the previous question: {labels}\n{code}"


# --- one line for the answer ------------------------------------------------------------------------

_LINE = {
    "removed": {"en": "This covers {}.", "hi": "इसमें {} शामिल हैं।", "bn": "এতে {} ধরা হয়েছে।"},
    "new": {"en": "Read as a new question: the earlier filter on {} was not kept.",
            "hi": "इसे नया सवाल माना गया: {} का पिछला फ़िल्टर नहीं रखा गया।",
            "bn": "এটি নতুন প্রশ্ন হিসেবে ধরা হয়েছে: {}-এর আগের ফিল্টার রাখা হয়নি।"},
    "lost": {"en": "Please note: the earlier filter on {} is not applied here.",
             "hi": "ध्यान दें: {} का पिछला फ़िल्टर यहाँ लागू नहीं है।",
             "bn": "খেয়াল করুন: {}-এর আগের ফিল্টার এখানে প্রয়োগ হয়নি।"}}
_ALL_OF = {"year": {"en": "all years", "hi": "सभी साल", "bn": "সব বছর"},
           "month": {"en": "all months", "hi": "सभी महीने", "bn": "সব মাস"},
           "date": {"en": "all dates", "hi": "सभी तारीख़ें", "bn": "সব তারিখ"},
           "value": {"en": "every value of {}", "hi": "{} के सभी मान", "bn": "{}-এর সব মান"}}


def scope_line(removed: list[Filter], lost: list[Filter], new_topic: bool, language: str) -> str:
    """What the answer does not filter by any more. Written by code, without numbers or values."""
    out = []
    if removed and new_topic:
        out.append(_LINE["new"][language].format(", ".join(dict.fromkeys(f.column for f in removed))))
    elif removed:
        items = [_ALL_OF.get(f.part, _ALL_OF["value"])[language].format(f.column) for f in removed]
        out.append(_LINE["removed"][language].format(", ".join(dict.fromkeys(items))))
    if lost:
        out.append(_LINE["lost"][language].format(", ".join(dict.fromkeys(f.column for f in lost))))
    return "".join("\n" + x for x in out)
