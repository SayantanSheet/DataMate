"""Which filters does pandas code apply? Read from its syntax tree; nothing is run.

    d = df[(df['Order Date'].dt.year == 2017) & (df['Region'] == 'West')]
        -> Filter('Order Date', 'year', {'2017'}), Filter('Region', 'value', {'west'})

Each filter keeps its condition as code on `df`, so that carry.py can apply it to a later question.
Only conditions that select rows count; `(df['Status'] == 'Late').mean()` is a measure.
"""

from __future__ import annotations

import ast
import calendar
import copy
import datetime as dt
import re
from collections.abc import Iterator
from dataclasses import dataclass, field, replace

from .dates import Limits, fixed, range_text, span

MAX_NODES = 400
SAME_ROWS = {"copy", "sort_values", "drop_duplicates", "dropna", "reset_index", "assign", "convert_dtypes"}
PARTS = {"year": "year", "isocalendar": "date", "month": "month", "month_name": "month",
         "quarter": "quarter", "day": "day", "day_name": "weekday", "dayofweek": "weekday", "weekday": "weekday"}
SUMMARY = {"groupby", "nunique", "transform", "merge", "pivot_table", "crosstab", "unstack", "value_counts", "agg", "idxmax", "idxmin"}
CALCULATED = "chosen by a calculation, see the code"
UNCLEAR = "a condition, see the code"
TESTS = {"isin", "between", "contains", "startswith", "endswith", "match", "fullmatch", "eq", "ne", "gt", "ge",
         "lt", "le", "isna", "isnull", "notna", "notnull"}
EMPTY = {"isna": "empty", "isnull": "empty", "notna": "not empty", "notnull": "not empty"}
MODULES = {"df", "pd", "np", "datetime", "math", "statistics", "timedelta", "date"}
COMPARE = {ast.Eq: "==", ast.NotEq: "!=", ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">="}


MONTH_ORDER = {m: i for i, m in enumerate(calendar.month_name) if m}


@dataclass(frozen=True)
class Filter:
    column: str
    part: str                       # value | year | month | day | weekday | date (a range of dates)
    values: frozenset[str]          # its constants as lower-case text
    source: str                     # the condition on `df`, or '' if it can't be repeated
    equal: bool = True              # == or isin: a list of wanted values

    @property
    def label(self) -> str:
        """For the "Filters used" line. A long or unknown condition is never cut: it points to the code."""
        if self.text:
            return f"{self.column}: {self.text}"
        if self.equal and self.values:
            shown = sorted(self.values_shown, key=lambda v: (MONTH_ORDER.get(v.split("–")[0], 0), v))
            return f"{self.column}: {', '.join(shown)}"
        text = " ".join(re.sub(r"df\[(['\"])(.+?)\1\]", r"\2", self.source).split())
        return f"{self.column}: {text if text and len(text) <= 90 else UNCLEAR}"

    values_shown: frozenset[str] = field(default=frozenset(), compare=False)
    text: str = field(default="", compare=False)        # the condition in words, if it is no list of values


@dataclass
class Reading:
    filters: list[Filter] = field(default_factory=list)
    groups: set[tuple[str, str]] = field(default_factory=set)
    constants: set[str] = field(default_factory=set)
    limits: set[int] = field(default_factory=set)       # head(3), nlargest(3), iloc[:3]
    picks_one: bool = False                             # idxmax, head(1), iloc[0]
    copies: str = "counted"                             # rows that are exact copies: counted | removed | "" unclear

    def years(self) -> set[str]:
        return {y for c in self.constants for y in re.findall(r"(?<!\d)(?:19|20)\d\d(?!\d)", c)}


def _const(node: ast.AST, kind: type | tuple = object) -> bool:
    return isinstance(node, ast.Constant) and isinstance(node.value, kind)


def _df() -> ast.Name:
    return ast.Name("df", ast.Load())


def _column(name: str) -> ast.Subscript:
    return ast.Subscript(_df(), ast.Constant(name), ast.Load())


def _statements(body: list[ast.stmt]) -> Iterator[ast.stmt]:
    for s in body:
        yield s
        for inner in ("body", "orelse", "finalbody"):
            yield from _statements(getattr(s, inner, []) or [])


