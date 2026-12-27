"""Works out the dates in pandas code without running it: `df['Day'].max() - pd.DateOffset(months=2)`.

Only a short list of date operations is understood, on constants and on the first and last date of
the file (from the profile). Anything else gives None: no date is better than a wrong one.
"""

from __future__ import annotations

import ast
import calendar
import datetime as dt
import re
from typing import Any

import pandas as pd

Limits = dict[str, tuple[str, str]]          # date column -> its first and last date
_ISO = re.compile(r"\d{4}-\d\d-\d\d(?:[ T]\d\d:\d\d(?::[\d.]+)?)?")
_COARSE = re.compile(r"(\d{4})(?:-(\d\d)|-?Q([1-4]))?", re.I)
_OFFSETS = {"MonthEnd", "MonthBegin", "QuarterEnd", "QuarterBegin", "YearEnd", "YearBegin", "Day", "DateOffset"}
_SPANS = {"DateOffset": {"years", "months", "weeks", "days"}, "Timedelta": {"weeks", "days"},
          "timedelta": {"weeks", "days"}}
_REPLACE = {"year", "month", "day", "hour", "minute", "second", "microsecond"}


def date_limits(profile: dict) -> Limits:
    return {c["name"]: (str(c["min"]), str(c["max"])) for c in profile["columns"]
            if c["type"] == "date" and c.get("min") and c.get("max")}


def value_of(node: ast.AST, limits: Limits) -> Any:
    """A Timestamp, Period, offset or whole number, or None if it is not certain."""
    try:
        return _value(node, limits)
    except (ValueError, TypeError, OverflowError, AttributeError, KeyError):
        return None


def _value(n: ast.AST, limits: Limits) -> Any:
    if isinstance(n, ast.Constant):
        if isinstance(n.value, int) and not isinstance(n.value, bool):
            return n.value
        return pd.Timestamp(n.value) if isinstance(n.value, str) and _ISO.fullmatch(n.value) else None
    if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub):
        v = _value(n.operand, limits)
        return -v if isinstance(v, int) else None
    if isinstance(n, ast.BinOp):
        return _sum(n, limits)
    if isinstance(n, ast.Attribute):
        v = _value(n.value, limits)
        if isinstance(v, (pd.Timestamp, pd.Period)) and n.attr in ("year", "month", "quarter", "day"):
            return int(getattr(v, n.attr))
        return getattr(v, n.attr) if isinstance(v, pd.Period) and n.attr in ("start_time", "end_time") else None
    return _call(n, limits) if isinstance(n, ast.Call) else None


def _sum(n: ast.BinOp, limits: Limits) -> Any:
    a, b = _value(n.left, limits), _value(n.right, limits)
    if a is None or b is None:
        return None
    if isinstance(a, int) and isinstance(b, int):
        ops = {ast.Add: lambda: a + b, ast.Sub: lambda: a - b, ast.Mult: lambda: a * b,
               ast.FloorDiv: lambda: a // b if b else None, ast.Mod: lambda: a % b if b else None}
        return ops.get(type(n.op), lambda: None)()
    if isinstance(a, pd.Timestamp) and isinstance(b, (int, pd.Timestamp)):
        return None
    out = a + b if isinstance(n.op, ast.Add) else a - b if isinstance(n.op, ast.Sub) else None
    return out if isinstance(out, (pd.Timestamp, pd.Period)) else None


def _call(n: ast.Call, limits: Limits) -> Any:
    name = n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "")
    owner = n.func.value if isinstance(n.func, ast.Attribute) else None
    if isinstance(owner, ast.Subscript) and name in ("max", "min") and not n.args and not n.keywords:
        table = owner.value                         # `whole` is set by filters.py: no rows were taken out before
        if isinstance(table, ast.Name) and table.id == "df" and getattr(table, "whole", True) \
                and isinstance(owner.slice, ast.Constant) and owner.slice.value in limits:
            return pd.Timestamp(limits[owner.slice.value][name == "max"])
        return None
    args = [_value(a, limits) for a in n.args]
    kw = {k.arg: _value(k.value, limits) for k in n.keywords}
    whole = all(isinstance(v, int) for v in kw.values())
    if name in ("Timestamp", "date", "datetime", "to_datetime") and (owner is None or isinstance(owner, (ast.Name, ast.Attribute))) \
            and (args or kw) and not (name == "date" and not args and not kw):
        if len(args) == 1 and isinstance(args[0], pd.Timestamp) and not kw:
            return args[0]
        parts = dict(zip(("year", "month", "day"), args, strict=False)) | kw
        return pd.Timestamp(**parts) if set(parts) == {"year", "month", "day"} \
            and all(isinstance(v, int) for v in parts.values()) else None
    if name in _SPANS and kw and not args and whole and set(kw) <= _SPANS[name]:
        return pd.DateOffset(**kw) if name == "DateOffset" else pd.Timedelta(**kw)
    if name in _OFFSETS and not kw and len(args) <= 1 and all(isinstance(a, int) for a in args):
        return getattr(pd.offsets, name)(*args)
    base = _value(owner, limits) if owner is not None else None
    if isinstance(base, pd.Timestamp):
        if name == "replace" and kw and not args and whole and set(kw) <= _REPLACE:
            return base.replace(**kw)
        if name in ("normalize", "date") and not args and not kw:
            return base.normalize()
        if name in ("to_pydatetime", "to_timestamp"):
            return base
        if name == "to_period" and len(n.args) == 1 and isinstance(n.args[0], ast.Constant) and n.args[0].value in ("M", "Q", "Y"):
            return base.to_period(n.args[0].value)
    if isinstance(base, pd.Period) and name == "to_timestamp":
        return base.start_time if not n.args and not n.keywords else None
    return None


def fixed(node: ast.expr, limits: Limits) -> ast.expr:
    """The node with a date or year that can be worked out written as a plain constant."""
    if isinstance(node, (ast.Constant, ast.List, ast.Tuple, ast.Set)):
        return node
    v = value_of(node, limits)
    if isinstance(v, int):
        return ast.Constant(v)
    if isinstance(v, pd.Period):
        return ast.Constant(str(v))
    if isinstance(v, pd.Timestamp):
        text = v.date().isoformat() if v == v.normalize() else str(v)
        return ast.parse(f"pd.Timestamp({text!r})", mode="eval").body
    return node


def span(node: ast.AST) -> tuple[pd.Timestamp, pd.Timestamp, bool] | None:
    """First moment, last day and "is it one exact moment?" of a constant: '2025-03' is a whole month."""
    v = value_of(node, {})
    if isinstance(v, pd.Timestamp):
        return v, v, True
    if not isinstance(node, ast.Constant) or not isinstance(node.value, str) or not (m := _COARSE.fullmatch(node.value)):
        return None
    y, first = int(m[1]), int(m[2] or (int(m[3]) * 3 - 2 if m[3] else 1))
    last = first if m[2] else first + 2 if m[3] else 12
    if not 1 <= first <= 12:
        return None
    return pd.Timestamp(y, first, 1), pd.Timestamp(y, last, calendar.monthrange(y, last)[1]), False


def range_text(a: dt.date | None, b: dt.date | None) -> str:
    if a and b:
        return str(a) if a == b else f"{a} to {b}"
    return f"from {a}" if a else f"up to {b}"
