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

#: The file sheet's columns. `Path` is the one that is read back; the rest
#: are this page's reading of it and are written for a person.
COLUMNS: Tuple[Tuple[str, int], ...] = (
    ('Joint', 18),
    ('Line', 18),
    ('Kind', 12),
    ('File', 34),
    ('Path', 62),
    ('Size', 12),
)

#: The overview sheet: one row per joint, no filenames.
JOINT_COLUMNS: Tuple[Tuple[str, int], ...] = (
    ('Joint', 18),
    ('Merit joint', 13),
    ('Serial', 20),
    ('Rig', 20),
    ('Files', 8),
    ('State', 12),
    ('Lines owed', 30),
    ('Girth welds', 16),
    ('Also filed as', 30),
)

SHEET = 'Files'
JOINTS = 'Joints'
PATHS = 'Paths'

#: A joint's block, banded so the eye finds where one ends. Alternating
#: rather than lined, because a rule under every joint on a two hundred joint
#: campaign is two hundred rules and no help at all.
BAND_FILL = PatternFill('solid', fgColor='F7F9FB')
GROUP_FONT = Font(bold=True, size=10)

#: Where a path may be read from, in the order tried. `Path` is what this
#: writes; `File` is what somebody typing their own list is likely to head
#: the column, and a bare filename is a usable description of a campaign
#: when the folders carry nothing.
PATH_NAMES = ('path', 'file path', 'filepath', 'full path', 'file', 'filename',
              'file name')
SIZE_NAMES = ('size', 'bytes', 'size in bytes')


def _head(page, columns) -> None:
    page.append([name for name, _width in columns])
    for at, (_name, width) in enumerate(columns, start=1):
        page.column_dimensions[get_column_letter(at)].width = width
    for cell in page[1]:
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(vertical='center')
    page.freeze_panes = 'A2'


def _as_text(page) -> None:
    """
    Text stays text.

    A value beginning = + - or @ is a formula to both openpyxl and Excel:
    written as one it comes back empty, so a path like that would be lost
    between the two halves of a round trip. It is also how a workbook built
    from names off somebody else's disk runs something when it is opened.
    """
    for line in page.iter_rows(min_row=2):
        for cell in line:
            if isinstance(cell.value, str) and cell.value[:1] in '=+-@':
                cell.data_type = 's'