class _Resolver(ast.NodeTransformer):
    """Replaces variables by what they stand for, until a condition speaks only about df['column']."""

    def __init__(self, types: dict[str, str]) -> None:
        self.types = types
        self.names: dict[str, ast.expr] = {}
        self.derived: dict[str, ast.expr] = {}     # df['Year'] = df['Order Date'].dt.year
        self.cut = False                           # `df` itself has lost rows: df = df[...]

    def is_rows(self, n: ast.AST) -> bool:
        """Rows of the original table: not a group or a total."""
        if isinstance(n, ast.Name):
            return n.id == "df"
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute):
            return n.func.attr in SAME_ROWS and self.is_rows(n.func.value)
        if isinstance(n, ast.Subscript) and not _const(n.slice, str):
            loc = isinstance(n.value, ast.Attribute) and n.value.attr == "loc"
            if loc and isinstance(n.slice, ast.Tuple):
                return not any(_const(e, str) for e in n.slice.elts[1:]) and self.is_rows(n.value.value)
            return self.is_rows(n.value.value if loc else n.value)
        return False

    def is_whole(self, n: ast.AST) -> bool:
        """All rows of the file, so that max() is the last date of the file."""
        if isinstance(n, ast.Name):
            return n.id == "df" and getattr(n, "whole", True)
        return isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in SAME_ROWS - {"dropna"} \
            and self.is_whole(n.func.value)

    def visit_Name(self, n: ast.Name) -> ast.AST:
        if n.id == "df":
            n.whole = not self.cut
        return copy.deepcopy(self.names[n.id]) if n.id in self.names else n

    def _col(self, base: ast.AST, name: str) -> ast.AST | None:
        if name in self.derived:
            return copy.deepcopy(self.derived[name])
        if name in self.types and (self.is_rows(base) or self.types[name] not in ("number", "integer")):
            column = _column(name)     # a group's key means the same as the column of the rows
            column.value.whole = self.is_whole(base)
            return column
        return None

    def visit_Subscript(self, n: ast.Subscript) -> ast.AST:
        self.generic_visit(n)
        s, base = n.slice, n.value
        if isinstance(base, ast.Attribute) and base.attr == "loc" and isinstance(s, ast.Tuple) and len(s.elts) == 2:
            s, base = s.elts[1], base.value
        return (self._col(base, s.value) if _const(s, str) else None) or n

    def visit_Attribute(self, n: ast.Attribute) -> ast.AST:
        self.generic_visit(n)
        return (self._col(n.value, n.attr) if self.is_rows(n.value) else None) or n

    def __call__(self, node: ast.expr) -> ast.expr:
        return self.visit(copy.deepcopy(node))

    def lambda_body(self, node: ast.expr, base: ast.expr) -> ast.expr:
        if not isinstance(node, ast.Lambda) or len(node.args.args) != 1:
            return self(node)
        name, old = node.args.args[0].arg, dict(self.names)
        self.names[name] = base
        try:
            return self(node.body)
        finally:
            self.names = old

    def new_columns(self, s: ast.stmt) -> None:
        for call in (c for c in ast.walk(s) if isinstance(c, ast.Call)):
            if isinstance(call.func, ast.Attribute) and call.func.attr == "assign":
                for k in call.keywords:
                    if k.arg:
                        self.derived[k.arg] = self.lambda_body(k.value, _df())

    def remember(self, s: ast.stmt) -> None:
        if not isinstance(s, ast.Assign) or len(s.targets) != 1:
            return
        target, value = s.targets[0], self(s.value)
        if sum(1 for _ in ast.walk(value)) > MAX_NODES:
            value = ast.Name("too_long", ast.Load())
        if isinstance(target, ast.Subscript) and _const(target.slice, str) and self.is_rows(self(target.value)):
            self.derived[target.slice.value] = value
        elif isinstance(target, ast.Name) and self.is_rows(value):
            whole = self.is_whole(value)
            if target.id == "df":
                self.cut = not whole
            else:
                self.names[target.id] = _df()
                self.names[target.id].whole = whole
        elif isinstance(target, ast.Name) and target.id != "df":
            self.names[target.id] = value


