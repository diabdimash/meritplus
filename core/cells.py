"""
A value from Merit, or somebody's typing, put into a spreadsheet cell safely.

Every workbook this app writes carries text it did not write: notes typed
into Merit, file names off somebody's disk, names of rigs and reports. Three
things in that text break a workbook or the person opening it, and each was
found the hard way:

  * A control character. Merit keeps what Word pastes, and Word's line
    break inside a paragraph is \\x0b, which the file format forbids:
    openpyxl refuses the cell, and the whole run fails over one note.
    Taken out; the rest of the text stays.
  * Text that reads as a formula. A note beginning "=" is a formula to
    Excel, run when the workbook is opened -- a link, a lookup, anything
    -- in a file sent to a customer. Kept as the text it is. The other
    characters a spreadsheet may take as the start of a formula (+ - @,
    and a leading tab or carriage return) are kept as text the same way.
  * A number that is not one. NaN and infinity are floats to Python and
    words Excel cannot read in a number cell, which it answers by calling
    the file damaged. Left blank: there was no number.

Text longer than a cell holds is cut at the limit, which is what Excel would
otherwise do on opening -- after saying the file needed repairing.

`write` is the one to use; `append` is the same for a whole row at the foot
of a sheet; `safe` is what they write, for a caller holding a value rather
than a cell. Every workbook the app writes goes through here: the NDT, Gap,
Bolts, COS, Analytics and Reports sheets, and the Merit text in the
disposition reports (features/disposition/processing.py,
sanitize_text_for_excel, which keeps the reports' own wording on top).
"""

import math
from typing import Any

from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE, Cell

#: What a spreadsheet may read as the start of a formula.
FORMULA_START = ('=', '+', '-', '@', '\t', '\r')

#: The most characters one cell holds.
MOST = 32767


def safe(value: Any) -> Any:
    """The value as a cell may hold it: clean text, or a finite number."""
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, str):
        return ILLEGAL_CHARACTERS_RE.sub('', value)[:MOST]
    return value


def write(cell, value: Any):
    """
    Put `value` into an openpyxl cell, safe, and return the cell.

    Text that would read as a formula is stored as text -- the cell's type
    set to a string after the value -- so the cell shows exactly what was
    written and nothing runs. A leading apostrophe would do the same in
    Excel and put an apostrophe into the value for everything else.
    """
    value = safe(value)
    cell.value = value
    if isinstance(value, str) and value.startswith(FORMULA_START):
        cell.data_type = 's'
    return cell


def append(page, values) -> list:
    """
    `values` as a new row at the foot of `page`, each through `write`.

    Returns the row's cells, so a caller can dress them without asking the
    sheet where the row went: `page.max_row` looks at every cell the sheet
    holds, and asked once per row it makes a long sheet quadratic.
    """
    row = [write(Cell(page), value) for value in values]
    page.append(row)
    return row