def write(rows: List[Dict], campaign: str = '',
          joints: Optional[List[Dict]] = None) -> bytes:
    """
    The joints, and their files, as two sheets.

    Two, because they answer different questions. "How many joints are short
    of something" is a joint per row and no filenames; "where did this file
    go" is a file per row. One sheet doing both is a thousand rows of paths
    that cannot be counted and a summary nobody can drill into.

    On the file sheet a joint's name is written once, on its first row, and a
    line's once on its own first row. Repeated down every row it is four
    hundred copies of AMS-001 for the eye to step over, and the shape of the
    thing -- this joint, these lines, these files -- disappears into it.
    Blank means "same as above", which is what a person reads it as anyway.
    """
    book = Workbook()

    over = book.active
    over.title = JOINTS
    _head(over, JOINT_COLUMNS)
    for row in joints or []:
        over.append([
            row.get('joint', ''),
            row.get('number', ''),
            row.get('serial', ''),
            row.get('rig', ''),
            row.get('files', 0),
            row.get('state', ''),
            row.get('owed', ''),
            row.get('welds', ''),
            row.get('spellings', ''),
        ])
    _as_text(over)
    for line in over.iter_rows(min_row=2):
        if line[5].value == 'unfinished':
            line[5].font = Font(color='8A6100', bold=True, size=10)

    page = book.create_sheet(SHEET)
    _head(page, COLUMNS)
    last_joint = last_line = None
    band = False
    for row in rows:
        joint, line_name = row.get('joint', ''), row.get('line', '')
        fresh = joint != last_joint
        if fresh:
            band = not band
            last_line = None
        page.append([
            joint if fresh else '',
            line_name if line_name != last_line else '',
            row.get('kind', ''),
            row.get('file', ''),
            row.get('path', ''),
            row.get('size') or None,
        ])
        if band:
            for cell in page[page.max_row]:
                cell.fill = BAND_FILL
        if fresh:
            page.cell(page.max_row, 1).font = GROUP_FONT
        last_joint, last_line = joint, line_name
    _as_text(page)

    # One column, and the one that is read back. The other two sheets are
    # for reading -- grouped, with the joint and the line written once -- and
    # a grouped sheet is a poor thing to type into: somebody filling this in
    # by hand has one thing to say per file, and this asks for exactly that
    # and nothing else. Exported empty it is the template.
    only = book.create_sheet(PATHS)
    only.column_dimensions['A'].width = 76
    only.column_dimensions['B'].width = 12
    only.column_dimensions['C'].width = 58
    # Size travels with the path so a round trip does not lose it, and it is
    # optional: a person typing a list has no reason to know it, and the page
    # copes without one. Nothing else is asked for -- the joint, the line and
    # the kind all come out of the path.
    only.append(['Path', 'Size',
                 'One path per row, below. Folders and all, as they sit on '
                 'the disk. Size is optional. This column is ignored.'])
    for name in ('A1', 'B1'):
        only[name].fill = HEADER_FILL
        only[name].font = HEADER_FONT
    only['C1'].font = Font(italic=True, size=9, color='8B95A1')
    only.freeze_panes = 'A2'
    for row in rows:
        only.append([row.get('path', ''), row.get('size') or None])
    _as_text(only)

    notes = book.create_sheet('About')
    notes.column_dimensions['A'].width = 20
    notes.column_dimensions['B'].width = 98
    for pair in (
        ('Campaign', campaign or 'not named'),
        ('Written', datetime.now().strftime('%d %b %Y %H:%M')),
        ('Joints', str(len(joints or []))),
        ('Files', str(len(rows))),
        ('', ''),
        ('Joints sheet', 'One row per joint: how it stands, what it owes, '
                         'and what the files called it.'),
        ('Files sheet', 'One row per file. A joint and a line are written '
                        'once, on their first row; blank below means the '
                        'same as above.'),
        ('Paths sheet', 'The same files as one column of paths. This is the '
                        'sheet to type into, and the sheet that is read '
                        'back.'),
        ('', ''),
        ('Reading it back', 'This file can be brought back in, as a way of '
                            'describing a campaign without the folder.'),
        ('', 'Put one path per row on the Paths sheet. The joint, the line '
             'and the kind are worked out from the path, exactly as they are '
             'from a dropped folder, so there is nothing else to fill in.'),
        ('', 'Exported with an empty table, this file is the template: the '
             'Paths sheet is blank and waiting.'),
        ('An example', 'PROJECT/01022026/AMS-001/AMS-001-MW.scn'),
        ('', 'A bare filename works too when the folders carry nothing: '
             'AMS-001-MW.scn'),
        ('', ''),
        ('What it cannot do', 'Filing to Merit needs the files themselves, '
                              'and this holds only their names. A campaign '
                              'brought in this way can be read, sorted, '
                              'corrected and exported; to file it, drop the '
                              'folder.'),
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
        # The sheet meant for typing into first, then the file sheet for a
        # workbook written before there was one, then whichever sheet has a
        # path column at all for one somebody made themselves.
        page = None
        for name in (PATHS, SHEET):
            if name in book.sheetnames:
                page = book[name]
                break
        if page is None or _column(_headings(page), PATH_NAMES) is None:
            page = _sheet_with_paths(book) or page or book.worksheets[0]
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
            # The joint and line columns are blank where they repeat, which
            # matters not at all here: the path is on every row, and the
            # path is the only thing read.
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


def _headings(page) -> List[str]:
    """The first row, lower cased, or nothing at all."""
    try:
        first = next(page.iter_rows(values_only=True))
    except StopIteration:
        return []
    return [str(c or '').strip().lower() for c in first]


def _sheet_with_paths(book):
    """
    Whichever sheet has a path column, for a workbook somebody made
    themselves and did not name Files.
    """
    for page in book.worksheets:
        headings = _headings(page)
        if not headings:
            continue
        if _column(headings, PATH_NAMES) is None:
            continue
        # A sheet whose path column is empty is the template, not the answer.
        # Keep looking; if nothing else has any, the caller says so.
        for line in page.iter_rows(min_row=2, values_only=True):
            at = _column(headings, PATH_NAMES)
            if str(_at(line, at) or '').strip():
                return page
    return None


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