def _columns(node: ast.AST) -> list[str]:
    return list(dict.fromkeys(
        n.slice.value for n in ast.walk(node)
        if isinstance(n, ast.Subscript) and isinstance(n.value, ast.Name) and n.value.id == "df"
        and _const(n.slice, str)))


def _part(node: ast.AST, kind: str) -> str:
    if kind != "date":
        return "value"
    parts = {PARTS.get(n.attr, "date") for n in ast.walk(node)
             if isinstance(n, ast.Attribute) and (n.attr in PARTS or n.attr in ("to_period", "strftime"))}
    return parts.pop() if len(parts) == 1 else "date"


def _terms(node: ast.expr) -> list[ast.expr]:
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitAnd):
        return _terms(node.left) + _terms(node.right)
    return [node]


def _selects_rows(node: ast.expr) -> bool:
    """A yes/no condition on the rows, not a look-up in a summary (t.loc[t['x'].idxmax()])."""
    if any(isinstance(n, ast.Attribute) and n.attr in SUMMARY for n in ast.walk(node)):
        return False
    if isinstance(node, ast.BinOp):
        return isinstance(node.op, ast.BitOr)
    if isinstance(node, ast.UnaryOp):
        return isinstance(node.op, ast.Invert)
    return isinstance(node, ast.Compare) or (
        isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in TESTS)


def _constants(node: ast.AST) -> list[object]:
    return [n.value for n in ast.walk(node) if isinstance(n, ast.Constant)
            and isinstance(n.value, (str, int, float)) and not isinstance(n.value, bool)]


def _source(node: ast.expr) -> str:
    """The condition as code, if it uses nothing but `df` and the modules."""
    if any(isinstance(n, ast.Name) and n.id not in MODULES or isinstance(n, ast.Lambda)
           for n in ast.walk(node)):
        return ""
    return ast.unparse(node)


def _is_equal(node: ast.expr) -> bool:
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        return _is_equal(node.left) and _is_equal(node.right)
    if isinstance(node, ast.Compare):
        return isinstance(node.ops[0], ast.Eq) and not _columns(node.comparators[0])
    return isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ("isin", "eq")


def _wanted(node: ast.AST) -> list[object]:
    """The constants a column is compared with, not those that only shape the column: the 'M' in
    df['Day'].dt.to_period('M') == '2025-03' says nothing about the rows."""
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.BitOr, ast.BitAnd)):
        return _wanted(node.left) + _wanted(node.right)
    if isinstance(node, ast.UnaryOp):
        return _wanted(node.operand)
    if isinstance(node, ast.Compare):
        return [v for c in node.comparators for v in _constants(c)]
    if isinstance(node, ast.Call):
        return [v for a in node.args for v in _constants(a)]
    return []


def _bounds(node: ast.expr) -> tuple[dt.date | None, dt.date | None]:
    """First and last day a condition allows; None where it says nothing."""
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "between" \
            and len(node.args) == 2 and not node.keywords:
        coarse = _is_period(node.func.value)
        return _limit_day(node.args[0], ">=", coarse), _limit_day(node.args[1], "<=", coarse)
    if isinstance(node, ast.Compare) and len(node.ops) == 1:
        op, right = COMPARE.get(type(node.ops[0])), node.comparators[0]
        if op == "==" and (s := span(right)):
            return s[0].date(), s[1].date()
        day = _limit_day(right, op, _is_period(node.left))
        if op in (">=", ">"):
            return day, None
        if op in ("<=", "<"):
            return None, day
    return None, None


def _is_period(node: ast.AST) -> bool:
    """Months, quarters or years as one value: up to '2025-03' then includes all of March."""
    return any(isinstance(n, ast.Attribute) and n.attr in ("to_period", "strftime") for n in ast.walk(node))


def _limit_day(node: ast.AST, op: str | None, coarse: bool) -> dt.date | None:
    s = span(node)
    if not s:
        return None
    first, last, exact = s
    if not coarse:
        last = first                      # '2025-03' next to a date means March 1
        midnight = first == first.normalize()
        return {">=": first, "<=": first, ">": first + dt.timedelta(days=midnight),
                "<": first - dt.timedelta(days=midnight)}[op].date() if op in (">=", "<=", ">", "<") else None
    if exact:
        return None
    return {">=": first, "<=": last, ">": last + dt.timedelta(days=1), "<": first - dt.timedelta(days=1)}[op].date() \
        if op in (">=", "<=", ">", "<") else None


