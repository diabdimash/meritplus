"""
The dashboard as a workbook.

A chart answers a question on screen; a spreadsheet goes into a meeting, gets
sorted three different ways and comes back with somebody's notes in it. So this
writes what is on screen, as it is on screen -- the same filters, the same
rows, in the same order -- rather than a dump of everything Merit holds. A
export that quietly contains more than the page did is worse than no export,
because the numbers stop agreeing.

One sheet per view, plus a first sheet saying what was asked for and when, so a
file found on somebody's desktop in three months still explains itself.
"""

from datetime import datetime
from pathlib import Path
from typing import Dict, Optional, Sequence

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from core import cells
from domain import catalog
from features.analytics import questions, todo, workflow

HEADER_FILL = PatternFill('solid', fgColor='8A4A5F')
HEADER_FONT = Font(color='FFFFFF', bold=True, size=10)
DATE_FORMAT = 'dd-mmm-yy'


def _sheet(book: Workbook, title: str, headings: Sequence[str],
           widths: Sequence[int]):
    page = book.create_sheet(title[:31])
    page.append(list(headings))
    for index, width in enumerate(widths, start=1):
        page.column_dimensions[get_column_letter(index)].width = width
    for cell in page[1]:
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(vertical='center')
    page.freeze_panes = 'A2'
    return page


def _dated(page, row: int, columns: Sequence[int]):
    for column in columns:
        page.cell(row=row, column=column).number_format = DATE_FORMAT


def _cover(book: Workbook, rigs, chosen: Dict, now: datetime):
    page = book.active
    page.title = 'What this is'
    page.column_dimensions['A'].width = 26
    page.column_dimensions['B'].width = 70

    said = [
        ('Merit Plus', 'Analytics export'),
        ('Written', now.strftime('%d %b %Y at %H:%M')),
        ('Rigs', ', '.join(rig.name for rig in rigs) or 'none'),
        ('Joints', str(sum(len(rig.joints) for rig in rigs))),
    ]
    # What the page was narrowed by, in its own words, and the two settings
    # that change what counts as due without narrowing anything.
    settings_only = ('Soon means', 'As at')
    narrowing = {name: value for name, value in (chosen or {}).items()
                 if value and name not in settings_only}
    for name, value in narrowing.items():
        said.append((f'Filter: {name}', _readable(name, value)))
    if not narrowing:
        said.append(('Filters', 'none: every joint read is here'))
    for name in settings_only:
        if (chosen or {}).get(name):
            said.append((name, str(chosen[name])))
    said.append(('', ''))
    said.append(('Note', 'These sheets hold exactly what the page showed, '
                         'filters and all. Read them beside the dashboard, '
                         'not instead of it.'))

    for name, value in said:
        cells.append(page, [name, value])
    for row in page.iter_rows(min_col=1, max_col=1):
        for cell in row:
            cell.font = Font(bold=True, size=10)
    return page


def _readable(name: str, value) -> str:
    if name == 'states':
        return ', '.join(catalog.riser_state_name(code) for code in value)
    if name == 'conditions':
        return ', '.join(questions.condition_words(code)
                         for code in value)
    if name == 'standing':
        return ', '.join(questions.DUE_WORDS.get(one, one) for one in value)
    if name == 'within_days':
        return f'due within {value} days'
    if isinstance(value, (list, tuple, set)):
        return ', '.join(str(one) for one in value)
    return str(value)


def _joints_sheet(book: Workbook, rigs, now: datetime, soon=None):
    """Every joint on screen, with both dates and both scales."""
    page = _sheet(book, 'Joints',
                  ['Rig', 'Customer', 'Joint', 'Serial', 'State', 'Condition',
                   'Certificate issued', 'Certificate expires',
                   'Certificate standing', 'Next inspection', 'Type',
                   'Inspection standing', 'Days to soonest'],
                  [26, 16, 14, 22, 15, 14, 17, 18, 19, 16, 10, 18, 15])
    row = 1
    for rig in rigs:
        for joint in rig.joints:
            row += 1
            soonest = joint.soonest()
            cells.append(page, [
                rig.name, joint.account, joint.joint_number, joint.serial,
                joint.state_name, joint.condition_name,
                joint.issued, joint.expires,
                questions.STATE_WORDS[joint.certificate_state(now, soon)],
                joint.next_inspection, joint.inspection_type,
                questions.DUE_WORDS[joint.inspection_state(now, soon)],
                (soonest - now).days if soonest else None,
            ])
            _dated(page, row, (7, 8, 10))
    return page


def _due_sheet(book: Workbook, rigs, records, now: datetime, soon=None):
    """
    Everything owed, whatever kind, latest first.

    The same list the page shows. It used to hold only certificates and
    inspections, so an assessment nobody had written and a draft somebody had
    left were on the page and not in the workbook.
    """
    page = _sheet(book, 'Everything to do',
                  ['Do what', 'Rig', 'Joint', 'Serial', 'Detail', 'Date',
                   'When', 'Days'],
                  [20, 26, 14, 22, 34, 13, 14, 8])
    row = 1
    for item in todo.gather(rigs, records, now, soon=soon):
        row += 1
        cells.append(page, [
            item.kind, item.rig, item.joint, item.serial, item.detail,
            item.when, item.says, item.days,
        ])
        _dated(page, row, (6,))
    return page


def _workflow_sheet(book: Workbook, records, now: datetime):
    page = _sheet(book, 'Not moving',
                  ['State', 'Kind', 'Rig', 'Joint', 'Serial', 'Type',
                   'Raised by', 'Started', 'Days'],
                  [12, 13, 26, 14, 22, 12, 20, 13, 8])
    row = 1
    for one in workflow.stuck(records, now):
        row += 1
        cells.append(page, [
            one.state.title(),
            'Inspection' if one.kind == workflow.INSPECTIONS else 'Assessment',
            one.rig, one.joint, one.serial, one.type_name, one.raised_by,
            one.started, one.age(now),
        ])
        _dated(page, row, (8,))
    return page


def write(destination, rigs: Sequence, records: Sequence = (),
          chosen: Optional[Dict] = None,
          now: Optional[datetime] = None, *, soon=None,
          asof: Optional[datetime] = None) -> Path:
    """
    Write the workbook. Returns where it went.

    `asof` and `soon` are the page's: the day it is placing the fleet at
    and how far ahead "soon" reaches. Left out, the due list counted soon
    as sixty days whatever the page said, and so disagreed with its strip.

    Sheets are only made for what there is: a run with nothing stuck gets no
    empty workflow sheet, because an empty sheet reads as "nothing on file"
    rather than "not asked for".

    No documents sheet. A list of every file on the fleet is not something
    anybody asked this workbook for -- it is the one sheet whose rows would
    say nothing about the joints the other three are about -- and the page
    no longer reads the library at all.
    """
    now = now or datetime.now()
    at = asof or now
    destination = Path(destination)
    book = Workbook()

    _cover(book, rigs, chosen or {}, now)
    _joints_sheet(book, rigs, at, soon)
    _due_sheet(book, rigs, records, at, soon)
    # Only where there is something to put in it. A sheet called "Not moving"
    # holding nothing reads as nothing on file rather than nothing stuck, which
    # is the opposite of the truth and the better news of the two.
    if workflow.stuck(records, at):
        _workflow_sheet(book, records, at)
    destination.parent.mkdir(parents=True, exist_ok=True)
    book.save(str(destination))
    return destination
