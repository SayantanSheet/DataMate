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
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE = re.compile(r"\+?[\d][\d\s().-]{7,}\d")
PHONE_NAME = re.compile(r"phone|mobile|telephone|contact|whatsapp", re.I)


def safe_cell(value: Any, column: str = "") -> Any:
    """A JSON value for one cell: shortened, with contact details masked."""
    if value is None or value is pd.NaT or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, pd.Timestamp):
        return value.date().isoformat() if value == value.normalize() else value.isoformat()
    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, (bool, int, float)):
        return value
    text = EMAIL.sub("<email>", str(value))
    if PHONE.fullmatch(text) and (text.startswith("+") or PHONE_NAME.search(column)):
        text = "<phone>"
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


def profile(df: pd.DataFrame) -> dict[str, Any]:
    # a unique whole-number column is a row number: ignore it when looking for duplicates
    ids = [c for c in df if pd.api.types.is_integer_dtype(df[c]) and df[c].is_unique]
    rest = df.drop(columns=ids)
    return {
        "rows": len(df),
        "columns": [_column(c, df[c]) for c in df.columns],
        "duplicate_rows": int(rest.duplicated().sum()) if len(rest.columns) else 0,
        "row_number_columns": ids,
        "sample": [{c: safe_cell(v, c) for c, v in row.items()}
                   for row in df.head(SAMPLE_ROWS).to_dict("records")],
    }
