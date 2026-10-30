"""
Reading and writing the COS workbook.

Columns are addressed by letter, not by header text. The sheet is described by
letter everywhere it is discussed -- "column C is the serial number", "column H
is the issue date" -- and its headers are template placeholders like
``#certNum#`` which change whenever the Word template changes. The letters have
not moved in any workbook this repository has seen.

Writing goes back into a copy of the file that was uploaded, cell by cell,
rather than into a fresh workbook built from the rows. A COS workbook carries
more than these nine columns: a header block, column widths, the customer's own
notes in columns further right. Rebuilding it would silently drop all of that,
and the point of handing the sheet back is that it is the same sheet with the
gaps closed.
"""

import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List

from openpyxl import load_workbook

from core import cells
from core.logger import logger

#: Anything a row carries that is not a column of the sheet. The page hangs a
#: riser id on a row once Merit has found the joint, and only these nine names
#: are ever written to a workbook, so it stays out of the file by construction.
INTERNAL_PREFIX = '_'

#: Column letter to the field name the Word template and the page already use.
COLUMNS: Dict[str, str] = {
    'B': 'certNum',
    'C': 'SerialNum',
    'D': 'RFID',
    'E': 'CustomerRefNum',
    'F': 'BuoyRating',
    'G': 'Zones',
    'H': 'IssueDate',
    'I': 'NextInspectDate',
}

FIELDS: Dict[str, str] = {name: letter for letter, name in COLUMNS.items()}

#: Row the headers sit on; data begins on the next one. The generator has read
#: the sheet this way since before any of this, via pandas header=4.
HEADER_ROW = 5

#: Either of these identifies a joint, so a row with neither is not a row.
KEY_COLUMNS = ('C', 'E')

#: The worksheet row a joint was read from, carried on the joint itself. The
#: table can lose a joint or gain one by hand, and written back by position
#: the joints below a removed one went into the rows of the ones above.
SHEET_ROW = '_sheet_row'


@dataclass
class Sheet:
    """A COS workbook, and enough about it to write the rows back."""
    path: Path
    rows: List[Dict[str, object]] = field(default_factory=list)
    sheet_name: str = ''
    header_row: int = HEADER_ROW
    #: Worksheet row number for each entry in `rows`, so a fill can be written
    #: back to the cell it came from even after empty rows were dropped.
    row_numbers: List[int] = field(default_factory=list)
    headers: Dict[str, str] = field(default_factory=dict)

    def __len__(self) -> int:
        return len(self.rows)


def read(path) -> Sheet:
    """
    Every row of the workbook that names a joint.

    A row is kept when column C or column E has something in it. Rows that have
    neither are spacing, totals, or a note somebody left at the bottom, and
    carrying them through would produce certificates for them.
    """
    path = Path(path)
    workbook = load_workbook(path, data_only=True)
    worksheet = workbook.active

    sheet = Sheet(path=path, sheet_name=worksheet.title)
    sheet.headers = {
        letter: _text(worksheet[f'{letter}{HEADER_ROW}'].value)
        for letter in COLUMNS
    }

    for number in range(HEADER_ROW + 1, worksheet.max_row + 1):
        values = {letter: worksheet[f'{letter}{number}'].value for letter in COLUMNS}
        if not any(_present(values[letter]) for letter in KEY_COLUMNS):
            continue
        row = {COLUMNS[letter]: _clean(value)
               for letter, value in values.items()}
        row[SHEET_ROW] = number
        sheet.rows.append(row)
        sheet.row_numbers.append(number)

    workbook.close()
    logger.info(f"Read {len(sheet.rows)} joints from {path.name}")
    return sheet


def write(sheet: Sheet, rows: List[Dict], destination) -> Path:
    """
    The same workbook with the rows written back into it.

    Copied first and then edited, so the upload the user gave us is never the
    file being written to: a failure halfway through leaves their original
    intact and the copy incomplete, rather than the other way round.

    Cells whose value has not changed are left untouched, which keeps any
    formatting the customer's own template applies to a cell that was already
    filled in.

    Each joint goes back to the row it was read from (`SHEET_ROW`). A joint
    added by hand has none and goes below the last row of the sheet; a joint
    taken out of the table leaves its row as the customer wrote it, because
    this hands back their workbook with gaps closed, not with rows deleted.
    """
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(sheet.path, destination)

    workbook = load_workbook(destination)
    worksheet = workbook[sheet.sheet_name] if sheet.sheet_name in workbook.sheetnames \
        else workbook.active

    written = 0
    # Below the last row holding anything in these columns, not max_row: a
    # template that formats a thousand empty rows has a max_row of a thousand.
    below = next((n for n in range(worksheet.max_row, sheet.header_row, -1)
                  if any(_present(worksheet[f'{letter}{n}'].value)
                         for letter in COLUMNS)), sheet.header_row)
    for row in rows:
        number = row.get(SHEET_ROW)
        if not isinstance(number, int):
            below += 1
            number = below
        for letter, name in COLUMNS.items():
            value = row.get(name)
            cell = worksheet[f'{letter}{number}']
            if value in (None, ''):
                continue
            if _text(cell.value) == _text(value):
                continue
            cells.write(cell, value)
            written += 1

    workbook.save(destination)
    workbook.close()
    logger.info(f"Wrote {written} cells into {destination.name}")
    return destination


def blank_row() -> Dict[str, object]:
    """An empty joint, with every column this sheet knows about."""
    return {name: '' for name in COLUMNS.values()}