def _by_calendar(column: str, terms: list[ast.expr]) -> list[Filter] | None:
    """Whole months of one year as a year and a month filter: "and in 2016?" replaces only the year."""
    lows, highs = zip(*map(_bounds, terms), strict=True)
    lows, highs = [d for d in lows if d], [d for d in highs if d]
    if len(lows) != 1 or len(highs) != 1:
        return None
    a, b = lows[0], highs[0]
    if a.year != b.year or a.day != 1 or b.day != calendar.monthrange(b.year, b.month)[1] or a > b:
        return None
    y, out = str(a.year), []
    out.append(Filter(column, "year", frozenset({y}), f"df[{column!r}].dt.year == {y}", True, frozenset({y})))
    if (a.month, b.month) != (1, 12):
        out.append(_months(column, a.month, b.month))
    return out


def _months(column: str, a: int, b: int) -> Filter:
    return Filter(column, "month", frozenset(map(str, range(a, b + 1))),
                  f"df[{column!r}].dt.month.between({a}, {b})", True, frozenset({_month_names(a, b)}))


def _month_names(a: int, b: int) -> str:
    return calendar.month_name[a] + ("" if a == b else f"–{calendar.month_name[b]}")


def _numbers(term: ast.expr) -> tuple[int | None, int | None] | list[int] | None:
    """What a condition on a year, month or quarter allows: limits, or a list of numbers."""
    if isinstance(term, ast.Compare) and len(term.ops) == 1 and _const(term.comparators[0], int):
        v = term.comparators[0].value
        return {"==": [v], ">=": (v, None), ">": (v + 1, None), "<=": (None, v), "<": (None, v - 1)}.get(
            COMPARE.get(type(term.ops[0]), ""))
    if isinstance(term, ast.Call) and isinstance(term.func, ast.Attribute) and term.args:
        values = [a.value for a in term.args if _const(a, int)]
        if term.func.attr == "between" and len(values) == 2 and not term.keywords:
            return values[0], values[1]
        items = term.args[0].elts if isinstance(term.args[0], (ast.List, ast.Tuple, ast.Set)) else term.args
        if term.func.attr in ("isin", "eq") and items and all(_const(e, int) for e in items):
            return sorted({e.value for e in items})
    return None


def _calendar_part(column: str, part: str, terms: list[ast.expr]) -> list[Filter]:
    """Conditions on .dt.year, .dt.month or .dt.quarter of one column, as one filter in words."""
    known = [(t, n) for t in terms if (n := _numbers(t)) is not None]
    rest = [t for t in terms if _numbers(t) is None]
    out = []
    low, high = {"year": (None, None), "month": (1, 12), "quarter": (1, 4)}[part]
    ranges = [(t, n) for t, n in known if isinstance(n, tuple)]
    for t, n in known:
        if isinstance(n, list):
            out.append(_calendar_list(column, part, n, _source(t)))
    if ranges:
        a = max([v for _, (v, _) in ranges if v is not None], default=low)
        b = min([v for _, (_, v) in ranges if v is not None], default=high)
        source = " & ".join(f"({_source(t)})" for t, _ in ranges) if len(ranges) > 1 else _source(ranges[0][0])
        if a is not None and b is not None and a <= b and b - a < 200:
            out.append(_calendar_list(column, part, list(range(a, b + 1)), source))
        elif a is None or b is None:
            text = f"from {a}" if a is not None else f"up to {b}"
            out.append(Filter(column, part, frozenset(str(v) for v in (a, b) if v is not None), source, False,
                              frozenset(), text))
        else:
            rest += [t for t, _ in ranges]
    return out + [_plain(column, "month" if part == "quarter" else part, t) for t in rest]


