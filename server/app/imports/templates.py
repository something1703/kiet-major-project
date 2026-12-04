"""Excel templates for each import kind, built from the same columns the importer reads (so they never disagree).

The data sheet has only headers: an example row there would be imported by mistake, so examples live on the
Instructions sheet. Columns are formatted as text so Excel keeps roll numbers and phone numbers exactly as typed.
"""

import io

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .kinds import Kind

NAVY = "0F2E4D"
HEADER = PatternFill("solid", fgColor=NAVY)


def build_template(kind: Kind) -> bytes:
    workbook = Workbook()
    guide = workbook.active
    guide.title = "Instructions"
    guide["A1"] = f"KIET Projects: {kind.title.lower()} import"
    guide["A1"].font = Font(bold=True, size=14, color=NAVY)
    line = 3
    notes = [
        f'Fill in the "{kind.sheet}" sheet: one row per record, starting in row 2. Keep the headers in row 1 as they are.',
        *kind.instructions,
        "Upload the file in the portal (Staff → Imports). You see every change and every problem before anything is saved.",
    ]
    for note in notes:
        guide.cell(line, 1, f"• {note}").alignment = Alignment(wrap_text=True, vertical="top")
        line += 1
    line += 1
    for column, title in enumerate(("Column", "Required", "What to enter", "Example"), start=1):
        cell = guide.cell(line, column, title)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = HEADER
    for column in kind.columns:
        line += 1
        for index, value in enumerate((column.header, "Yes" if column.required else "No", column.help, column.example), start=1):
            guide.cell(line, index, value).alignment = Alignment(wrap_text=True, vertical="top")
    for letter, width in zip("ABCD", (22, 10, 70, 26), strict=True):
        guide.column_dimensions[letter].width = width

    data = workbook.create_sheet(kind.sheet)
    for index, column in enumerate(kind.columns, start=1):
        cell = data.cell(1, index, column.header)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = HEADER
        letter = get_column_letter(index)
        data.column_dimensions[letter].width = max(16, len(column.header) + 4)
        # Text format for the whole column: "2400290130014" stays as typed, not 2.40029E+12.
        data.column_dimensions[letter].number_format = "@"
    data.freeze_panes = "A2"
    workbook.active = 1
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
