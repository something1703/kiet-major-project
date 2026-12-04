"""Reading import workbooks and normalising their cells (Phase 1 step 7).

A workbook has an "Instructions" sheet and one data sheet. Row 1 of the data sheet holds the column headers (matched
without regard to case or spacing); every later non-empty row is a record. The same Column list builds the template
(templates.py), so the template and the importer cannot disagree.
"""

import io
import re
import zipfile
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from openpyxl import load_workbook

MAX_ROWS = 10_000


class CellError(ValueError):
    """A cell that cannot be used; the message says what to put there instead."""


@dataclass(frozen=True)
class Column:
    key: str
    header: str
    required: bool
    help: str
    example: str


@dataclass
class SheetRow:
    number: int  # as Excel shows it
    values: dict[str, Any]


@dataclass
class Sheet:
    rows: list[SheetRow] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)


def _header_key(value: object) -> str:
    return re.sub(r"[^a-z0-9]", "", str(value or "").lower())


def read_sheet(data: bytes, columns: list[Column], sheet_name: str) -> Sheet:
    """The records in the workbook, or file-level problems (not a workbook, missing columns, too many rows)."""
    sheet = Sheet()
    if not data.startswith(b"PK"):
        sheet.problems.append("This file isn't an Excel workbook (.xlsx). Download the template, fill it in and upload that.")
        return sheet
    try:
        workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except (zipfile.BadZipFile, KeyError, ValueError, OSError):
        sheet.problems.append("This Excel file couldn't be opened. Save it again as .xlsx and upload it again.")
        return sheet
    try:
        names = {_header_key(name): name for name in workbook.sheetnames}
        name = names.get(_header_key(sheet_name)) or next((n for n in workbook.sheetnames if _header_key(n) != "instructions"), None)
        if name is None:
            sheet.problems.append(f'The workbook has no "{sheet_name}" sheet.')
            return sheet
        rows = workbook[name].iter_rows(values_only=True)
        header = next(rows, None) or ()
        positions = {_header_key(cell): index for index, cell in enumerate(header) if cell is not None}
        wanted = {column.key: positions.get(_header_key(column.header)) for column in columns}
        missing = [column.header for column in columns if column.required and wanted[column.key] is None]
        if missing:
            sheet.problems.append(f"These columns are missing from row 1: {', '.join(missing)}. Use the template's headers.")
            return sheet
        for number, values in enumerate(rows, start=2):
            if not any(value not in (None, "") for value in values):
                continue
            if len(sheet.rows) >= MAX_ROWS:
                sheet.problems.append(f"The sheet has more than {MAX_ROWS:,} rows. Split it into smaller files.")
                return sheet
            record = {key: (values[index] if index is not None and index < len(values) else None) for key, index in wanted.items()}
            sheet.rows.append(SheetRow(number=number, values=record))
    finally:
        workbook.close()
    if not sheet.rows and not sheet.problems:
        sheet.problems.append("The sheet has no rows under the headers.")
    return sheet


# ---------- Cells ----------


def text(value: object) -> str | None:
    """Trimmed text with single spaces; numbers Excel stored as numbers come back as whole-number text."""
    if value is None:
        return None
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    cleaned = re.sub(r"\s+", " ", str(value)).strip()
    return cleaned or None


def required(value: object, what: str) -> str:
    cleaned = text(value)
    if cleaned is None:
        raise CellError(f"Enter the {what}.")
    return cleaned


def person_name(value: object) -> str:
    """Trimmed; title-cased only when typed in capitals ("R. K. SHARMA" → "R. K. Sharma"), otherwise left as typed."""
    name = required(value, "name")
    if len(name) > 200:
        raise CellError("The name is longer than 200 characters.")
    if name.isupper():
        name = name.title()
    return name


def email(value: object, domain: str) -> str:
    address = required(value, "email").lower()
    if not re.fullmatch(r"[a-z0-9._%+'-]+@[a-z0-9.-]+", address):
        raise CellError(f"{address!r} is not an email address.")
    if not address.endswith("@" + domain):
        raise CellError(f"Use the person's KIET email (ending in @{domain}), not {address}.")
    return address


def phone(value: object) -> str | None:
    """+91 and 10 digits, or blank. Accepts spaces, dashes, brackets, a leading 0, 91 or +91."""
    raw = text(value)
    if raw is None:
        return None
    digits = re.sub(r"\D", "", raw)
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) != 10:
        raise CellError(f"{raw!r} is not a 10-digit Indian mobile number. Leave it blank if you don't have it.")
    return "+91" + digits


def identifier(value: object, what: str, max_length: int = 32) -> str:
    """Roll and employee numbers: no spaces, upper case."""
    cleaned = required(value, what).replace(" ", "").upper()
    if len(cleaned) > max_length:
        raise CellError(f"The {what} is longer than {max_length} characters.")
    return cleaned


def code(value: object, what: str = "department code") -> str:
    cleaned = required(value, what).upper()
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9()&/-]{0,15}", cleaned):
        raise CellError(f"{cleaned!r} is not a valid {what}: up to 16 letters, digits or - ( ) & /.")
    return cleaned


def year(value: object) -> int:
    raw = required(value, "admission year")
    if not raw.isdigit() or not 2000 <= int(raw) <= 2100:
        raise CellError(f"{raw!r} is not a year. Enter the admission year, e.g. 2024.")
    return int(raw)


def one_of(value: object, what: str, allowed: dict[str, str]) -> str:
    """`allowed` maps what people may type (lower case, no spaces) to the stored value."""
    raw = required(value, what)
    stored = allowed.get(re.sub(r"[\s_-]", "", raw.lower()))
    if stored is None:
        raise CellError(f"{raw!r} is not a {what}. Use one of: {', '.join(sorted({word for word in allowed.values() if word}))}.")
    return stored


Normaliser = Callable[[object], Any]