def _calendar_list(column: str, part: str, numbers: list[int], source: str) -> Filter:
    if part == "year":
        values = frozenset(map(str, numbers))
        text = f"{numbers[0]}–{numbers[-1]}" if len(numbers) > 2 and numbers[-1] - numbers[0] == len(numbers) - 1 else ""
        return Filter(column, "year", values, source, True, values, text)
    months = [m for n in numbers for m in (range(n * 3 - 2, n * 3 + 1) if part == "quarter" else [n]) if 1 <= m <= 12]
    if not months:
        return Filter(column, "month", frozenset(map(str, numbers)), source, True, frozenset(map(str, numbers)))
    runs = [[months[0], months[0]]]
    for m in months[1:]:
        if m == runs[-1][1] + 1:
            runs[-1][1] = m
        else:
            runs.append([m, m])
    return Filter(column, "month", frozenset(map(str, months)), source, True,
                  frozenset(_month_names(a, b) for a, b in runs))


def _plain(column: str, part: str, t: ast.expr) -> Filter:
    """Any other condition: a list of wanted values, or the condition itself."""
    wanted = [v for v in _wanted(t) if v != column]
    shown = frozenset(str(v) for v in wanted)
    text = ""
    if _is_equal(t) and not shown or isinstance(t, ast.Compare) and _columns(t.comparators[0]) \
            and isinstance(t.ops[0], ast.Eq):
        text = CALCULATED
    elif isinstance(t, ast.Call) and isinstance(t.func, ast.Attribute) \
            and isinstance(t.func.value, ast.Subscript) and t.func.attr in EMPTY:
        text = EMPTY[t.func.attr]
    return Filter(column, part, frozenset(v.casefold() for v in shown), _source(t), _is_equal(t), shown, text)


def _technical(term: ast.expr, column: str, used: set[str]) -> bool:
    """A guard the code needs (no division by 0, no empty cells of the measured column)."""
    call = term.func.attr if isinstance(term, ast.Call) and isinstance(term.func, ast.Attribute) else ""
    if call in ("notna", "notnull"):
        return column in used
    return (isinstance(term, ast.Compare) and isinstance(term.ops[0], (ast.Gt, ast.NotEq))
            and _const(term.comparators[0], (int, float)) and term.comparators[0].value == 0)


def _merge(filters: list[tuple[int, Filter]]) -> list[Filter]:
    """One filter per column and part. Two wanted values in different places (2016 there, 2017
    here) are both wanted; two limits are a range."""
    out: dict[tuple[str, str], tuple[set[int], Filter]] = {}
    for group, f in filters:
        key = (f.column, f.part)
        if key not in out:
            out[key] = ({group}, f)
            continue
        groups, old = out[key]
        if f.source == old.source:
            continue
        both = old.equal and f.equal and group not in groups
        together = both or group in groups
        source = (f"({old.source}) {'|' if both else '&'} ({f.source})"
                  if together and old.source and f.source else "")      # two limits in two places: unclear
        texts = [x.text or ", ".join(sorted(x.values_shown)) for x in (old, f)]
        text = "" if both or not all(texts) else (" and " if group in groups else "; ").join(dict.fromkeys(texts))
        out[key] = (groups | {group}, replace(
            old, values=old.values | f.values, values_shown=old.values_shown | f.values_shown,
            equal=both, source=source, text=text))
    return [f for _, f in out.values()]


