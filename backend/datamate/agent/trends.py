"""Rose, fell, highest, lowest: computed here from the result table, never read off by the model.

The number lock can't see a wrong word next to right numbers ("dips in February, June, August"
when May fell as well). So when the result is a series over time, sentences of the model that
describe its movement are taken out and replaced by sentences made from the table.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Any

from .calendar_order import calendar_keys
from .charts import find_table
from .labels import mentioned, normalise, position
from .numbers import find_numbers, nfc

MAX_LISTED, MAX_GROUPS = 6, 5
_PERIOD_NAME = re.compile(r"year|month|quarter|week|day|date|period", re.I)
_ISO = re.compile(r"(\d{4})-(\d\d)(?:-(\d\d))?(?:T[\d:.]+)?")
_QUARTER = re.compile(r"(\d{4})[ -]?Q([1-4])|Q([1-4])[ -]?(\d{4})", re.I)
_MONTHS = {
    "en": "January February March April May June July August September October November December",
    "hi": "जनवरी फ़रवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर अक्टूबर नवंबर दिसंबर",
    "bn": "জানুয়ারি ফেব্রুয়ারি মার্চ এপ্রিল মে জুন জুলাই আগস্ট সেপ্টেম্বর অক্টোবর নভেম্বর ডিসেম্বর"}
MONTHS = {k: v.split() for k, v in _MONTHS.items()}
UNIT = {"month": ("month", "महीने", "মাসের"), "quarter": ("quarter", "तिमाही", "ত্রৈমাসিকের"),
        "year": ("year", "साल", "বছরের"), "day": ("day", "दिन", "দিনের"), "": ("period", "अवधि", "সময়ের")}


def _rx(latin: str, other: str) -> re.Pattern:
    return re.compile(rf"\b(?:{latin})\b|{nfc(other)}", re.I)


_UP = _rx(r"r[io]s(?:e|es|en|ing)|rose|gr[eo]w(?:s|n|ing)?|growth|increas\w*|climb\w*|gain\w*|improv\w*|recover\w*|"
          r"rebound\w*|jump\w*|surg\w*|upward\w*|went up|go(?:es|ing)? up|badh\w*",
          "बढ़|वृद्धि|उछाल|চড়|বেড়|বাড়|বৃদ্ধি")
_DOWN = _rx(r"f[ae]ll(?:s|en|ing)?|dip\w*|drop\w*|declin\w*|decreas\w*|slump\w*|shr[aiu]nk\w*|slid\w*|downward\w*|"
            r"went down|go(?:es|ing)? down|ghat\w*|gir\w*",
            "घट|गिर|कमी|কমে|কমেছে|কমা|হ্রাস|পতন")
_EVEN = _rx(r"trend\w*|fluctuat\w*|stable|steady|steadily|constant\w*|consisten\w*|volatil\w*", "उतार|चढ़ाव|स्थिर|रुझान|ওঠানামা|স্থিতিশীল|প্রবণতা")
_HIGH = _rx(r"highest|peak\w*|maximum|max|most|best|top|largest|biggest|strongest|record|sabse zyada",
            "सबसे ज़्यादा|सबसे ज्यादा|सर्वाधिक|सबसे अधिक|अधिकतम|उच्चतम|चरम|সবচেয়ে বেশি|সর্বোচ্চ|সর্বাধিক|শীর্ষ")
_LOW = _rx(r"lowest|minimum|min|least|worst|smallest|weakest|bottom\w*|trough|sabse kam",
           "सबसे कम|न्यूनतम|निम्नतम|সবচেয়ে কম|সর্বনিম্ন|ন্যূনতম")
_CHANGE = re.compile(r"change|diff|percent|pct|%", re.I)
_SENTENCES = re.compile(r"(?<=[.!?।])\s+|\n+")


@dataclass(frozen=True)
class Point:
    long: str           # "January 2025"
    short: str          # "January", if all points are in one year
    value: float


@dataclass(frozen=True)
class Series:
    name: str           # what is measured
    group: str          # "" or the item this series belongs to
    unit: str           # month | quarter | year | day | ""
    points: tuple[Point, ...]
    regular: bool = True      # no period is missing
    chosen: bool = False      # a ranking such as "the top 3 months": it says nothing about the course

    @property
    def fell(self) -> list[Point]:
        return [b for a, b in zip(self.points, self.points[1:], strict=False) if b.value < a.value]

    @property
    def rose(self) -> list[Point]:
        return [b for a, b in zip(self.points, self.points[1:], strict=False) if b.value > a.value]

    def extreme(self, pick: Any) -> list[Point]:
        best = pick(p.value for p in self.points)
        return [p for p in self.points if p.value == best]


# --- reading the table -----------------------------------------------------------------------------

def _number(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _moments(name: str, values: list[Any], language: str) -> list[tuple[Any, str, str, str]] | None:
    """(sort key, year, name without the year, unit) for a column of periods, else None."""
    months = MONTHS[language]
    out = []
    if all(isinstance(v, int) and not isinstance(v, bool) for v in values):
        if all(1900 <= v <= 2100 for v in values):
            return [(v, str(v), "", "year") for v in values]
        if re.search("month", name, re.I) and all(1 <= v <= 12 for v in values):
            return [(v, "", months[v - 1], "month") for v in values]
        if re.search("quarter", name, re.I) and all(1 <= v <= 4 for v in values):
            return [(v, "", f"Q{v}", "quarter") for v in values]
        return [(v, "", str(v), "") for v in values] if _PERIOD_NAME.search(name) else None
    if not all(isinstance(v, str) for v in values):
        return None
    if all(re.fullmatch(r"(19|20)\d\d", v) for v in values):
        return [(int(v), v, "", "year") for v in values]
    if all(_ISO.fullmatch(v) for v in values):
        parts = [_ISO.fullmatch(v).groups() for v in values]
        if not all(1 <= int(m) <= 12 for _, m, _ in parts):
            return None
        starts = {d for _, _, d in parts} <= {None, "01"}
        if starts and len({(y, m) for y, m, _ in parts}) == len(set(values)):       # one date per month
            return [((y, m), y, months[int(m) - 1], "month") for y, m, _ in parts]
        return [(v, y, f"{int(d or 1)} {months[int(m) - 1]}", "day") for v, (y, m, d) in zip(values, parts, strict=True)]
    if all(_QUARTER.fullmatch(v) for v in values):
        for v in values:
            y, q, q2, y2 = _QUARTER.fullmatch(v).groups()
            out.append(((y or y2, q or q2), y or y2, f"Q{q or q2}", "quarter"))
        return out
    if keys := calendar_keys(values):
        for v, (kind, year, at) in zip(values, keys, strict=True):
            label = months[at] if kind == "month" else f"Q{at}" if kind == "quarter" else v
            out.append(((year, at), str(year) if year else "", label, kind))
        return out
    return None


def _regular(keys: list[tuple], unit: str) -> bool:
    """No period is missing in between, so "the month before" really is the month before."""
    def place(k: tuple) -> int | None:
        flat = [x for part in k for x in (part if isinstance(part, tuple) else (part,))]
        if len(flat) == 1 and isinstance(flat[0], str):                     # a day: "2025-03-07"
            return date.fromisoformat(flat[0][:10]).toordinal() if len(flat[0]) >= 10 else None
        size = {"month": 12, "quarter": 4}.get(unit)
        if len(flat) == 2 and size:
            return int(flat[0]) * size + int(flat[1])
        return int(flat[-1]) if len(flat) == 1 else None
    try:
        at = [place(k) for k in keys]
    except ValueError:
        return False
    if None in at:
        return False
    gaps = {q - p for p, q in zip(at, at[1:], strict=False)}
    return len(gaps) == 1 and (gaps == {1} or unit == "day")


def read_series(result: Any, chart: dict | None, language: str) -> list[list[Series]] | None:
    """The result as series over time: for each measured column its series, the charted one first.
    [] if it is over time but too long to be sure, None if it is something else."""
    table = find_table(result, [n for n in (chart["x"], chart["y"]) if n]) if chart else find_table(result, [])
    if not table or len(table["rows"]) < 2:
        return None
    columns, rows = table["columns"], table["rows"]
    cells = {j: [r[j] for r in rows] for j in range(len(columns))}
    periods = {j: m for j, v in cells.items() if len(set(map(str, v))) > 1
               and (m := _moments(columns[j], v, language))}
    measures = [j for j, v in cells.items() if j not in periods and any(map(_number, v))
                and all(x is None or _number(x) for x in v)]
    if not periods or not measures:
        return None
    if chart and columns.index(chart["y"]) in measures:
        measures.sort(key=lambda j: j != columns.index(chart["y"]))
    texts = [j for j, v in cells.items() if j not in periods and j not in measures and len(set(map(str, v))) > 1]
    single = next((j for j, m in periods.items() if len({k for k, *_ in m}) == len(rows)), None)
    if single is not None and not periods[single][0][1] and any(m[0][3] == "year" for m in periods.values()):
        single = None                       # the months of two years, with the year in its own column
    used = [single] if single is not None else sorted(periods, key=lambda j: periods[j][0][3] != "year")
    keys = [tuple(periods[j][i][0] for j in used) for i in range(len(rows))]
    group = None
    if len(set(keys)) < len(rows):
        group = next((g for g in texts if len({(cells[g][i], k) for i, k in enumerate(keys)}) == len(rows)), None)
        if group is None:
            return None
    if any(j != group for j in texts):      # customers with a date, the best product of each month...
        return None
    if table["total_rows"] > len(rows):
        return []
    found, unit = [], periods[used[-1]][0][3]
    for y in measures:
        series = []
        for g in dict.fromkeys(cells[group]) if group is not None else [""]:
            items = []
            for i in range(len(rows)):
                if (group is not None and cells[group][i] != g) or cells[y][i] is None:
                    continue
                moments = [periods[j][i] for j in used]
                year = next((m[1] for m in moments if m[1]), "")
                items.append((keys[i], year, " ".join(m[2] for m in moments if m[2]), cells[y][i]))
            ranked = items != sorted(items, key=lambda x: x[0])
            items.sort(key=lambda x: x[0])
            one_year = len({x[1] for x in items}) == 1
            points = tuple(Point(f"{s} {yr}".strip(), s if one_year and s else f"{s} {yr}".strip(), v)
                           for _, yr, s, v in items)
            if len(points) >= 2:
                regular = _regular([x[0] for x in items], unit)
                series.append(Series(" ".join(columns[y].replace("_", " ").split()), str(g), unit, points,
                                     regular, ranked and not regular))
        if series:
            found.append(series)
    return found or None


# --- sentences made by code --------------------------------------------------------------------------

def _n(v: float) -> str:
    return f"{v:,}" if isinstance(v, int) else f"{v:,.2f}"


def _join(names: list[str], word: str) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} {word} {names[-1]}"


def describe(s: Series, language: str, extremes_first: bool = False) -> str:
    """The facts of one series in two or three sentences."""
    i = {"en": 0, "hi": 1, "bn": 2}[language]
    a, b, high, low = s.points[0], s.points[-1], s.extreme(max), s.extreme(min)
    way = (b.value > a.value) - (b.value < a.value)
    name = s.group or s.name[:1].upper() + s.name[1:]
    unit, fell, steps = UNIT[s.unit][i], s.fell, len(s.points) - 1
    listed = _join([p.short for p in fell], ("and", "और", "ও")[i]) if 0 < len(fell) <= MAX_LISTED else ""
    on = "on" if s.unit == "day" else "in"
    if language == "hi":
        change = (f"{name}: {a.long} में {_n(a.value)} से {b.long} में {_n(b.value)}, "
                  + {1: "यानी बढ़त।", -1: "यानी गिरावट।", 0: "यानी कोई बदलाव नहीं।"}[way])
        ends = f"सबसे ज़्यादा {high[0].long} में {_n(high[0].value)} और सबसे कम {low[0].long} में {_n(low[0].value)}।"
        falls = (f"इससे पिछले {unit} की तुलना में गिरावट: {listed}।" if listed else
                 f"हर {unit} की तुलना उससे पिछले से करें तो {steps} में से {len(fell)} बार गिरावट हुई।" if fell else
                 "बीच में कभी गिरावट नहीं हुई।")
    elif language == "bn":
        change = (f"{name}: {a.long}-এ {_n(a.value)} থেকে {b.long}-এ {_n(b.value)}, "
                  + {1: "অর্থাৎ বেড়েছে।", -1: "অর্থাৎ কমেছে।", 0: "অর্থাৎ কোনো পরিবর্তন নেই।"}[way])
        ends = f"সর্বোচ্চ {high[0].long}-এ {_n(high[0].value)} এবং সর্বনিম্ন {low[0].long}-এ {_n(low[0].value)}।"
        falls = (f"ঠিক আগের {unit} তুলনায় কমেছে: {listed}।" if listed else
                 f"ঠিক আগের {unit} তুলনায় {steps} বারের মধ্যে {len(fell)} বার কমেছে।" if fell else
                 "মাঝে কখনও কমেনি।")
    else:
        verb = {1: "rose", -1: "fell", 0: "was the same at both ends:"}[way]
        change = f"{name} {verb} from {_n(a.value)} {on} {a.long} to {_n(b.value)} {on} {b.long}."
        ends = (f"The highest value was {_n(high[0].value)} {on} {high[0].long}, "
                f"the lowest {_n(low[0].value)} {on} {low[0].long}.")
        falls = (f"It fell {on} {listed}, each compared with the {unit} before." if listed else
                 f"It fell {len(fell)} of {steps} times compared with the {unit} before." if fell else
                 "It never fell in between.")
    tie = len(high) > 1 or len(low) > 1           # naming one period would be wrong
    if s.chosen:
        return "" if tie else ends
    if len(s.points) == 2 or len(high) == len(s.points):
        return change
    lines = [ends, change] if extremes_first else [change, ends]
    if s.regular:                                 # otherwise "the month before" would be wrong
        lines.append(falls)
    if tie:
        lines.remove(ends)
    return " ".join(lines)


# --- the lock -----------------------------------------------------------------------------------------

def _named(sentence: str, s: Series) -> list[Point]:
    return [p for p in s.points if mentioned(p.long, sentence) or mentioned(p.short, sentence)]


def _states(sentence: str, s: Series) -> bool:
    """Does the sentence give a value of this series?"""
    return any(abs(n.value * n.scale - abs(p.value)) <= 0.5 * 10 ** -n.decimals * n.scale + 1e-9
               for n in find_numbers(sentence) for p in s.points)


def _proven(sentence: str, s: Series) -> bool:
    """Only claims that the table proves in a simple way."""
    text = nfc(sentence)
    up, down, high, low = (r.search(text) for r in (_UP, _DOWN, _HIGH, _LOW))
    if (high or low) and (_UP.search(s.name) or _DOWN.search(s.name) or _CHANGE.search(s.name)):
        up = down = None                              # "the highest growth": the name of the column
    if _EVEN.search(text):
        return False
    if up or down:                                    # with two points there is only one movement
        return len(s.points) == 2 and not s.chosen and not (up and down) and not (high or low) and \
            bool(s.rose if up else s.fell)
    named = _named(sentence, s)
    top, bottom = s.extreme(max), s.extreme(min)
    if high and low:                                  # "highest in November and lowest in February"
        if len(top) > 1 or len(bottom) > 1 or {p.long for p in named} != {top[0].long, bottom[0].long}:
            return False
        at = [min((i for x in (p.long, p.short) if (i := position(x, normalise(sentence))) >= 0),
                  default=-1) for p in (top[0], bottom[0])]
        return (high.start() < low.start()) == (at[0] < at[1])
    return bool(named) and {p.long for p in named} == {p.long for p in (top if high else bottom)}


def _true(sentence: str, measures: list[list[Series]]) -> bool:
    """Can this sentence stay?"""
    if not any(r.search(nfc(sentence)) for r in (_UP, _DOWN, _HIGH, _LOW, _EVEN)):
        return True                                   # no claim about the course
    if not measures or len(measures[0]) != 1:         # too long, or several items at once
        return False
    about = [m[0] for m in measures if _states(sentence, m[0])] or [measures[0][0]]
    return any(_proven(sentence, s) for s in about)


def fix_trend(answer: str, question: str, result: Any, chart: dict | None, language: str) -> str:
    """The answer with every unproven claim about the course of a series replaced by facts."""
    measures = read_series(result, chart, language)
    if measures is None:
        return answer
    sentences = [x for x in _SENTENCES.split(answer) if x.strip()]
    kept = [x for x in sentences if _true(x, measures)]
    if len(kept) == len(sentences):
        return answer
    asked = nfc(question)
    first = bool(_HIGH.search(asked) or _LOW.search(asked)) and not _EVEN.search(asked)
    # the facts are about the column the model wrote about
    series = next((m for m in measures if any(_states(answer, s) for s in m)), measures[0]) if measures else []
    facts = [describe(s, language, first) for s in series] if len(series) <= MAX_GROUPS else []
    return "\n".join(filter(None, [" ".join(kept), *facts]))
