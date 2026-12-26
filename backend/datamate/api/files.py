"""Uploaded files: size, real type and zip-bomb checks before anything else opens them.

Only the file's bytes decide what it is. Here nothing is parsed except the zip directory of an
.xlsx file; pandas reads the file later, inside the sandbox.
"""

from __future__ import annotations

import re
import unicodedata
import uuid
import zipfile
import zlib
from collections.abc import AsyncIterator
from pathlib import Path

MB = 1024 * 1024
MAX_UPLOAD = 50 * MB
MAX_UNPACKED = 300 * MB
MAX_RATIO, RATIO_FROM = 200, 20 * MB      # spreadsheets shrink 5 to 20 times, bombs 1000 times
MAX_PARTS = 2000
STORED = re.compile(r"[0-9a-f]{32}\.(csv|xlsx)")
WORKBOOK = b"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"
KNOWN = {b"PK\x03\x04": "a zip or Excel file", b"\xd0\xcf\x11\xe0": "an old Excel file (.xls) or a protected one",
         b"%PDF": "a PDF", b"\x89PNG": "an image", b"\xff\xd8\xff": "an image", b"GIF8": "an image",
         b"\x1f\x8b": "a compressed file", b"7z\xbc\xaf": "a compressed file", b"Rar!": "a compressed file",
         b"\x7fELF": "a program", b"MZ": "a program", b"SQLite format": "a database", b"PAR1": "a Parquet file"}


class UploadError(ValueError):
    """The file is refused; the message is safe to show."""

    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


def display_name(name: str) -> str:
    """The user's file name, only ever shown as text."""
    name = re.split(r"[/\\]", unicodedata.normalize("NFC", name))[-1]
    name = "".join(c for c in name if unicodedata.category(c)[0] != "C" or c in "\u200c\u200d")
    return " ".join(name.split())[:150] or "file"


def suffix_of(name: str) -> str:
    suffix = Path(name).suffix.lower()
    if suffix in (".xlsm", ".xltm", ".xlsb"):
        raise UploadError(f"{suffix} files can contain macros and are not accepted. Save the file as .xlsx or .csv.", 415)
    if suffix == ".xls":
        raise UploadError("The old .xls format is not supported. Save the file as .xlsx or .csv.", 415)
    if suffix not in (".csv", ".xlsx"):
        raise UploadError("Only .csv and .xlsx files are accepted.", 415)
    return suffix


async def save_upload(chunks: AsyncIterator[bytes], name: str, folder: Path) -> Path:
    """Write the upload under a random name; it is gone again if anything is wrong with it."""
    suffix = suffix_of(name)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{uuid.uuid4().hex}{suffix}"
    part = path.with_suffix(".part")
    try:
        size = 0
        with part.open("xb") as f:
            async for chunk in chunks:
                size += len(chunk)
                if size > MAX_UPLOAD:
                    raise UploadError("The file is larger than 50 MB.", 413)
                f.write(chunk)
        if not size:
            raise UploadError("The file is empty.")
        check_content(part, suffix)
        part.chmod(0o600)
        part.rename(path)
    finally:
        part.unlink(missing_ok=True)
    return path


def check_content(path: Path, suffix: str) -> None:
    with path.open("rb") as f:
        head = f.read(MB)
    if suffix == ".xlsx":
        return _check_xlsx(path, head)
    kind = next((k for magic, k in KNOWN.items() if head.startswith(magic)), "")
    if kind:
        raise UploadError(f"This is not a CSV file: it is {kind}.", 415)
    wide = head.startswith((b"\xff\xfe", b"\xfe\xff"))               # UTF-16 has zero bytes
    control = sum(head.count(bytes([b])) for b in range(32) if b not in (9, 10, 12, 13))
    if not wide and (b"\0" in head or control > len(head) / 1000 + 1):
        raise UploadError("This is not a CSV file: it contains binary data.", 415)
    if re.match(rb"\s*(\xef\xbb\xbf)?\s*<(!doctype|html|\?xml|table)", head[:500], re.I):
        raise UploadError("This is not a CSV file: it is a web page or XML file.", 415)


def _check_xlsx(path: Path, head: bytes) -> None:
    if head.startswith(b"\xd0\xcf\x11\xe0"):
        raise UploadError("This is a password-protected or old Excel file. Save it as a normal .xlsx file.", 415)
    if not head.startswith(b"PK\x03\x04"):
        raise UploadError("This is not an .xlsx file, whatever its name says.", 415)
    try:
        with zipfile.ZipFile(path) as z:
            parts = z.infolist()
            unpacked, packed = sum(p.file_size for p in parts), sum(p.compress_size for p in parts)
            # zipfile never reads more of a part than its declared size, so these numbers hold
            if len(parts) > MAX_PARTS or unpacked > MAX_UNPACKED or (
                    unpacked > RATIO_FROM and unpacked > MAX_RATIO * max(packed, 1)):
                raise UploadError("This .xlsx file unpacks to far too much data and was refused.", 413)
            names = [p.filename for p in parts]
            if len(set(names)) != len(names) or any(p.flag_bits & 1 for p in parts):
                raise UploadError("This .xlsx file is damaged or encrypted.", 415)
            if any(n.lower().endswith("vbaproject.bin") for n in names):
                raise UploadError("This Excel file contains macros and is not accepted. Save it as .xlsx without macros.", 415)
            with z.open("[Content_Types].xml") as f:
                types = f.read(MB)
    except (zipfile.BadZipFile, KeyError, NotImplementedError, RuntimeError, OSError, EOFError, zlib.error):
        raise UploadError("This is not a readable .xlsx file.", 415) from None
    if b"macroenabled" in types.lower():
        raise UploadError("This Excel file contains macros and is not accepted. Save it as .xlsx without macros.", 415)
    if WORKBOOK not in types:
        raise UploadError("This is not an Excel workbook, whatever its name says.", 415)


def stored_path(folder: Path, stored: str) -> Path:
    if not STORED.fullmatch(stored):
        raise ValueError("not an uploaded file")
    return folder / stored
