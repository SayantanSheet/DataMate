"""Read an untrusted CSV/Excel file into a clean DataFrame.

Runs INSIDE the sandbox, so a malicious file never meets the main process.
Nothing is guessed silently: every choice (encoding, date order, clean-ups) is
returned in `LoadInfo` with its evidence.
"""

from __future__ import annotations

import codecs
import csv
import datetime as dt
import io
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

# Always missing. "NA" is not here: it can be real text (Namibia, North America).
NA_VALUES = ["", "NaN", "nan", "NULL", "null", "N/A", "#N/A"]
# Missing only when the rest of the column is numeric or a date.
SOFT_NA = {"NA", "None", "none", "-", "--"}
CODE_NAME = re.compile(r"\b(postal|post ?code|postcode|zip|pin ?code|phone|mobile|telephone)\b", re.I)
SPACES = re.compile("[\u00a0\u2007\u202f\u200b\ufeff]")
NUMBER = re.compile(r"[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?")
# 1,234.50 and the Indian 1,23,456.50, with an optional currency sign or %
MONEY = re.compile(r"[+-]?[$€£₹৳]?\s?[+-]?(\d{1,3}(,\d{2,3})*,\d{3}|\d+)(\.\d+)?\s?%?")
SLASH_DATE = re.compile(r"\d{1,2}([/.-])\d{1,2}\1(\d{4}|\d{2})( \d{1,2}:\d{2}(:\d{2})?)?")
OTHER_DATE_FORMATS = [
    "%Y-%m-%d", "%Y/%m/%d", "%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S",
    "%d %b %Y", "%d %B %Y", "%d-%b-%Y", "%d-%b-%y", "%b %d, %Y", "%B %d, %Y",
]


class LoadError(ValueError):
    """The file can't be read; the message is safe to show to the user."""


@dataclass
class LoadOptions:
    encoding: str | None = None
    sheet: str | None = None
    # column name -> "day_first" | "month_first", to settle ambiguous dates
    date_order: dict[str, str] = field(default_factory=dict)


@dataclass
class LoadInfo:
    kind: str = "csv"
    encoding: str | None = None
    encoding_evidence: str = ""
    delimiter: str | None = None
    sheet: str | None = None
    date_formats: dict[str, str] = field(default_factory=dict)
    ambiguous_dates: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def detect_encoding(raw: bytes) -> tuple[str, str]:
    """(encoding, evidence). Order: byte-order mark, strict UTF-8, Windows-1252, latin-1."""
    for bom, name in ((codecs.BOM_UTF8, "utf-8-sig"), (codecs.BOM_UTF16_LE, "utf-16"),
                      (codecs.BOM_UTF16_BE, "utf-16")):
        if raw.startswith(bom):
            return name, "the file starts with a byte-order mark"
    try:
        raw.decode("utf-8")
        return "utf-8", "every byte is valid UTF-8"
    except UnicodeDecodeError as e:
        bad = f"not UTF-8 (byte 0x{raw[e.start]:02x} at position {e.start})"
    c1 = sum(0x80 <= b <= 0x9F for b in raw)
    if c1:
        try:
            raw.decode("cp1252")
            return "cp1252", (f"{bad}; {c1} bytes in 0x80-0x9F are printable characters in "
                              "Windows-1252 but control characters in latin-1")
        except UnicodeDecodeError:
            return "latin-1", f"{bad}; some bytes are undefined in Windows-1252"
    return "latin-1", f"{bad}; no bytes in 0x80-0x9F, where latin-1 and Windows-1252 differ"


def detect_delimiter(text: str) -> str:
    """The delimiter that splits the first rows into the most equal-sized columns."""
    sample = "".join(text.splitlines(keepends=True)[:50])
    best, best_cols = ",", 1
    for d in ",;\t|":
        try:
            widths = [len(r) for r in csv.reader(io.StringIO(sample), delimiter=d) if r]
        except csv.Error:
            continue
        if widths and widths[0] > best_cols and widths.count(widths[0]) >= 0.9 * len(widths):
            best, best_cols = d, widths[0]
    return best


def _parses(s: pd.Series, fmt: str) -> pd.Series | None:
    out = pd.to_datetime(s, format=fmt, errors="coerce")
    return out if out.notna().all() else None


def _date_column(name: str, s: pd.Series, opts: LoadOptions, info: LoadInfo) -> pd.Series | None:
    """`s` has no missing values. None = not a date column (or an ambiguous one)."""
    first = str(s.iloc[0])
    m = SLASH_DATE.fullmatch(first)
    if not m:
        for fmt in OTHER_DATE_FORMATS:
            if _parses(s.iloc[:1], fmt) is not None and (out := _parses(s, fmt)) is not None:
                info.date_formats[name] = fmt
                return out
        return None
    sep, year = m[1], "%Y" if len(m[2]) == 4 else "%y"
    clock = "" if not m[3] else (" %H:%M:%S" if m[4] else " %H:%M")
    day_f = f"%d{sep}%m{sep}{year}{clock}"
    month_f = f"%m{sep}%d{sep}{year}{clock}"
    day, month = _parses(s, day_f), _parses(s, month_f)
    if day is not None and month is not None and not day.equals(month):
        choice = opts.date_order.get(name)
        if choice not in ("day_first", "month_first"):
            info.ambiguous_dates.append(name)
            info.notes.append(f"'{name}': every date fits both day-first and month-first, "
                              "so it was kept as text until you choose")
            return None
        out, fmt = (day, day_f) if choice == "day_first" else (month, month_f)
    elif day is not None:
        out, fmt = day, day_f
    elif month is not None:
        out, fmt = month, month_f
    else:
        info.notes.append(f"'{name}' looks like dates, but no single format fits every row; "
                          "kept as text")
        return None
    info.date_formats[name] = fmt
    return out