#: What each column is called on a sheet a person fills in. The reader finds
#: columns by letter, so this text is for whoever is typing rather than for the
#: code; it is the certificate's own wording, so a column means the same thing
#: in the spreadsheet as it does on the document.
HEADINGS: Dict[str, str] = {
    'B': 'Certificate number',
    'C': 'Serial number',
    'D': 'RFID',
    'E': 'Customer reference',
    'F': 'Buoyancy rating',
    'G': 'Zones of use',
    'H': 'Last inspection',
    'I': 'Next inspection by',
}

#: How wide each column has to be for what goes in it.
WIDTHS: Dict[str, int] = {'B': 34, 'C': 20, 'D': 16, 'E': 20,
                          'F': 15, 'G': 18, 'H': 16, 'I': 18}

#: Offered as a dropdown, so a rating is chosen rather than typed. These are
#: the same values fill.py recognises.
RATINGS = ['Slick', "2000'", "4000'", "6000'", "8000'", "10000'"]
ZONE_SETS = ['A, B, C, D, E', 'B, C, D']

#: Either of these names the joint, so both are marked on the sheet.
_KEYED = ('C', 'E')


def write_new(rows: List[Dict], destination) -> Path:
    """
    A workbook laid out for a person to fill in.

    Same shape the reader expects -- headings on row five, joints from row six,
    columns by letter -- with the parts that make it usable by hand: the two
    columns that can name a joint marked, ratings and zones as dropdowns rather
    than free text, dates formatted the way a certificate writes them, and the
    serial column set to text so Excel does not turn a long number into
    scientific notation and lose the joint.
    """
    # No frozen panes. The heading row is four rows down, so freezing it pins
    # the title block to the top of every scroll as well.
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.worksheet.datavalidation import DataValidation

    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = 'Joints'

    worksheet['B1'] = 'Joint list'
    worksheet['B1'].font = Font(size=14, bold=True, color='1F3A5F')
    worksheet['B2'] = ('One row per joint. You need the serial number or the '
                       'customer reference. Merit can fill in the rest.')
    worksheet['B2'].font = Font(size=9, italic=True, color='5F6B7A')

    rule = Side(style='thin', color='D9DDE2')
    heading_fill = PatternFill('solid', fgColor='EEF2F7')
    keyed_fill = PatternFill('solid', fgColor='DCE6F1')

    for letter, heading in HEADINGS.items():
        cell = worksheet[f'{letter}{HEADER_ROW}']
        cell.value = heading
        cell.font = Font(bold=True, size=10, color='1F3A5F')
        cell.fill = keyed_fill if letter in _KEYED else heading_fill
        cell.alignment = Alignment(horizontal='center', vertical='center',
                                   wrap_text=True)
        cell.border = Border(top=rule, bottom=rule, left=rule, right=rule)
        worksheet.column_dimensions[letter].width = WIDTHS[letter]
    worksheet.row_dimensions[HEADER_ROW].height = 26

    last = HEADER_ROW + max(len(rows), 1)
    for offset, row in enumerate(rows):
        number = HEADER_ROW + 1 + offset
        for letter, name in COLUMNS.items():
            cell = worksheet[f'{letter}{number}']
            value = row.get(name)
            if value not in (None, ''):
                cells.write(cell, value)

    # Every row that could be typed into, empty or not, gets the treatment.
    for number in range(HEADER_ROW + 1, last + 1):
        for letter in COLUMNS:
            cell = worksheet[f'{letter}{number}']
            cell.border = Border(top=rule, bottom=rule, left=rule, right=rule)
            cell.alignment = Alignment(horizontal='center', vertical='center')
            if letter in ('H', 'I'):
                cell.number_format = 'dd-mmm-yy'
            elif letter in ('C', 'E'):
                # Text, or Excel reads 20092487105 as a number and hands back
                # 2.00925E+10, which is not a serial any more.
                cell.number_format = '@'

    # The choices live on a hidden sheet rather than inline in the rule.
    # Excel splits an inline list on commas, and "A, B, C, D, E" is one choice
    # with commas in it, so inline it became five choices and a nonsense.
    choices = workbook.create_sheet('Choices')
    for index, rating in enumerate(RATINGS, start=1):
        choices[f'A{index}'] = rating
    for index, zone_set in enumerate(ZONE_SETS, start=1):
        choices[f'B{index}'] = zone_set
    choices.sheet_state = 'hidden'

    ratings = DataValidation(
        type='list', allow_blank=True,
        formula1=f'Choices!$A$1:$A${len(RATINGS)}')
    zones = DataValidation(
        type='list', allow_blank=True,
        formula1=f'Choices!$B$1:$B${len(ZONE_SETS)}')
    worksheet.add_data_validation(ratings)
    worksheet.add_data_validation(zones)
    ratings.add(f'F{HEADER_ROW + 1}:F{last}')
    zones.add(f'G{HEADER_ROW + 1}:G{last}')

    worksheet.sheet_view.showGridLines = False

    workbook.save(destination)
    workbook.close()
    named = sum(1 for row in rows
                if any(_present(row.get(COLUMNS[letter])) for letter in _KEYED))
    logger.info(f"Wrote a workbook of {named} joints: {destination.name}")
    return destination


def _present(value) -> bool:
    return value not in (None, '') and str(value).strip().lower() not in ('', 'nan')


def _clean(value):
    """A cell as a plain value: no NaN, no stray whitespace, no float serials."""
    if value is None:
        return ''
    if isinstance(value, float) and value == int(value):
        return str(int(value))
    if isinstance(value, str):
        return value.strip()
    return value


def _text(value) -> str:
    return '' if value is None else str(value).strip()
