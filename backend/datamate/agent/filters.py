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

MAX_NODES = 400
SAME_ROWS = {"copy", "sort_values", "drop_duplicates", "dropna", "reset_index", "assign", "convert_dtypes"}
PARTS = {"year": "year", "isocalendar": "date", "month": "month", "month_name": "month",
         "quarter": "month", "day": "day", "day_name": "weekday", "dayofweek": "weekday", "weekday": "weekday"}
SUMMARY = {"groupby", "merge", "pivot_table", "crosstab", "unstack", "value_counts", "agg", "idxmax", "idxmin"}
TESTS = {"isin", "between", "contains", "startswith", "endswith", "match", "fullmatch", "eq", "ne", "gt", "ge",
         "lt", "le", "isna", "isnull", "notna", "notnull"}
MODULES = {"df", "pd", "np", "datetime", "math", "statistics", "timedelta", "date"}
COMPARE = {ast.Eq: "==", ast.NotEq: "!=", ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">="}


@dataclass(frozen=True)
class Filter:
    column: str
    part: str                       # value | year | month | day | weekday | date (a range of dates)
    values: frozenset[str]          # its constants as lower-case text
    source: str                     # the condition on `df`, or '' if it can't be repeated
    equal: bool = True              # == or isin: a list of wanted values

    @property
    def label(self) -> str:
        if self.equal and self.values:
            return f"{self.column}: {', '.join(sorted(self.values_shown))}"
        text = self.source.replace(f"df['{self.column}']", self.column) or "a condition"
        return f"{self.column}: {' '.join(text.split())[:120]}"

    values_shown: frozenset[str] = field(default=frozenset(), compare=False)


@dataclass
class Reading:
    filters: list[Filter] = field(default_factory=list)
    groups: set[tuple[str, str]] = field(default_factory=set)
    constants: set[str] = field(default_factory=set)
    limits: set[int] = field(default_factory=set)       # head(3), nlargest(3), iloc[:3]
    picks_one: bool = False                             # idxmax, head(1), iloc[0]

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

    def visit_Name(self, n: ast.Name) -> ast.AST:
        return copy.deepcopy(self.names[n.id]) if n.id in self.names else n

    def _col(self, base: ast.AST, name: str) -> ast.AST | None:
        if name in self.derived:
            return copy.deepcopy(self.derived[name])
        if name in self.types and (self.is_rows(base) or self.types[name] not in ("number", "integer")):
            return _column(name)       # a group's key means the same as the column of the rows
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
        elif isinstance(target, ast.Name) and target.id != "df":
            self.names[target.id] = _df() if self.is_rows(value) else value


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
    return isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "isin"


def _date(node: ast.AST) -> dt.date | None:
    """'2017-01-01', pd.Timestamp('2017-01-01'), pd.Timestamp(2017, 1, 1)"""
    if isinstance(node, ast.Call):
        args = node.args + [k.value for k in node.keywords]
        if len(args) == 3 and all(_const(a, int) for a in args):
            try:
                return dt.date(*(a.value for a in args))
            except ValueError:
                return None
        node = args[0] if len(args) == 1 else node
    if _const(node, str) and re.fullmatch(r"\d{4}-\d\d-\d\d( [\d:.]+)?", node.value):
        try:
            return dt.date.fromisoformat(node.value[:10])
        except ValueError:
            return None
    return None


def _bounds(node: ast.expr) -> tuple[dt.date | None, dt.date | None]:
    """First and last day a condition allows; None where it says nothing."""
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "between" \
            and len(node.args) == 2 and not node.keywords:
        return _date(node.args[0]), _date(node.args[1])
    if isinstance(node, ast.Compare) and len(node.ops) == 1:
        op, right = COMPARE.get(type(node.ops[0])), node.comparators[0]
        day = _date(right)
        if day and op in (">=", ">"):
            return day + dt.timedelta(days=op == ">"), None
        if day and op in ("<=", "<"):
            return None, day - dt.timedelta(days=op == "<")
        if op == "==" and _const(right, str) and (m := re.fullmatch(r"(\d{4})(?:-(\d\d)|-?Q([1-4]))?", right.value)):
            y, first = int(m[1]), int(m[2] or (int(m[3]) * 3 - 2 if m[3] else 1))
            last = first if m[2] else first + 2 if m[3] else 12
            if 1 <= first <= 12:
                return dt.date(y, first, 1), dt.date(y, last, calendar.monthrange(y, last)[1])
    return None, None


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
    shown = calendar.month_name[a] + ("" if a == b else f"–{calendar.month_name[b]}")
    return Filter(column, "month", frozenset(map(str, range(a, b + 1))),
                  f"df[{column!r}].dt.month.between({a}, {b})", True, frozenset({shown}))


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
        out[key] = (groups | {group}, replace(
            old, values=old.values | f.values, values_shown=old.values_shown | f.values_shown,
            equal=both, source=source))
    return [f for _, f in out.values()]