def _number_column(name: str, s: pd.Series, info: LoadInfo) -> pd.Series | None:
    """`s` has no missing values. None = not a number column."""
    if s.map(lambda v: bool(NUMBER.fullmatch(v))).all():
        return pd.to_numeric(s)
    if s.map(lambda v: bool(MONEY.fullmatch(v))).all():
        percent = s.str.endswith("%")
        if percent.any() and not percent.all():
            return None
        info.notes.append(f"'{name}': removed currency signs, commas or % to read numbers"
                          + (" (12% is stored as 12)" if percent.any() else ""))
        return pd.to_numeric(s.str.replace(r"[$€£₹৳,%\s]", "", regex=True))
    return None


def _clean_text(name: str, s: pd.Series, info: LoadInfo) -> pd.Series:
    present = s.dropna()
    odd = int(present.str.contains(SPACES).sum())
    if odd:
        info.notes.append(f"'{name}': replaced special (non-breaking) spaces in {odd} rows")
    return s.str.replace(SPACES, " ", regex=True).str.strip().replace("", None)


def _type_column(name: str, s: pd.Series, opts: LoadOptions, info: LoadInfo) -> pd.Series:
    s = _clean_text(name, s, info)
    values = s.dropna()
    if values.empty:
        return s
    if CODE_NAME.search(name):
        lengths = values.str.len()
        usual = int(lengths.mode().iloc[0])
        short = int((lengths == usual - 1).sum())
        if values.str.fullmatch(r"\d+").all() and short:
            info.notes.append(f"'{name}': kept as text; {short} values have {usual - 1} digits "
                              f"instead of {usual}, probably a lost leading zero")
        return s
    if values.str.fullmatch(r"0\d+").any():   # codes such as 00123
        return s
    hard = values[~values.isin(SOFT_NA)]
    if hard.empty:
        return s
    typed = _number_column(name, hard, info)
    if typed is None:
        typed = _date_column(name, hard, opts, info)
    if typed is None:
        return s
    if len(hard) < len(values):
        info.notes.append(f"'{name}': {len(values) - len(hard)} placeholders such as 'NA' or '-' "
                          "read as missing")
    return typed.reindex(s.index)


def _cell_text(v: Any) -> Any:
    if v is None or (isinstance(v, float) and pd.isna(v)) or v is pd.NaT:
        return None
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def _excel_column(name: str, s: pd.Series, opts: LoadOptions, info: LoadInfo) -> pd.Series:
    values = s.dropna()
    if not CODE_NAME.search(name) and len(values):
        if values.map(lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)).all():
            return pd.to_numeric(s)
        if values.map(lambda v: isinstance(v, (dt.datetime, dt.date))).all():
            info.date_formats[name] = "Excel date"
            return pd.to_datetime(s)
    return _type_column(name, s.map(_cell_text).astype(object), opts, info)


def sheet_names(path: str | Path) -> list[str]:
    """Sheets of an Excel workbook, [] for a text file."""
    if Path(path).suffix.lower() != ".xlsx":
        return []
    with pd.ExcelFile(path, engine="openpyxl") as book:
        return [str(n) for n in book.sheet_names]


def load(path: str | Path, opts: LoadOptions | None = None) -> tuple[pd.DataFrame, LoadInfo]:
    path, opts, info = Path(path), opts or LoadOptions(), LoadInfo()
    if path.suffix.lower() == ".xlsx":
        info.kind = "excel"
        book = pd.ExcelFile(path, engine="openpyxl")
        if opts.sheet and opts.sheet not in book.sheet_names:
            raise LoadError(f"no sheet named {opts.sheet!r}; sheets: {book.sheet_names}")
        info.sheet = opts.sheet or book.sheet_names[0]
        if len(book.sheet_names) > 1 and not opts.sheet:
            info.notes.append(f"used the first sheet; all sheets: {book.sheet_names}")
        df = book.parse(info.sheet, dtype=object)
        convert = _excel_column
    else:
        raw = path.read_bytes()
        if not raw.strip():
            raise LoadError("the file is empty")
        if opts.encoding:
            info.encoding, info.encoding_evidence = opts.encoding, "chosen by the user"
        else:
            info.encoding, info.encoding_evidence = detect_encoding(raw)
        try:
            text = raw.decode(info.encoding)
        except (UnicodeDecodeError, LookupError) as e:
            raise LoadError(f"can't decode the file as {info.encoding}: {e}") from None
        info.delimiter = detect_delimiter(text)
        try:
            df = pd.read_csv(io.StringIO(text), sep=info.delimiter, dtype=str,
                             keep_default_na=False, na_values=NA_VALUES)
        except (pd.errors.ParserError, pd.errors.EmptyDataError) as e:
            raise LoadError(f"not a valid CSV file: {e}") from None
        convert = _type_column
    if df.empty:
        raise LoadError("the file has a header but no rows")
    df.columns = [SPACES.sub(" ", str(c)).strip() for c in df.columns]
    if not df.columns.is_unique:
        raise LoadError("two columns have the same name")
    df = pd.DataFrame({c: convert(c, df[c], opts, info) for c in df.columns})
    return df, info
