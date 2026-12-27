"""Charts. The LLM only names a type and columns; everything else is code.

    check_chart(proposal, result) -> a clean spec or None, and the reason
    build_figure(spec, result)    -> Plotly figure as plain JSON (the web app will draw it too)
    save_png(figure, path)        -> a PNG, drawn by the installed Chrome without network access

All values come from the result table, so a chart can't show a number the code didn't compute.
"""

from __future__ import annotations

import html
import logging
import math
import re
from pathlib import Path
from typing import Any

from .calendar_order import calendar_keys
from .indian import UNITS, cell_text, in_lakh

TYPES = ("line", "bar", "scatter")
MAX_BARS, MAX_POINTS, MAX_COLORS, MAX_SCATTER_COLORS = 25, 200, 8, 3
MAX_LABEL = 38

# reference palette of the design notes: fixed order, checked for colour blindness
COLORS = ("#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647")
SURFACE, TEXT, MUTED, GRID = "#ffffff", "#191919", "#666666", "#e6e6e6"
FONT = "Noto Sans, Noto Sans Devanagari, Noto Sans Bengali, sans-serif"

_DATE = re.compile(r"\d{4}-\d\d(-\d\d)?(T[\d:.]+)?")
_PERIOD = re.compile(r"\d{4}([-/ ]?(Q[1-4]|W?\d\d?))?|Q[1-4]([-/ ]?\d{4})?|"
                     r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*[ ,'-]*(\d{2,4})?|"
                     r"(mon|tue|wed|thu|fri|sat|sun)[a-z]*", re.I)
_ID = re.compile(r"(^|[\s_-])(id|ids|code|zip|postal|phone)($|[\s_-])", re.I)
_PERCENT = re.compile(r"percent|pct|%", re.I)


def _is_number(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def find_table(result: Any, columns: list[str]) -> dict | None:
    """The result table that has these columns: the result itself or one inside a dict."""
    if not isinstance(result, dict):
        return None
    if result.get("type") == "table":
        return result if all(c in result["columns"] for c in columns) else None
    return next((t for v in result.values() if (t := find_table(v, columns))), None)


def _column(table: dict, name: str) -> list[Any]:
    j = table["columns"].index(name)
    return [r[j] for r in table["rows"]]


def _ordered(values: list[Any]) -> bool:
    """Do these values have a natural order (dates, periods, numbers)?"""
    return all(_is_number(v) or (isinstance(v, str) and _PERIOD.fullmatch(v) or
                                 isinstance(v, str) and _DATE.fullmatch(v)) for v in values)


def _in_time(names: list[Any]) -> bool:
    """Names that keep their order in a bar chart: dates, periods, numbers, "First half 2016", "18-25"."""
    steps = r"\b(19|20)\d\d\b|\b(half|quarter|week|month)\b|^\W*\d+\s*(?:[-–+]|to\b|$)"        # also "18-25", "65+"
    return _ordered(names) or all(re.search(steps, str(n), re.I) for n in names)


def check_chart(proposal: Any, result: Any) -> tuple[dict | None, str]:
    """A clean {type, x, y, color} if the proposal fits the result, else (None, why)."""
    if not isinstance(proposal, dict):
        return None, "" if proposal in (None, "", "null", "none") else "the proposal is not an object"
    kind, x, y, color = (proposal.get(k) for k in ("type", "x", "y", "color"))
    color = color if color not in ("", "null", "none") else None
    if kind not in TYPES:
        return None, f"unknown chart type {str(kind)[:30]!r}"
    names = [x, y] + ([color] if color is not None else [])
    if not all(isinstance(n, str) for n in names) or len(set(names)) != len(names):
        return None, "x, y and color must be different column names"
    table = find_table(result, names)
    if table is None:
        return None, f"no result table has the columns {[n[:40] for n in names]}"
    rows = len(table["rows"])
    if rows < 2:
        return None, "one row needs no chart"
    if table["total_rows"] > rows:
        return None, "the result is too long for a chart"
    xs, ys = _column(table, x), _column(table, y)
    if any(v is None for v in xs) or any(isinstance(v, (dict, list, bool)) for v in xs):
        return None, f"'{x}' has empty or unusable values"
    if not all(v is None or _is_number(v) for v in ys) or sum(v is not None for v in ys) < 2:
        return None, f"'{y}' is not a number column"
    if _ID.search(y):
        return None, f"'{y}' is an identifier, not a measure"

    groups = [str(v) for v in _column(table, color)] if color else [""] * rows
    if color and len(set(groups)) < 2:
        color, groups = None, [""] * rows
    if len(set(groups)) > (MAX_SCATTER_COLORS if kind == "scatter" else MAX_COLORS):
        return None, f"too many different values in '{color}' for colours"
    if kind == "scatter":
        if not all(map(_is_number, xs)):
            return None, f"'{x}' is not a number column"
        if not 5 <= rows <= MAX_POINTS:
            return None, f"{rows} points do not suit a scatter chart"
    else:
        if len({(str(v), g) for v, g in zip(xs, groups, strict=True)}) < rows:
            return None, f"'{x}' has repeated values"
        if kind == "bar" and (rows > MAX_BARS or any(isinstance(v, float) for v in xs)):
            return None, f"{rows} bars with '{x}' as names do not make a readable chart"
        if kind == "line" and (not _ordered(xs) or len(set(map(str, xs))) < 3 or rows > MAX_POINTS):
            return None, f"'{x}' does not suit a line: it needs 3 or more ordered points"
    return {"type": kind, "x": x, "y": y, "color": color}, ""


# --- drawing -----------------------------------------------------------------------------------

def _text(value: Any, limit: int = MAX_LABEL) -> str:
    """Cell text for Plotly, which reads some HTML tags: escaped and shortened."""
    text = " ".join(str(value).split())
    return html.escape(text if len(text) <= limit else text[:limit - 1] + "…", quote=False)


def _title(name: str) -> str:
    text = name.replace("_", " ").strip()
    return _text(text[:1].upper() + text[1:], 60)


def compact(v: float, percent: bool = False, language: str = "en") -> str:
    """12.3k or 1.2M; for Hindi and Bengali 7.25 लाख, and the plain number below 1 lakh."""
    if percent:
        return f"{v:,.1f}%"
    if language in UNITS:
        return in_lakh(v, language) or (f"{v:,.0f}" if float(v).is_integer() or abs(v) >= 1000 else f"{v:,.2f}")
    for size, unit in ((1e9, "B"), (1e6, "M"), (1e4, "k")):
        if abs(v) >= size:
            return f"{v / (1e3 if unit == 'k' else size):,.1f}{unit}"
    return f"{v:,.0f}" if float(v).is_integer() or abs(v) >= 1000 else f"{v:,.2f}"


def _lakh_ticks(values: list[float], from_zero: bool, language: str) -> dict:
    """Round axis steps in lakh or crore. Plotly's own number formats don't know them."""
    low, high = min(values), max(values)
    if from_zero:
        low, high = min(low, 0), max(high, 0)
    rough = (high - low or abs(high) or 1) / 5
    size = 10 ** math.floor(math.log10(rough))
    step = next(m * size for m in (1, 2, 2.5, 5, 10) if m * size >= rough * 0.999)
    ticks = [i * step for i in range(math.floor(low / step), math.ceil(high / step) + 1)]
    # one unit for the whole axis
    divisor, unit = (1e7, UNITS[language][1]) if max(map(abs, ticks)) >= 1e7 else (1e5, UNITS[language][0])
    return {"tickvals": ticks, "ticktext": ["0" if not t else f"{t / divisor:,.10g} {unit}" for t in ticks]}


def _hover(name: Any, value: float | None, percent: bool, language: str, group: str = "") -> str:
    shown = cell_text(value, language) + ("%" if percent and value is not None else "")
    return "<br>".join(_text(t, 80) for t in (group, name, shown) if t != "")


def _wrap(text: str, width: int) -> str:
    lines, line = [], ""
    for word in text.split():
        if line and len(line) + len(word) + 1 > width:
            lines.append(line)
            line = ""
        line = f"{line} {word}".strip()
    return "<br>".join(html.escape(x, quote=False) for x in [*lines, line][:3])


def build_figure(spec: dict, result: Any, title: str = "", language: str = "en") -> dict:
    """A Plotly figure as plain JSON. `spec` must come from check_chart."""
    kind, x, y, color = spec["type"], spec["x"], spec["y"], spec["color"]
    table = find_table(result, [n for n in (x, y, color) if n])
    xs, ys = _column(table, x), _column(table, y)
    groups = [str(v) for v in _column(table, color)] if color else [""] * len(xs)
    names = list(dict.fromkeys(groups))
    percent = bool(_PERCENT.search(y))
    # colours belong to names in alphabetical order, so sorting the table repaints nothing
    paint = {n: COLORS[i] for i, n in enumerate(sorted(names))}
    value_axis = {"title": {"text": _title(y), "standoff": 12}, "gridcolor": GRID, "zerolinecolor": MUTED,
                  "tickformat": "~s" if max(abs(v) for v in ys if v is not None) >= 1e4 else ",",
                  "ticksuffix": "%" if percent else "", "automargin": True}
    numbers = [v for v in ys if v is not None]
    if language in UNITS and not percent and max(map(abs, numbers)) >= 1e5:
        value_axis |= _lakh_ticks(numbers, kind == "bar", language)
    name_axis: dict[str, Any] = {"title": {"text": _title(x), "standoff": 12}, "showgrid": False, "automargin": True}
    layout: dict[str, Any] = {
        "width": 900, "height": 500, "paper_bgcolor": SURFACE, "plot_bgcolor": SURFACE,
        "font": {"family": FONT, "size": 14, "color": TEXT},
        "margin": {"l": 70, "r": 70, "t": 70, "b": 60},
        "title": {"text": _wrap(title, 85), "x": 0.02, "xanchor": "left", "font": {"size": 17}},
        "showlegend": len(names) > 1,
        "legend": {"title": {"text": _title(color or "")}, "traceorder": "normal"},
    }
    data = []
    if kind == "bar":
        places = list(dict.fromkeys(map(str, xs)))
        if not _in_time(xs):                      # categories: largest first
            total = {p: sum(b for a, b in zip(xs, ys, strict=True) if str(a) == p and b is not None) for p in places}
            places.sort(key=lambda p: -total[p])
        low, high = min([*numbers, 0]), max([*numbers, 0])
        if room := 0.12 * (high - low):           # for the labels at the end of the bars
            value_axis["range"] = [low - room * (low < 0), high + room * (high > 0)]
        labels = [_text(p) for p in places]
        flat = len(places) > 8 or max(map(len, labels)) > 14      # long names: horizontal bars
        slot = 46 * max(1, len(names) * 0.6) if flat else 780 / len(places)
        width = min(0.8, (30 if flat else 56) * len(names) / slot) / len(names)
        if flat:
            layout["height"] = int(170 + slot * len(places))
        for i, n in enumerate(names):
            points = [(places.index(str(a)), b) for a, b, g in zip(xs, ys, groups, strict=True) if g == n]
            at = [p + (i - (len(names) - 1) / 2) * (width + 0.01) for p, _ in points]
            values = [b for _, b in points]
            data.append({
                "type": "bar", "name": _text(n), ("y" if flat else "x"): at, ("x" if flat else "y"): values,
                "orientation": "h" if flat else "v", "width": width,
                "marker": {"color": paint[n], "cornerradius": 4},
                "hoverinfo": "text", "hovertext": [_hover(places[p], v, percent, language, n) for p, v in points],
                "text": [compact(v, percent, language) if v is not None else "" for v in values]
                if len(xs) <= 12 and (flat or len(names) == 1) else None,
                "textposition": "outside", "cliponaxis": False, "constraintext": "none", "textangle": 0, "textfont": {"color": TEXT}})
        name_axis |= {"tickvals": list(range(len(places))), "ticktext": labels, "zeroline": False}
        if flat:
            name_axis["autorange"] = "reversed"
        layout |= {"xaxis": value_axis, "yaxis": name_axis} if flat else {"xaxis": name_axis, "yaxis": value_axis}
        layout["barmode"] = "overlay"          # the places are computed above
    else:
        is_date = kind == "line" and all(isinstance(v, str) and _DATE.fullmatch(v) for v in xs)
        is_text = kind == "line" and not is_date and not all(map(_is_number, xs))
        for n in names:
            points = [(a, b) for a, b, g in zip(xs, ys, groups, strict=True) if g == n]
            if kind == "line":
                keys = calendar_keys([a for a, _ in points]) if is_text else None
                at = dict(zip([a for a, _ in points], keys, strict=True)) if keys else {}
                points.sort(key=lambda p, at=at: at.get(p[0], p[0]))
            values = [b for _, b in points]
            trace = {"type": "scatter", "name": _text(n), "x": [a if _is_number(a) else _text(a) for a, _ in points],
                     "y": values, "hoverinfo": "text",
                     "hovertext": [_hover(cell_text(a) if isinstance(a, float) else a, b, percent, language, n)
                                   for a, b in points], "mode": "markers" if kind == "scatter" else "lines+markers",
                     "line": {"color": paint[n], "width": 2},
                     "marker": {"color": paint[n], "size": 8, "line": {"color": SURFACE, "width": 1.5}}}
            if kind == "line":                        # only the last and the highest value
                shown = {len(values) - 1, max((i for i, v in enumerate(values) if v is not None),
                                              key=lambda i, v=values: v[i])}
                trace |= {"mode": "lines+markers+text", "textposition": ["middle right" if i == len(values) - 1 else "top center"
                                                                                  for i in range(len(values))],
                          "textfont": {"color": TEXT}, "cliponaxis": False,
                          "text": [compact(v, percent, language) if i in shown and v is not None and len(names) <= 4 else ""
                                   for i, v in enumerate(values)]}
            data.append(trace)
        whole = all(isinstance(v, int) for v in xs)
        if is_text:      # the axis order must not depend on which series is drawn first
            order = calendar_keys(xs)
            ranked = sorted(zip(order or xs, xs, strict=True))
            name_axis |= {"categoryorder": "array",
                          "categoryarray": list(dict.fromkeys(_text(v) for _, v in ranked))}
        name_axis["type"] = "date" if is_date else "category" if is_text else "linear"
        if is_date and len(set(xs)) <= 12:
            name_axis |= {"tickvals": sorted(set(xs)),
                          "tickformat": "%b %Y" if all(len(v) == 7 or v[8:10] == "01" for v in xs) else "%d %b %Y"}
        elif kind == "line" and whole and len(set(xs)) <= 31:
            name_axis |= {"tickvals": sorted(set(xs)), "tickformat": "d"}
        elif kind == "scatter":
            name_axis |= {"showgrid": True, "gridcolor": GRID, "zeroline": False}
        layout |= {"xaxis": name_axis, "yaxis": value_axis}
    return {"data": data, "layout": layout}


def save_png(figure: dict, path: Path) -> str:
    """Draw the figure. Returns '' or why it was not possible; an answer never fails for this."""
    try:
        import kaleido
        import plotly.graph_objects as go

        for name in ("kaleido", "choreographer"):
            logging.getLogger(name).setLevel(logging.CRITICAL)
        path.parent.mkdir(parents=True, exist_ok=True)
        fig = go.Figure(figure)              # also checks the figure against Plotly's schema
        size = {k: figure["layout"][k] for k in ("width", "height")}
        # Chrome's own sandbox on; no MathJax download; the proxy leads nowhere, so no network
        kaleido.write_fig_sync(fig, path=str(path), opts={"format": "png", "scale": 2, **size},
                               kopts={"mathjax": False, "timeout": 30, "enable_sandbox": True,
                                      "enable_extensions": False, "proxy_server": "127.0.0.1:9"})
    except Exception as e:  # no Chrome, no display libraries, a timeout...
        return f"the chart could not be drawn ({type(e).__name__}: {str(e).splitlines()[0][:120] if str(e) else ''})"
    return "" if path.is_file() else "the chart could not be drawn"
