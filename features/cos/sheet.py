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
from typing import Dict, List, Optional

from openpyxl import load_workbook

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
        sheet.rows.append({COLUMNS[letter]: _clean(value)
                           for letter, value in values.items()})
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
    """
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(sheet.path, destination)

    workbook = load_workbook(destination)
    worksheet = workbook[sheet.sheet_name] if sheet.sheet_name in workbook.sheetnames \
        else workbook.active

    written = 0
    for row, number in zip(rows, sheet.row_numbers):
        for letter, name in COLUMNS.items():
            value = row.get(name)
            cell = worksheet[f'{letter}{number}']
            if value in (None, ''):
                continue
            if _text(cell.value) == _text(value):
                continue
            cell.value = value
            written += 1

    workbook.save(destination)
    workbook.close()
    logger.info(f"Wrote {written} cells into {destination.name}")
    return destination


def blank_row() -> Dict[str, object]:
    """An empty joint, with every column this sheet knows about."""
    return {name: '' for name in COLUMNS.values()}


def write_new(rows: List[Dict], destination) -> Path:
    """
    A fresh workbook, for joints typed in rather than uploaded.

    Laid out exactly as the sheets that arrive here are: the placeholder
    headers on row five and the data from row six, so what comes out of this
    can be fed back into it.
    """
    from openpyxl import Workbook

    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = 'Sheet1'

    for letter, name in COLUMNS.items():
        worksheet[f'{letter}{HEADER_ROW}'] = f'#{name}#'
    for offset, row in enumerate(rows):
        for letter, name in COLUMNS.items():
            value = row.get(name)
            if value not in (None, ''):
                worksheet[f'{letter}{HEADER_ROW + 1 + offset}'] = value

    workbook.save(destination)
    workbook.close()
    logger.info(f"Wrote a new workbook of {len(rows)} joints: {destination.name}")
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