def read(code: str, types: dict[str, str], limits: Limits | None = None) -> Reading:
    """`types`: column name -> text | number | date | ..., `limits`: first and last dates, from the profile."""
    out = Reading()
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError, RecursionError):
        return out
    resolve, conditions, in_masks, counted = _Resolver(types), [], [], []
    out.constants = {str(c).casefold() for c in _constants(tree)}
    for s in _statements(tree.body):
        resolve.new_columns(s)
        parts = [s] if not hasattr(s, "body") else [n for n in ast.iter_child_nodes(s) if isinstance(n, ast.expr)]
        for n in (n for p in parts for n in ast.walk(p)):
            if isinstance(n, ast.Subscript):
                mask = n.slice.elts[0] if isinstance(n.slice, ast.Tuple) and n.slice.elts else n.slice
                if isinstance(mask, ast.Slice) and (between := _date_slice(resolve(n.value), resolve(mask), types)):
                    conditions.append((between, True))
                elif not isinstance(mask, (ast.Constant, ast.List, ast.Slice)):
                    base = resolve(n.value)
                    rows = base.value if isinstance(base, ast.Attribute) and base.attr == "loc" else base
                    real = resolve.is_rows(rows)
                    conditions.append((resolve.lambda_body(mask, _whole_or_not(resolve, rows) if real else rows), real))
                    in_masks.append(mask)
                _limit(n, out)
            elif isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute):
                _call(n, resolve, types, out)
                if (mask := _count_of(n)) is not None and _columns(cond := resolve(mask)):
                    counted.append(cond)
                    in_masks.append(mask)
            elif isinstance(n, ast.Attribute) and n.attr in ("idxmax", "idxmin"):
                out.picks_one = True
        resolve.remember(s)
    masked = {id(x) for m in in_masks for x in ast.walk(m)}
    named = {x.id for m in in_masks for x in ast.walk(m) if isinstance(x, ast.Name) and x.id != "df"}
    used = {n.value for s in tree.body
            if not (isinstance(s, ast.Assign) and isinstance(s.targets[0], ast.Name) and s.targets[0].id in named)
            for n in ast.walk(s) if _const(n, str) and id(n) not in masked}
    found: list[tuple[int, Filter]] = []
    fix = _Constants(limits or {})
    shares = counted and any(isinstance(n, ast.Div) for n in ast.walk(tree))
    if shares:         # "how many of them were late, in percent": the late ones are counted, not selected
        common = set.intersection(*({ast.unparse(t) for t in _terms(c)} for c in counted)) if len(counted) > 1 else set()
        counted = [[t for t in _terms(c) if ast.unparse(t) in common or types.get(_columns(t)[0] if _columns(t) else "") == "date"]
                   for c in counted]
    groups = [(_terms(c), real) for c, real in conditions] + [(c if shares else _terms(c), True) for c in counted]
    for i, (terms, real) in enumerate(groups):
        found += [(i, f) for f in _filters_of([fix.visit(copy.deepcopy(t)) for t in terms], types, used, real)]
    out.filters = _merge(_pairs(_join_ranges(found)))
    return out


class _Constants(ast.NodeTransformer):
    """Writes "the latest date minus two months" as the date it is."""

    def __init__(self, limits: Limits) -> None:
        self.limits = limits

    def visit_Compare(self, n: ast.Compare) -> ast.AST:
        if len(n.ops) == 1 and not _columns(n.left) and _columns(n.comparators[0]) and type(n.ops[0]) in _MIRROR:
            n = ast.Compare(n.comparators[0], [_MIRROR[type(n.ops[0])]()], [n.left])       # 2017 == year
        n.comparators = [fixed(c, self.limits) for c in n.comparators]
        return n

    def visit_Call(self, n: ast.Call) -> ast.AST:
        if isinstance(n.func, ast.Attribute) and n.func.attr in TESTS:
            n.args = [type(a)([fixed(e, self.limits) for e in a.elts], *([a.ctx] if hasattr(a, "ctx") else []))
                      if isinstance(a, (ast.List, ast.Tuple, ast.Set)) else fixed(a, self.limits) for a in n.args]
        return n


_MIRROR = {ast.Eq: ast.Eq, ast.NotEq: ast.NotEq, ast.Lt: ast.Gt, ast.LtE: ast.GtE, ast.Gt: ast.Lt, ast.GtE: ast.LtE}


def _whole_or_not(resolve: _Resolver, rows: ast.AST) -> ast.Name:
    table = _df()
    table.whole = resolve.is_whole(rows)
    return table


def _count_of(n: ast.Call) -> ast.expr | None:
    """The condition whose rows are counted: mask.sum(), np.sum(mask), (a & b).astype(int).sum()"""
    if n.func.attr not in ("sum", "count_nonzero") or n.keywords or len(n.args) > 1:
        return None
    if n.args:
        module = isinstance(n.func.value, ast.Name) and n.func.value.id == "np"
        mask = n.args[0] if module else None
    else:
        mask = n.func.value
    if isinstance(mask, ast.Call) and isinstance(mask.func, ast.Attribute) and mask.func.attr == "astype":
        mask = mask.func.value
    return mask if isinstance(mask, (ast.Name, ast.Compare, ast.BinOp, ast.Call)) else None


