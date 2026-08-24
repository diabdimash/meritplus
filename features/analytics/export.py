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
from typing import Dict, List, Optional, Sequence

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from domain import catalog
from features.analytics import documents as papers
from features.analytics import questions, workflow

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
        ('Joints read', str(sum(len(rig.joints) for rig in rigs))),
    ]
    for name, value in (chosen or {}).items():
        if value:
            said.append((f'Filter: {name}', _readable(name, value)))
    if not any((chosen or {}).values()):
        said.append(('Filters', 'none: everything read is here'))
    said.append(('', ''))
    said.append(('Note', 'These sheets hold exactly what the page showed, '
                         'filters and all. Read them beside the dashboard, '
                         'not instead of it.'))

    for name, value in said:
        page.append([name, value])
    for row in page.iter_rows(min_col=1, max_col=1):
        for cell in row:
            cell.font = Font(bold=True, size=10)
    return page


def _readable(name: str, value) -> str:
    if name == 'states':
        return ', '.join(catalog.riser_state_name(code) for code in value)
    if name == 'conditions':
        return ', '.join(catalog.riser_status_name(code).title()
                         for code in value)
    if name == 'standing':
        return ', '.join(questions.DUE_WORDS.get(one, one) for one in value)
    if name == 'within_days':
        return f'due within {value} days'
    if isinstance(value, (list, tuple, set)):
        return ', '.join(str(one) for one in value)
    return str(value)


def _joints_sheet(book: Workbook, rigs, now: datetime):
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
            page.append([
                rig.name, joint.account, joint.joint_number, joint.serial,
                joint.state_name, joint.condition_name.title(),
                joint.issued, joint.expires,
                questions.STATE_WORDS[joint.certificate_state(now)],
                joint.next_inspection, joint.inspection_type,
                questions.DUE_WORDS[joint.inspection_state(now)],
                (soonest - now).days if soonest else None,
            ])
            _dated(page, row, (7, 8, 10))
    return page


def _due_sheet(book: Workbook, rigs, now: datetime):
    """Only what needs something, soonest first. The work list."""
    page = _sheet(book, 'Needs doing',
                  ['Due', 'What', 'Rig', 'Joint', 'Serial', 'Due date',
                   'Days', 'Condition'],
                  [14, 14, 26, 14, 22, 13, 8, 14])
    listed = []
    for kind, what in ((questions.CERTIFICATE, 'Certificate'),
                       (questions.INSPECTION, 'Inspection')):
        for rig, joint in questions.attention_list(rigs, now, kind):
            listed.append((joint.due(kind), what, rig, joint, kind))
    listed.sort(key=lambda item: item[0] or datetime.max)

    row = 1
    for due, what, rig, joint, kind in listed:
        row += 1
        standing = (joint.certificate_state(now)
                    if kind == questions.CERTIFICATE
                    else joint.inspection_state(now))
        page.append([
            questions.DUE_WORDS[standing], what, rig.name,
            joint.joint_number, joint.serial, due,
            joint.days_left(now, kind), joint.condition_name.title(),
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
        page.append([
            one.state.title(),
            'Inspection' if one.kind == workflow.INSPECTIONS else 'Assessment',
            one.rig, one.joint, one.serial, one.type_name, one.raised_by,
            one.started, one.age(now),
        ])
        _dated(page, row, (8,))
    return page


def _documents_sheet(book: Workbook, found):
    page = _sheet(book, 'Documents',
                  ['Group', 'Kind', 'Title', 'Rig', 'Revision', 'Created',
                   'Issued', 'Expires', 'Size (KB)', 'File'],
                  [18, 28, 42, 26, 10, 13, 13, 13, 11, 34])
    row = 1
    for one in papers.recent(found):
        row += 1
        page.append([
            papers.GROUP_WORDS[one.group], one.type_name, one.title, one.rig,
            one.revision, one.created, one.issued, one.expires,
            round(one.size / 1024, 1) if one.size else None, one.filename,
        ])
        _dated(page, row, (6, 7, 8))
    return page


def write(destination, rigs: Sequence, records: Sequence = (),
          found: Sequence = (), chosen: Optional[Dict] = None,
          now: Optional[datetime] = None) -> Path:
    """
    Write the workbook. Returns where it went.

    Sheets are only made for what there is: a run with no documents read gets
    no empty Documents sheet, because an empty sheet reads as "nothing on file"
    rather than "not asked for".
    """
    now = now or datetime.now()
    destination = Path(destination)
    book = Workbook()

    _cover(book, rigs, chosen or {}, now)
    _joints_sheet(book, rigs, now)
    _due_sheet(book, rigs, now)
    # Only where there is something to put in it. A sheet called "Not moving"
    # holding nothing reads as nothing on file rather than nothing stuck, which
    # is the opposite of the truth and the better news of the two.
    if workflow.stuck(records, now):
        _workflow_sheet(book, records, now)
    if found:
        _documents_sheet(book, found)

    destination.parent.mkdir(parents=True, exist_ok=True)
    book.save(str(destination))
    return destination
