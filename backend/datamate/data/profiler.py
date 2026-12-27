"""Describe a DataFrame without exposing it: schema, stats, a few sample rows.

This is all the LLM will know about a file before its code runs (Phase 2).
Cell values are data: they are shortened, and emails/phone numbers are masked.
"""

from __future__ import annotations

import re
from typing import Any

import pandas as pd

SAMPLE_ROWS = 3
MAX_CATEGORIES = 20
MAX_CELL = 80
MAX_GROUPS = 20
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE = re.compile(r"\+?[\d(][\d\s().-]{7,}\d")
PHONE_PLUS = re.compile(r"\+\d[\d\s().-]{7,}\d")       # +91 98765 43210, also inside a sentence
PHONE_NAME = re.compile(r"phone|mobile|telephone|contact|whatsapp|फ़?ोन|मोबाइल|ফোন|মোবাইল", re.I)
ISO_DATE = re.compile(r"\d{4}-\d\d-\d\d(T.*)?")
HIDDEN = "hidden]"
EMAIL_HIDDEN, PHONE_HIDDEN = f"[email {HIDDEN}", f"[phone {HIDDEN}"


def mask_contacts(value: Any, column: str = "", *, emails: bool = True, phones: bool = True) -> Any:
    """Hide emails and phone numbers. A number without "+" counts as a phone number only in a
    column that is named like one: elsewhere it may be an order number."""
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, (int, float)):
        is_phone = phones and PHONE_NAME.search(column) and 1e7 <= abs(value) < 1e15
        return PHONE_HIDDEN if is_phone and value == int(value) else value
    text = EMAIL.sub(EMAIL_HIDDEN, value) if emails else value
    if phones and not ISO_DATE.fullmatch(text):
        text = (PHONE if PHONE_NAME.search(column) else PHONE_PLUS).sub(PHONE_HIDDEN, text)
    return text


def safe_cell(value: Any, column: str = "") -> Any:
    """A JSON value for one cell: shortened, with contact details masked."""
    if value is None or value is pd.NaT or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, pd.Timestamp):
        return value.date().isoformat() if value == value.normalize() else value.isoformat()
    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, (bool, int, float)):
        return mask_contacts(value, column)
    text = mask_contacts(str(value), column)
    return text if len(text) <= MAX_CELL else text[:MAX_CELL - 1] + "…"


def _column(name: str, s: pd.Series) -> dict[str, Any]:
    out: dict[str, Any] = {"name": name, "missing": int(s.isna().sum()), "unique": int(s.nunique())}
    if pd.api.types.is_datetime64_any_dtype(s):
        return out | {"type": "date", "min": safe_cell(s.min()), "max": safe_cell(s.max())}
    if pd.api.types.is_numeric_dtype(s):
        kind = "integer" if pd.api.types.is_integer_dtype(s) else "number"
        return out | {"type": kind, "min": safe_cell(s.min()), "max": safe_cell(s.max()),
                      "mean": round(float(s.mean()), 4), "sum": round(float(s.sum()), 4),
                      "negative": int((s < 0).sum())}
    counts = s.value_counts()
    out["type"] = "text"
    if len(counts) <= MAX_CATEGORIES:
        out["values"] = {str(safe_cell(k, name)): int(v) for k, v in counts.items()}
    else:
        out["examples"] = [safe_cell(v, name) for v in counts.index[:3]]
    return out


def _spellings(name: str, s: pd.Series) -> dict[str, Any] | None:
    """Values of a text column that differ only in upper/lower case or spaces, or None.
    agent/messy.py combines them in the same way before a program runs."""
    counts = s.value_counts()
    if not all(isinstance(v, str) for v in counts.index):
        return None
    names = counts.index.to_series()
    key = names.str.split().str.join(" ").str.casefold()
    groups = [list(g) for _, g in names.groupby(key, sort=False) if len(g) > 1]
    # "aB3x" and "AB3X" may be two different codes
    if not groups or any(re.search(r"\d", g[0]) and " " not in g[0].strip() for g in groups):
        return None
    main = names.groupby(key).first().str.split().str.join(" ")
    whole = _column(name, s.str.split().str.join(" ").str.casefold().map(main))
    return {"column": name, "groups": len(groups),
            "examples": [[safe_cell(v, name) for v in [g[0].strip(), *g[1:]]][:10] for g in groups[:MAX_GROUPS]],
            "combined": {k: whole[k] for k in ("unique", "values", "examples") if k in whole}}


def _messy(df: pd.DataFrame, columns: list[dict]) -> dict[str, Any]:
    """{"messy": ...}, or {} for a clean file, so that nothing changes for it."""
    found = [m for c in columns if c["type"] == "text" and (m := _spellings(c["name"], df[c["name"]]))]
    copies = int(df.duplicated().sum())
    return {"messy": {"spellings": found, "copies": copies}} if found or copies else {}


def profile(df: pd.DataFrame) -> dict[str, Any]:
    # a unique whole-number column is a row number: ignore it when looking for duplicates
    ids = [c for c in df if pd.api.types.is_integer_dtype(df[c]) and df[c].is_unique]
    rest = df.drop(columns=ids)
    columns = [_column(c, df[c]) for c in df.columns]
    return {
        "rows": len(df),
        "columns": columns,
        "duplicate_rows": int(rest.duplicated().sum()) if len(rest.columns) else 0,
        "row_number_columns": ids,
        "sample": [{c: safe_cell(v, c) for c, v in row.items()}
                   for row in df.head(SAMPLE_ROWS).to_dict("records")],
    } | _messy(df, columns)
