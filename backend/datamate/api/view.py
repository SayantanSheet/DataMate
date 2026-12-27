"""What the browser gets: plain values and text. No HTML is built here or in the frontend."""

from __future__ import annotations

import logging
import re
from collections.abc import Sequence
from typing import Any

from ..agent.charts import build_figure
from ..agent.indian import cell_text

log = logging.getLogger(__name__)
_ID = re.compile(r"(^|[\s_-])(id|ids|no|number|code|zip|postal|phone|year|month|day|row)($|[\s_-])", re.I)
_RATE = re.compile(r"rate|rating|percent|pct|%|discount|price|age|score|ratio|average|avg|mean", re.I)
_MONEY = re.compile(r"sales|revenue|amount|profit|total|income|fee|cost|value|quantity|units", re.I)


def _table(columns: list[str], rows: list[list], language: str, title: str = "", total: int | None = None,
           path: list[str] | None = None) -> dict:
    shown = [[cell_text(v if not isinstance(v, (dict, list)) else str(v), language) for v in r] for r in rows]
    numeric = [any(_number(r[j]) for r in rows) and all(r[j] is None or _number(r[j]) for r in rows)
               for j in range(len(columns))]
    return {"title": title, "columns": columns, "rows": rows, "shown": shown, "numeric": numeric,
            "total_rows": len(rows) if total is None else total, "path": path or []}


def _number(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def tables(result: Any, language: str, title: str = "", path: Sequence[str] = ()) -> list[dict]:
    """A result of any shape as tables: single values go into a small name/value table.
    `path`: the keys that lead to a table inside the result."""
    if result is None:
        return []
    if not isinstance(result, dict):
        values = result if isinstance(result, list) else [result]
        return [_table(["Result"], [[v] for v in values], language, title)]
    if result.get("type") == "table":
        return [_table(result["columns"], result["rows"], language, title, result["total_rows"], [*path])]
    single, nested = [], []
    for k, v in result.items():
        name = f"{title} / {k}" if title else str(k)
        if isinstance(v, (dict, list)):
            nested += tables(v, language, name, [*path, str(k)])
        else:
            single.append([k, v])
    return ([_table(["Name", "Value"], single, language, title)] if single else []) + nested


def figure(out: dict) -> dict | None:
    if not out.get("chart"):
        return None
    try:
        fig = build_figure(out["chart"], out["result"], "", out["language"])
    except Exception:       # a chart is an extra: the answer never fails because of it
        log.exception("chart")
        return None
    fig["layout"].pop("width")
    fig["layout"].pop("title")
    fig["layout"]["margin"] = {"l": 60, "r": 40, "t": 40, "b": 70}
    return fig


def topic_of(out: dict) -> int:
    return int(out["session"].rsplit("-", 1)[1])


def turn(out: dict) -> dict:
    """One answered question."""
    t = out["tokens"]
    return {
        "id": out["_id"], "topic": topic_of(out), "question": out["question"],
        "understood": out["full_question"], "filters": out.get("filters") or [], "carried": out.get("carried") or [],
        "data_notes": out.get("data_notes") or [],
        "outcome": out["outcome"], "answer": out["answer"], "replaced": bool(out["number_check"]),
        "tables": tables(out["result"], out["language"]), "figure": figure(out), "language": out["language"],
        "attempts": [{k: a[k] for k in ("code", "status", "error")} for a in out["attempts"]],
        "tokens": t["total"], "calls": t["calls"], "cached": t["cache_hits"], "models": sorted(t["models"]),
        "seconds": out["seconds"],
    }


def profile(p: dict) -> dict:
    """The short profile: no cell values except the range of a column."""
    load = p["load"]
    return {"rows": p["rows"], "duplicate_rows": p["duplicate_rows"], "notes": load["notes"] + [
                f"{m['column']}: {m['groups']} name{'s are' if m['groups'] > 1 else ' is'} typed in different ways "
                "(upper/lower case or spaces). Answers combine them; your file is not changed."
                for m in p.get("messy", {}).get("spellings", [])],
            "ambiguous_dates": load["ambiguous_dates"], "encoding": load["encoding"],
            "columns": [{k: c.get(k) for k in ("name", "type", "unique", "missing")} for c in p["columns"]],
            "examples": examples(p)}


def examples(p: dict) -> list[dict]:
    """One question each in English, Hindi and Bengali that this file can answer."""
    numbers = [c["name"] for c in p["columns"] if c["type"] not in ("text", "date") and not _ID.search(c["name"])
               and c["name"] not in p["row_number_columns"]]
    amounts = sorted((n for n in numbers if not _RATE.search(n)), key=lambda n: not _MONEY.search(n))
    groups = [c["name"] for c in p["columns"] if c["type"] == "text" and 2 <= c["unique"] <= 30]
    n = (amounts or numbers or [""])[0]
    total = n in amounts
    if not n:
        en = f"How many rows are there for each {groups[0]}?" if groups else "How many rows are there?"
        hi = f"हर {groups[0]} की कितनी rows हैं?" if groups else "कुल कितनी rows हैं?"
        bn = f"প্রতিটি {groups[0]}-এর কতগুলো row আছে?" if groups else "মোট কতগুলো row আছে?"
    elif not groups:
        en = f"What is the {'total' if total else 'average'} {n}?"
        hi = f"सबसे ज़्यादा {n} कितना है?"
        bn = f"গড় {n} কত?"
    else:
        g, h = groups[0], groups[-1]
        en = f"Which {g} has the highest {'total' if total else 'average'} {n}?"
        hi = f"हर {h} का {'कुल' if total else 'औसत'} {n} कितना है?"
        bn = f"কোন {g}-এর {'মোট' if total else 'গড়'} {n} সবচেয়ে কম?"
    return [{"lang": "en", "text": en}, {"lang": "hi", "text": hi}, {"lang": "bn", "text": bn}]
