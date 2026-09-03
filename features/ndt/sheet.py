"""
The joints table as a workbook, and a campaign back from one.

Two things, and they are two halves of the same thing.

Out: every joint that was identified, with every file on it and the path it
was read from. One row per file rather than per joint, because the question
somebody takes away from this page is "which file went where", and a joint
with its files squeezed into one cell cannot be sorted, filtered or checked
by anybody.

In: the same shape read back, as a way of describing a campaign without
having the folder to hand. It is the alternative to dropping the folder in
step two: the module only ever reads names, so a list of names is a complete
description of a campaign as far as the reading, sorting and counting go.

One thing it is not. Filing to Merit needs the files themselves, and a
workbook holds names. A campaign that arrived this way can be read,
organised, corrected and exported; to file it, the folder has to be dropped
so the browser has the files in its hands. The page says so rather than
finding out at the last step.
"""

import io
from datetime import datetime
from typing import Dict, List, Optional, Set, Tuple

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from core.logger import logger

HEADER_FILL = PatternFill('solid', fgColor='1F3A5F')
HEADER_FONT = Font(color='FFFFFF', bold=True, size=10)

#: The columns, in order, with their widths. `Path` is the one that is read
#: back; the rest are this page's reading of it and are written for a person.
COLUMNS: Tuple[Tuple[str, int], ...] = (
    ('Joint', 18),
    ('Merit joint', 14),
    ('Rig', 20),
    ('Line', 18),
    ('Kind', 12),
    ('File', 34),
    ('Path', 64),
    ('Size', 12),
)

SHEET = 'Files'

#: Where a path may be read from, in the order tried. `Path` is what this
#: writes; `File` is what somebody typing their own list is likely to head
#: the column, and a bare filename is a usable description of a campaign
#: when the folders carry nothing.
PATH_NAMES = ('path', 'file path', 'filepath', 'full path', 'file', 'filename',
              'file name')
SIZE_NAMES = ('size', 'bytes', 'size in bytes')


def write(rows: List[Dict], campaign: str = '') -> bytes:
    """
    Every identified joint, its files and where they were read from.

    One row per file. The joints appear in the order the page shows them and
    their files in the order the page lists them, so the workbook and the
    screen can be read side by side.
    """
    book = Workbook()
    page = book.active
    page.title = SHEET
    page.append([name for name, _width in COLUMNS])
    for at, (_name, width) in enumerate(COLUMNS, start=1):
        page.column_dimensions[get_column_letter(at)].width = width
    for cell in page[1]:
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(vertical='center')
    page.freeze_panes = 'A2'

    for row in rows:
        page.append([
            row.get('joint', ''),
            row.get('number', ''),
            row.get('rig', ''),
            row.get('line', ''),
            row.get('kind', ''),
            row.get('file', ''),
            row.get('path', ''),
            row.get('size') or None,
        ])

    # Text stays text. A value beginning = + - or @ is a formula to both
    # openpyxl and Excel: written as one it comes back empty, so a path like
    # that would be lost between the two halves of a round trip. It is also
    # how a workbook built from names off somebody else's disk runs something
    # when it is opened.
    for line in page.iter_rows(min_row=2):
        for cell in line:
            if isinstance(cell.value, str) and cell.value[:1] in '=+-@':
                cell.data_type = 's'

    notes = book.create_sheet('About')
    notes.column_dimensions['A'].width = 20
    notes.column_dimensions['B'].width = 98
    for pair in (
        ('Campaign', campaign or 'not named'),
        ('Written', datetime.now().strftime('%d %b %Y %H:%M')),
        ('Rows', str(len(rows))),
        ('', ''),
        ('Reading it back', 'This file can be brought back in, as a way of '
                            'describing a campaign without the folder.'),
        ('', 'Only the Path column is read. Everything else is this page\'s '
             'reading of the paths and is worked out again on import.'),
        ('', 'A row with no path is skipped. Add rows freely; the joint and '
             'the line are read out of the path, as they are from a folder.'),
        ('', ''),
        ('What it cannot do', 'Filing to Merit needs the files themselves, '
                              'and this holds only their names.'),
        ('', 'A campaign brought in this way can be read, sorted, corrected '
             'and exported. To file it, drop the folder so the browser has '
             'the files in its hands.'),
    ):
        notes.append(list(pair))
    for cell in notes['A']:
        cell.font = Font(bold=True, size=10)
        cell.alignment = Alignment(vertical='top')
    for cell in notes['B']:
        cell.alignment = Alignment(vertical='top', wrap_text=True)

    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


class Read:
    """What a workbook was understood to say."""

    def __init__(self):
        #: (path, size) for each file, the shape a drop hands over.
        self.files: List[Tuple[str, Optional[int]]] = []
        #: Why it could not be read at all, if it could not.
        self.trouble: str = ''
        #: How many rows carried no path and were skipped.
        self.blank: int = 0

    @property
    def ok(self) -> bool:
        return not self.trouble

    @property
    def count(self) -> int:
        return len(self.files)


def read(blob: bytes) -> Read:
    """
    A workbook of paths, in the shape a dropped folder hands over.

    Only the path column, found by name rather than position because a
    spreadsheet that has been through a meeting has had columns moved, and
    because somebody typing their own list will not have used this one's
    headings. Everything else is worked out again from the paths, exactly as
    it is for a folder: the joint, the line, the kind, all of it comes out of
    the name, and a column in a spreadsheet claiming otherwise would be a
    fact invented in Excel.
    """
    out = Read()
    try:
        book = load_workbook(io.BytesIO(blob), read_only=True, data_only=True)
    except Exception as exc:                                  # noqa: BLE001
        logger.error(f'Could not read the workbook: {exc}')
        out.trouble = ('That file could not be opened as a workbook. It has '
                       'to be a .xlsx.')
        return out
    try:
        page = book[SHEET] if SHEET in book.sheetnames else book.worksheets[0]
        lines = page.iter_rows(values_only=True)
        try:
            headings = [str(c or '').strip().lower() for c in next(lines)]
        except StopIteration:
            out.trouble = 'That workbook is empty.'
            return out

        where = _column(headings, PATH_NAMES)
        if where is None:
            out.trouble = ('That workbook has no path column. One of these '
                           'headings is needed: ' + ', '.join(PATH_NAMES[:4])
                           + '.')
            return out
        sized = _column(headings, SIZE_NAMES)

        seen = set()
        for line in lines:
            path = str(_at(line, where) or '').strip().replace(chr(92), '/')
            if not path:
                out.blank += 1
                continue
            if path in seen:
                # The export writes one row per file, and a campaign with a
                # scan and its export listed against one path would be the
                # same file twice.
                continue
            seen.add(path)
            out.files.append((path, _size(_at(line, sized))))
    finally:
        book.close()
    if not out.files and out.ok:
        out.trouble = 'That workbook has a path column with nothing in it.'
    return out


def _column(headings: List[str], names: Tuple[str, ...]) -> Optional[int]:
    for name in names:
        if name in headings:
            return headings.index(name)
    return None


def _at(line, index: Optional[int]):
    if index is None or index >= len(line):
        return None
    return line[index]


def _size(raw) -> Optional[int]:
    """
    A size, if the cell held one.

    Not required and not trusted to exist: a person writing their own list
    will not have it, and the page copes without one. What it must not do is
    fall over on a cell holding "1.4 MB".
    """
    if raw in (None, ''):
        return None
    try:
        return int(float(raw))
    except (TypeError, ValueError):
        return None