def _date_slice(base: ast.expr, s: ast.Slice, types: dict[str, str]) -> ast.expr | None:
    """df.set_index('Day').loc['2025-01':'2025-03'] as a condition on the date column."""
    ends = [span(e) if e else None for e in (s.lower, s.upper)]
    if not any(ends) or s.step or any(e and not x for e, x in zip((s.lower, s.upper), ends, strict=True)):
        return None
    days = [c for c, t in types.items() if t == "date"]
    inside = [c.value for c in ast.walk(base) if _const(c, str) and c.value in days]
    name = next(iter(inside or (days if len(days) == 1 else [])), None)
    if name is None:
        return None
    parts = [f"(df[{name!r}] >= pd.Timestamp('{ends[0][0].date()}'))"] if ends[0] else []
    if ends[1]:
        parts.append(f"(df[{name!r}] < pd.Timestamp('{ends[1][1].date() + dt.timedelta(days=1)}'))")
    return ast.parse(" & ".join(parts), mode="eval").body


def _filters_of(terms: list[ast.expr], types: dict[str, str], used: set[str], rows: bool = True) -> list[Filter]:
    """`rows`: the condition picks rows of the file, not of a summary."""
    out: list[Filter] = []
    kinds: dict[tuple, list[ast.expr]] = {}                  # in the order of the code
    for i, t in enumerate(terms):
        columns = _columns(t)
        if columns and rows and _is_calculated(t) and not _technical(t, columns[0], used):
            kinds[(columns[0], "calculated", i)] = [t]
        if not columns or not _selects_rows(t) or _technical(t, columns[0], used):
            continue
        c = columns[0]
        part = _part(t, types.get(c, ""))
        if part == "date" and any(_bounds(t)):
            kinds.setdefault((c, "range"), []).append(t)
        elif part in ("year", "month", "quarter"):
            kinds.setdefault((c, part), []).append(t)
        else:
            kinds[(c, part, i)] = [t]
    for (c, kind, *_), ts in kinds.items():
        if kind == "range":
            out += _by_calendar(c, ts) or [_range(c, ts)]
        elif kind == "calculated":
            out.append(Filter(c, "value", frozenset(), "", False, frozenset(), CALCULATED))
        elif kind in ("year", "month", "quarter"):
            out += _calendar_part(c, kind, ts)
        else:
            out.append(_plain(c, kind, ts[0]))
    return out


def _is_calculated(node: ast.expr) -> bool:
    """df['Region'] == the best region of a summary: rows are selected, but the code finds the value."""
    if isinstance(node, ast.Compare) and len(node.ops) == 1 and isinstance(node.ops[0], ast.Eq):
        left, right = node.left, node.comparators[0]
    elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "isin" and node.args:
        left, right = node.func.value, node.args[0]
    else:
        return False

    def summary(n: ast.AST) -> bool:
        return any(isinstance(x, ast.Attribute) and x.attr in SUMMARY for x in ast.walk(n))
    return bool(_columns(left)) and not summary(left) and summary(right)


def _range(column: str, terms: list[ast.expr]) -> Filter:
    lows, highs = zip(*map(_bounds, terms), strict=True)
    low, high = max((d for d in lows if d), default=None), min((d for d in highs if d), default=None)
    return Filter(column, "date", frozenset(str(v) for t in terms for v in _constants(t) if v != column),
                  " & ".join(f"({_source(t)})" for t in terms) if all(map(_source, terms)) else "",
                  False, frozenset(), range_text(low, high))


