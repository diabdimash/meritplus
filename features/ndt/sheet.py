"""
The filing table as a workbook, and back again.

Two hundred and twenty-five joints is not a thing to work through in a
browser. A spreadsheet goes into a meeting, gets sorted three ways, comes
back with somebody's notes in it, and can be checked by a person who is not
the person holding the mouse. So the table goes out as it stands on screen
and comes back as decisions.

What comes back is only ever two things: which inspection each joint goes on,
and whether to send it. Nothing else in the file is read. A spreadsheet is a
thing anybody can type anything into, and the only safe way to take one back
is to know in advance which two columns matter and to ignore the rest -- the
joint's files, what it owes, what is already on the inspection, all of that
is Merit's answer or the campaign's, and a number typed over it in Excel
would be a fact invented in a spreadsheet.

The joint id is the key, and it is written in a column nobody needs to edit.
Rows whose joint is not in the campaign are reported rather than guessed at:
a typo in a key silently matching nothing is how an import appears to work
and does nothing.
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
LOCKED_FILL = PatternFill('solid', fgColor='F2F4F7')

#: The columns, in order. `edit` marks the two that are read back; everything
#: else is written for reading and ignored on the way in.
COLUMNS: Tuple[Tuple[str, int, bool], ...] = (
    ('Joint', 16, False),
    ('Merit joint', 16, False),
    ('Rig', 20, False),
    ('Files', 8, False),
    ('Owed', 18, False),
    ('Inspection', 16, False),
    ('Inspection date', 16, False),
    ('Inspection status', 17, False),
    ('Already in NDT', 15, False),
    ('Send', 8, True),
    ('Inspection id', 40, True),
)

#: What counts as yes in the Send column. A person filling this in by hand
#: writes any of these, and a tool that only accepted one of them would be
#: rejecting a decision somebody clearly made.
YES = {'y', 'yes', 'true', '1', 'x', 'send', 'tick', 'ticked'}

SHEET = 'Joints'


def write(rows: List[Dict], campaign: str = '') -> bytes:
    """
    The table as it stands, as a workbook.

    Written as it is on screen rather than as everything known: an export
    that quietly holds more than the page did is worse than none, because the
    two stop agreeing and nobody can say which is right.
    """
    book = Workbook()
    page = book.active
    page.title = SHEET
    page.append([name for name, _width, _edit in COLUMNS])
    for at, (_name, width, _edit) in enumerate(COLUMNS, start=1):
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
            row.get('files', 0),
            row.get('owed', ''),
            row.get('kind', ''),
            row.get('when', ''),
            row.get('status', ''),
            row.get('in_ndt', ''),
            'yes' if row.get('send') else '',
            row.get('inspection_id', ''),
        ])

    # Text stays text. A value beginning = + - or @ is a formula to both
    # openpyxl and Excel: written as one it comes back empty, so a joint id
    # like that would be lost between the two halves of a round trip. It is
    # also how a spreadsheet made from names off somebody else's disk runs
    # something when it is opened.
    for line in page.iter_rows(min_row=2):
        for cell in line:
            if isinstance(cell.value, str) and cell.value[:1] in '=+-@':
                cell.data_type = 's'

    # The columns that are read back are left plain; the rest are shaded, so
    # somebody opening this can see at a glance which two the tool will
    # listen to.
    for line in page.iter_rows(min_row=2):
        for cell, (_name, _width, edit) in zip(line, COLUMNS):
            if not edit:
                cell.fill = LOCKED_FILL

    notes = book.create_sheet('About')
    notes.column_dimensions['A'].width = 22
    notes.column_dimensions['B'].width = 96
    for pair in (
        ('Campaign', campaign or 'not named'),
        ('Written', datetime.now().strftime('%d %b %Y %H:%M')),
        ('', ''),
        ('What is read back', 'Only two columns: "Send" and "Inspection id".'),
        ('', 'Everything else is written for reading and ignored on import.'),
        ('', 'The shaded columns are the ignored ones.'),
        ('', ''),
        ('Send', 'Put yes, y, x or 1 in it. Anything else means no.'),
        ('Inspection id', 'The inspection the joint\'s scans go on. Leave it '
                          'as it is to keep what the tool chose.'),
        ('Joint', 'The key. Do not edit it, and do not add rows for joints '
                  'the campaign does not have: they cannot be matched and '
                  'are reported back rather than guessed at.'),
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
        #: joint id -> the inspection somebody put against it.
        self.picks: Dict[str, str] = {}
        #: The joints marked to send.
        self.ticked: Set[str] = set()
        #: Joint ids in the file that this campaign does not have.
        self.strangers: List[str] = []
        #: Why it could not be read at all, if it could not.
        self.trouble: str = ''

    @property
    def ok(self) -> bool:
        return not self.trouble

    @property
    def count(self) -> int:
        """How many rows were understood."""
        return len(set(self.picks) | self.ticked)


def read(blob: bytes, known: Set[str]) -> Read:
    """
    A workbook back, read for the two columns that matter.

    `known` is the joints the campaign actually has. A row for anything else
    is collected and reported rather than applied: a mistyped key that
    silently matches nothing is how an import appears to work and does not.

    The columns are found by their headings rather than by position, because
    a spreadsheet that has been through a meeting has had columns moved.
    """
    out = Read()
    try:
        book = load_workbook(io.BytesIO(blob), read_only=True, data_only=True)
    except Exception as exc:                                  # noqa: BLE001
        logger.error(f'Could not read the workbook: {exc}')
        out.trouble = ('That file could not be opened as a workbook. Export '
                       'the table, edit that, and bring it back.')
        return out
    try:
        page = book[SHEET] if SHEET in book.sheetnames else book.worksheets[0]
        lines = page.iter_rows(values_only=True)
        try:
            headings = [str(c or '').strip().lower() for c in next(lines)]
        except StopIteration:
            out.trouble = 'That workbook is empty.'
            return out

        where = {}
        for name in ('joint', 'send', 'inspection id'):
            if name in headings:
                where[name] = headings.index(name)
        if 'joint' not in where:
            out.trouble = ('That workbook has no "Joint" column, so its rows '
                           'cannot be matched to anything.')
            return out

        for line in lines:
            joint = str(_at(line, where.get('joint')) or '').strip()
            if not joint:
                continue
            if joint not in known:
                if joint not in out.strangers:
                    out.strangers.append(joint)
                continue
            ident = str(_at(line, where.get('inspection id')) or '').strip()
            if ident:
                out.picks[joint] = ident
            if str(_at(line, where.get('send')) or '').strip().lower() in YES:
                out.ticked.add(joint)
    finally:
        book.close()
    return out


def _at(line, index: Optional[int]):
    if index is None or index >= len(line):
        return None
    return line[index]