def read(code: str, types: dict[str, str]) -> Reading:
    """`types`: column name -> text | number | date | ..., from the profile."""
    out = Reading()
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError, RecursionError):
        return out
    resolve, conditions, in_masks = _Resolver(types), [], []
    out.constants = {str(c).casefold() for c in _constants(tree)}
    for s in _statements(tree.body):
        resolve.new_columns(s)
        parts = [s] if not hasattr(s, "body") else [n for n in ast.iter_child_nodes(s) if isinstance(n, ast.expr)]
        for n in (n for p in parts for n in ast.walk(p)):
            if isinstance(n, ast.Subscript):
                mask = n.slice.elts[0] if isinstance(n.slice, ast.Tuple) and n.slice.elts else n.slice
                if not isinstance(mask, (ast.Constant, ast.List, ast.Slice)):
                    base = resolve(n.value)
                    rows = base.value if isinstance(base, ast.Attribute) and base.attr == "loc" else base
                    conditions.append(resolve.lambda_body(mask, _df() if resolve.is_rows(rows) else rows))
                    in_masks.append(mask)
                _limit(n, out)
            elif isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute):
                _call(n, resolve, types, out)
            elif isinstance(n, ast.Attribute) and n.attr in ("idxmax", "idxmin"):
                out.picks_one = True
        resolve.remember(s)
    masked = {id(x) for m in in_masks for x in ast.walk(m)}
    named = {m.id for m in in_masks if isinstance(m, ast.Name)}
    used = {n.value for s in tree.body
            if not (isinstance(s, ast.Assign) and isinstance(s.targets[0], ast.Name) and s.targets[0].id in named)
            for n in ast.walk(s) if _const(n, str) and id(n) not in masked}
    found: list[tuple[int, Filter]] = []
    for i, mask in enumerate(conditions):
        found += [(i, f) for f in _filters_of(_terms(mask), types, used)]
    out.filters = _merge(_join_ranges(found))
    return out


def _filters_of(terms: list[ast.expr], types: dict[str, str], used: set[str]) -> list[Filter]:
    out, dates = [], {}
    for t in terms:
        columns = _columns(t)
        if not columns or not _selects_rows(t) or _technical(t, columns[0], used):
            continue
        c = columns[0]
        part = _part(t, types.get(c, ""))
        if part == "date" and any(_bounds(t)):
            dates.setdefault(c, []).append(t)
            continue
        limits = [v for v in _constants(t) if isinstance(v, int)]
        if part == "month" and ".dt.month.between(" in ast.unparse(t) and len(limits) == 2 \
                and 1 <= limits[0] <= limits[1] <= 12:
            out.append(_months(c, *limits))
            continue
        shown = [str(v) for v in _constants(t) if v not in columns]
        out.append(Filter(c, part, frozenset(v.casefold() for v in shown), _source(t), _is_equal(t),
                          frozenset(shown)))
    for c, ts in dates.items():
        whole = _by_calendar(c, ts)
        out += whole or [Filter(c, "date", frozenset(str(v) for t in ts for v in _constants(t) if v != c),
                                " & ".join(f"({_source(t)})" for t in ts) if all(map(_source, ts)) else "",
                                False)]
    return out


def _join_ranges(found: list[tuple[int, Filter]]) -> list[tuple[int, Filter]]:
    """d = df[date >= a]; d = d[d.date < b] is one range, although written in two steps."""
    out = []
    half: dict[str, list[tuple[int, Filter]]] = {}
    for i, f in found:
        (half.setdefault(f.column, []) if f.part == "date" and f.source else out).append((i, f))
    for column, fs in half.items():
        terms = list({ast.unparse(t): t for _, f in fs for t in _terms(ast.parse(f.source, mode="eval").body)}.values())
        if whole := _by_calendar(column, terms):
            out += [(fs[0][0], f) for f in whole]
        else:
            lows, highs = zip(*map(_bounds, terms), strict=True)
            one = sum(map(bool, lows)) <= 1 and sum(map(bool, highs)) <= 1
            out += [(fs[0][0] if one else i, f) for i, f in fs]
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