def _pairs(found: list[tuple[int, Filter]]) -> list[tuple[int, Filter]]:
    """October to December 2016 and January to March 2017: listing years and months separately would
    also promise January 2016. Such periods become one filter that names each of them."""
    out = list(found)
    for column in {f.column for _, f in found}:
        groups: dict[int, dict[str, Filter]] = {}
        for i, f in found:
            if f.column == column:
                groups.setdefault(i, {})[f.part] = f
        full = {i: g for i, g in groups.items() if set(g) <= {"year", "month"} and "year" in g and all(f.equal and f.source for f in g.values())}
        years = {g["year"].values for g in full.values()}
        months = {g["month"].values if "month" in g else None for g in full.values()}
        if len(full) != len(groups) or len(years) < 2 or len(months) < 2:
            continue
        texts, sources = [], []
        for g in sorted(full.values(), key=lambda g: sorted(g["year"].values)):
            names = [", ".join(sorted(g[p].values_shown)) for p in ("month", "year") if p in g]
            texts.append(" ".join(names))
            sources.append("(" + " & ".join(f"({f.source})" for f in g.values()) + ")")
        out = [(i, f) for i, f in out if f.column != column]
        out.append((min(full), Filter(column, "date", frozenset(v for y in years for v in y), " | ".join(dict.fromkeys(sources)),
                                      False, frozenset(), "; ".join(dict.fromkeys(texts)))))
    return out


def _join_ranges(found: list[tuple[int, Filter]]) -> list[tuple[int, Filter]]:
    """d = df[date >= a]; d = d[d.date < b] is one range, although written in two steps."""
    out = []
    half: dict[str, list[tuple[int, Filter]]] = {}
    for i, f in found:
        (half.setdefault(f.column, []) if f.part == "date" and f.source else out).append((i, f))
    for column, every in half.items():
        fs = [(i, f) for i, f in every if f.text and all(any(_bounds(t)) for t in _terms(ast.parse(f.source, mode="eval").body))]
        out += [x for x in every if x not in fs]
        if not fs:
            continue
        terms = list({ast.unparse(t): t for _, f in fs for t in _terms(ast.parse(f.source, mode="eval").body)}.values())
        if whole := _by_calendar(column, terms):
            out += [(fs[0][0], f) for f in whole]
        else:
            lows, highs = zip(*map(_bounds, terms), strict=True)
            one = sum(map(bool, lows)) <= 1 and sum(map(bool, highs)) <= 1
            out += [(fs[0][0], _range(column, terms))] if one else fs
    return out


def _limit(n: ast.Subscript, out: Reading) -> None:
    if isinstance(n.value, ast.Attribute) and n.value.attr == "iloc":
        s = n.slice
        if isinstance(s, ast.Slice) and s.lower is None and s.upper is not None and _const(s.upper, int):
            out.limits.add(s.upper.value)
        elif _const(s, int):
            out.picks_one = True


def _call(n: ast.Call, resolve: _Resolver, types: dict[str, str], out: Reading) -> None:
    name = n.func.attr
    if name in ("drop_duplicates", "duplicated", "nunique", "unique"):
        table = resolve(n.func.value)
        part = any(isinstance(x, ast.Subscript) and isinstance(x.slice, (ast.List, ast.Constant)) for x in ast.walk(table))
        part = part or bool(n.args) or any(k.arg == "subset" for k in n.keywords)
        if name == "drop_duplicates" and resolve.is_rows(table) and not part:
            out.copies = "removed"
        elif out.copies != "removed":
            out.copies = ""                 # a customer is counted once, however many rows there are
    if name in ("head", "nlargest", "nsmallest", "tail"):
        size = [a.value for a in [*n.args, *(k.value for k in n.keywords)] if _const(a, int)]
        out.limits |= set(size[:1])
        out.picks_one |= size[:1] == [1]
    elif name in ("groupby", "pivot_table", "crosstab", "resample", "Grouper"):
        keys = [*n.args[:1 if name != "crosstab" else 2],
                *(k.value for k in n.keywords if k.arg in ("by", "index", "columns", "key", "level"))]
        for key in (e for k in keys for e in (k.elts if isinstance(k, (ast.List, ast.Tuple)) else [k])):
            node = resolve(key)
            if _const(node, str):
                node = resolve.derived.get(node.value) or (_column(node.value) if node.value in types else node)
            for c in _columns(node):
                kind = types.get(c, "")
                out.groups.add((c, _group_part(node) if kind == "date" else "value"))


def _group_part(node: ast.AST) -> str:
    part = _part(node, "date")
    if part == "date":
        codes = {str(c)[:1].upper() for c in _constants(node) if len(str(c)) <= 2}
        return "year" if codes & {"Y", "A"} else "month"
    return part
