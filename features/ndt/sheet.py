"""
The joints table as a workbook, and a campaign back from one.

Two things, and they are two halves of the same thing.

Out: every joint that was identified, with every file on it and the path it
was read from. One row per file rather than per joint, because the question
somebody takes away from this page is "which file went where", and a joint
with its files squeezed into one cell cannot be sorted, filtered or checked
by anybody.

In: the same file back, as a way of describing a campaign without having the
folder to hand. It is the alternative to dropping the folder in step two: the
module only ever reads names, so a list of names is a complete description of
a campaign as far as the reading, sorting and counting go.

One sheet is read and one column of it: Path. Everything beside it is this
page's reading of that path and is worked out again, which is what makes the
same sheet serve for reading and for filling in by hand -- put paths in the
column, leave the rest blank. The joints sheet is a summary, derived and
never read, so it cannot fall out of step with what it summarises.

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
from openpyxl.worksheet.datavalidation import DataValidation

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

#: The lines a file can be against, as a person names them. Offered as a
#: dropdown because there are seven of them and no others, and because a
#: column that only ever holds one of seven things should not be typed.
LINE_CHOICES = ('Main Tube', 'Mud Boost', 'Choke Line', 'Kill Line',
                'Girth weld BOX', 'Girth weld MID', 'Girth weld PIN')

#: Which of the pair a file is.
KIND_CHOICES = ('scan', 'data export')

#: A line's label back to the codes a correction is keyed by.
LINE_CODES = {
    'main tube': ('MW', ''), 'mud boost': ('BR', ''),
    'choke line': ('CK', ''), 'kill line': ('KL', ''),
    'girth weld box': ('GW', 'BOX'), 'girth weld mid': ('GW', 'MID'),
    'girth weld pin': ('GW', 'PIN'), 'girth weld': ('GW', ''),
}


def as_line(label) -> Optional[Tuple[str, str]]:
    """
    A line label as the codes a correction uses, or nothing.

    Nothing rather than a guess: a cell holding something not on the list is
    somebody typing over a dropdown, and acting on half of what they meant
    is worse than telling them it was not understood.
    """
    said = str(label or '').strip().lower()
    return LINE_CODES.get(said)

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


def _guide(page, rows: int) -> None:
    """
    Dropdowns and prompts, so a column that holds one of seven things is not
    typed into freehand.

    Applied over a generous number of rows rather than only the ones written,
    because the point of a template is the rows somebody is about to add.
    """
    down = max(rows + 400, 500)

    lines = DataValidation(
        type='list', allow_blank=True,
        formula1='"' + ','.join(LINE_CHOICES) + '"',
        showDropDown=False, errorStyle='warning')
    lines.error = ('That is not one of the lines. Leave it blank to let the '
                   'filename decide.')
    lines.errorTitle = 'Not a line'
    lines.prompt = ('Which line this file is against. Leave it blank unless '
                    'the filename is wrong or says nothing.')
    lines.promptTitle = 'Line'
    lines.showInputMessage = True
    page.add_data_validation(lines)
    lines.add(f'B2:B{down}')

    kinds = DataValidation(
        type='list', allow_blank=True,
        formula1='"' + ','.join(KIND_CHOICES) + '"',
        showDropDown=False, errorStyle='warning')
    kinds.prompt = 'Worked out from the extension. Nothing to fill in here.'
    kinds.promptTitle = 'Kind'
    kinds.showInputMessage = True
    page.add_data_validation(kinds)
    kinds.add(f'C2:C{down}')

    sizes = DataValidation(type='whole', operator='greaterThanOrEqual',
                           formula1='0', allow_blank=True,
                           errorStyle='warning')
    sizes.error = 'A size is a whole number of bytes, or blank.'
    sizes.errorTitle = 'Not a size'
    page.add_data_validation(sizes)
    sizes.add(f'F2:F{down}')

    # Prompts on the two that are typed, so clicking a cell says what goes
    # in it rather than sending somebody to the About sheet.
    where = DataValidation(type='textLength', operator='greaterThan',
                           formula1='0', allow_blank=True,
                           errorStyle='warning')
    where.prompt = ('One file, as it sits on the disk. Folders and all, or '
                    'just the filename if the folders say nothing.\n'
                    'PROJECT/01022026/AMS-001/AMS-001-MW.scn')
    where.promptTitle = 'Path'
    where.showInputMessage = True
    page.add_data_validation(where)
    where.add(f'E2:E{down}')

    joints = DataValidation(type='textLength', operator='greaterThan',
                            formula1='0', allow_blank=True,
                            errorStyle='warning')
    joints.prompt = ('Which joint this file belongs to. Leave it blank '
                     'unless the filename is wrong or says nothing.')
    joints.promptTitle = 'Joint'
    joints.showInputMessage = True
    page.add_data_validation(joints)
    joints.add(f'A2:A{down}')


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

    # No joints sheet when there are no joints. It is worked out from the
    # paths and cannot fill itself in a spreadsheet, so an empty one on a
    # template is a sheet somebody waits for and a question about why it is
    # blank. It appears on the next export, once the paths have been read.
    over = book.active
    if not joints:
        book.remove(over)
        over = None
    else:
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
    if over is not None:
        _as_text(over)
        for line in over.iter_rows(min_row=2):
            if line[5].value == 'unfinished':
                line[5].font = Font(color='8A6100', bold=True, size=10)

    page = book.create_sheet(SHEET)
    _head(page, COLUMNS)
    last_joint = last_line = None
    band = False
    # The row just written, counted rather than asked for. openpyxl works
    # `max_row` out by looking at every cell it holds, and `page[n]` asks for
    # `max_column` the same way, so asking per row made the sheet quadratic:
    # five thousand files was four seconds of the event loop.
    at = 1
    wide = len(COLUMNS)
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
        at += 1
        if band:
            for col in range(1, wide + 1):
                page.cell(at, col).fill = BAND_FILL
        if fresh:
            page.cell(at, 1).font = GROUP_FONT
        last_joint, last_line = joint, line_name
    _as_text(page)
    _guide(page, len(rows))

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
                         'and what the files called it. Worked out from the '
                         'paths and never read back, so nothing on it needs '
                         'filling in. It is not in a template, because it '
                         'cannot fill itself here; bring the paths back in '
                         'and it appears on the next export.'),
        ('Files sheet', 'One row per file, and the sheet that is read back. '
                        'A joint and a line are written once, on their first '
                        'row; blank below means the same as above.'),
        ('', ''),
        ('Filling it in', 'Put one path per row in the Path column of the '
                          'Files sheet. That is all that is needed: the '
                          'joint, the line and the kind are worked out from '
                          'the path, exactly as they are from a dropped '
                          'folder.'),
        ('Joint and Line', 'Fill these in only where the filename is wrong '
                           'or says nothing, and they are read as '
                           'corrections. Left blank, or agreeing with the '
                           'filename, they change nothing. Line has a '
                           'dropdown; a joint is typed.'),
        ('', 'A joint written once carries down the rows below it, as it '
             'reads on the sheet. A line does not: put it on every row it '
             'applies to, because a blank one means the filename decides.'),
        ('Kind and Size', 'Kind is worked out from the extension. Size is '
                          'optional and only shown back to you.'),
        ('An example', 'PROJECT/01022026/AMS-001/AMS-001-MW.scn'),
        ('', 'A bare filename works too when the folders carry nothing: '
             'AMS-001-MW.scn'),
        ('', 'Exported with an empty table this file is the template, with '
             'the columns and nothing under them.'),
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
        #: path -> what the sheet said its joint and line were, where either
        #: was filled in. Not applied here: the caller compares them with
        #: what the path itself says and keeps only the disagreements.
        self.said: Dict[str, Dict[str, str]] = {}
        #: Lines that were typed over the dropdown and not understood.
        self.odd_lines: List[str] = []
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
        # The file sheet by name: the first sheet is the overview and has
        # no paths on it at all.
        page = book[SHEET] if SHEET in book.sheetnames else None
        if page is None or _column(_headings(page), PATH_NAMES) is None:
            # A workbook somebody made themselves, or one from before this
            # sheet had its name.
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
        at_joint = _column(headings, ('joint',))
        at_line = _column(headings, ('line',))

        # A joint written once carries down the rows below it: that is how
        # the sheet reads, and a block of eight files under one joint name
        # has to take it on all eight.
        #
        # A line does not. It reads the same way on the page, but carrying it
        # down here turned a kill line scan into a girth weld: the row above
        # said "Girth weld BOX" and the row below said nothing, meaning it
        # had nothing to say rather than the same thing again. An unmodified
        # export loses nothing by this, because its lines agree with their
        # paths and so are never corrections either way.
        joint_now = ''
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

            told = str(_at(line, at_joint) or '').strip()
            if told:
                joint_now = told
            line_said = str(_at(line, at_line) or '').strip()
            if line_said and as_line(line_said) is None                     and line_said not in out.odd_lines:
                out.odd_lines.append(line_said)
            if joint_now or line_said:
                out.said[path] = {'joint': joint_now, 'line': line_said}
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
