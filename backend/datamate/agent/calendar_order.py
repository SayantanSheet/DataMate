"""Month, quarter and weekday names in calendar order. Sorted as text, "April" comes first and
a line over the year shows a trend that does not exist."""

from __future__ import annotations

import re
from typing import Any

_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
_MONTH = re.compile(r"(?:(\d{4})[ -])?(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|"
                    r"aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?(?:[ ,'-]+(\d{4}|\d{2}))?", re.I)
_QUARTER = re.compile(r"(?:(\d{4})[ -]?)?Q([1-4])(?:[ ,'-]*(\d{4}|\d{2}))?", re.I)
_DAY = re.compile(r"(mon|tue|wed|thu|fri|sat|sun)(?:day|sday|nesday|rsday|urday)?", re.I)


def calendar_key(value: Any) -> tuple[str, int, int] | None:
    """A sort key for "April", "Apr 2017", "Q2 2017" or "Friday"; None for anything else."""
    if not isinstance(value, str):
        return None
    text = value.strip()
    if m := _MONTH.fullmatch(text):
        return "month", int(m[1] or m[3] or 0), _MONTHS.index(m[2][:3].lower())
    if m := _QUARTER.fullmatch(text):
        return "quarter", int(m[1] or m[3] or 0), int(m[2])
    if m := _DAY.fullmatch(text):
        return "day", 0, _DAYS.index(m[1].lower())
    return None


def calendar_keys(values: list[Any]) -> list[tuple] | None:
    """Keys for a whole column, or None if it is not one kind of calendar name."""
    keys = [calendar_key(v) for v in values]
    return keys if keys and None not in keys and len({k[0] for k in keys}) == 1 else None


def in_calendar_order(result: Any) -> Any:
    """The result with its tables put in calendar order, but only where the rows are sorted by the
    name as text. A table sorted by a value ("best month first") stays as it is."""
    if not isinstance(result, dict):
        return result
    if result.get("type") != "table":
        return {k: in_calendar_order(v) for k, v in result.items()}
    rows = result["rows"]
    if len(rows) < 3 or result["total_rows"] > len(rows):
        return result
    for j in range(len(result["columns"])):
        names = [r[j] for r in rows]
        keys = calendar_keys(names)
        if keys and len(set(names)) == len(names) and names == sorted(names):
            order = sorted(range(len(rows)), key=keys.__getitem__)
            return {**result, "rows": [rows[i] for i in order]}
    return result
