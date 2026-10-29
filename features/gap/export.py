"""
The comparison as one sheet: joints down the side, lines across the top.

It was four sheets -- a cover, a joint per row, a change per row, and the
joints that could not be compared -- and it was unusable. A change per row
turns forty joints into six hundred, and answers the wrong question:
nobody reads a comparison one finding at a time. They look for the joint
that moved, and to find it they need the whole rig in view.

So: one tab. A row per joint, a column per line, and the cell is what that
line's condition did. Everything at once, sortable by any column, and a
worsening is a coloured cell somebody finds by looking rather than by
scrolling.

The cell holds a condition and nothing deeper. A line's readings -- surface
finish by zone, dimensions at nought and ninety, seal depths -- are in the
inspection form where they can be looked at properly. A spreadsheet cell is
not the place to take a part to pieces, and doing it is what made the last
one unreadable.

Unchanged reads as the grade alone. Written "3 to 3" it is indistinguishable
at a glance from "2 to 4", and twenty of them on a row hide the one that
matters.
"""

import io
from datetime import datetime
from typing import Dict, List, Optional, Sequence, Tuple

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from core import cells
from domain import comparison as compare
from domain.comparison import Gap, Lone

HEADER_FILL = PatternFill('solid', fgColor='4A4A8A')
HEADER_FONT = Font(color='FFFFFF', bold=True, size=10)
GROUP_FILL = PatternFill('solid', fgColor='ECEAF5')

#: Worsening is the thing being looked for, so it is the thing that is
#: coloured. A part nobody could reach is the other half of the question --
#: not good news, no news -- and gets a colour of its own rather than
#: passing as a blank.
WORSE_FILL = PatternFill('solid', fgColor='F6D9D9')
BLOCKED_FILL = PatternFill('solid', fgColor='FBEED2')
GONE_FILL = PatternFill('solid', fgColor='ECEAF5')
#: Filled, not only lettered. Green text on white is invisible against a
#: coloured row two columns over, and a repair is worth finding as easily
#: as a deterioration -- it is the evidence that something was done.
BETTER_FILL = PatternFill('solid', fgColor='E0EFE5')
BETTER_FONT = Font(color='1F6B43', size=10)
WORSE_FONT = Font(color='97231C', bold=True, size=10)
QUIET_FONT = Font(color='8A8F96', size=10)

DATE_FORMAT = 'dd-mmm-yy'
RULE = Side(style='thin', color='D8DCE1')

#: The columns that name the joint, before the lines begin.
#:
#: No count of what worsened. The cells say which lines moved and the fill
#: says which way, so a column totalling them was a number beside its own
#: working -- and one more thing to keep in step with the row.
LEADS = ('Joint', 'Serial', 'Previous', 'Latest')


def columns_for(gaps: Sequence[Gap]) -> List[Tuple[str, str, str]]:
    """
    Every line any of these joints carries: (component, part, key).

    The union, not the first joint's. A joint carrying a hydraulic line the
    rest do not still needs a column, and the joints without it get a
    blank, which is the truthful cell.

    Ordered by `component_key`, so the columns run box end, main tube, pin
    end however Merit happened to order its record.
    """
    held: Dict[Tuple, Tuple[str, str, str]] = {}
    said: set = set()
    for gap in gaps:
        for shift in gap.shifts:
            key = (compare.component_key(shift.component),
                   compare.plain(shift.part))
            held.setdefault(key, (shift.component, shift.part,
                                  compare.plain(shift.part)))
            if said_in_a_cell(shift):
                said.add(key)
    # A column empty for every joint is width and nothing else. Merit lists
    # every part a riser could have, so NDT takes a column on a rig where
    # nobody recorded it once -- and a reader scans past it on every row.
    return [held[key] for key in sorted(held) if key in said]


def said_in_a_cell(shift) -> str:
    """What one line's condition did, short enough to read across a row."""
    if shift is None:
        return ''
    before = compare.grade_words(shift.before)
    after = compare.grade_words(shift.after)
    if shift.verdict == compare.SAME:
        if shift.after is None and shift.before is None:
            return ''
        return after
    if shift.verdict == compare.ADDED:
        return f'{after} (new)'
    if shift.verdict == compare.DROPPED:
        return f'{before} (gone)'
    return f'{before} → {after}'


def _dress(cell, shift):
    """A cell says what happened in its colour as well as in its words."""
    cell.alignment = Alignment(horizontal='center', vertical='center')
    cell.border = Border(left=RULE, right=RULE, top=RULE, bottom=RULE)
    if shift is None:
        return
    if shift.verdict == compare.WORSE:
        cell.fill = WORSE_FILL
        cell.font = WORSE_FONT
    elif shift.verdict == compare.BLOCKED:
        cell.fill = BLOCKED_FILL
    elif shift.verdict == compare.DROPPED:
        cell.fill = GONE_FILL
    elif shift.verdict == compare.BETTER:
        cell.fill = BETTER_FILL
        cell.font = BETTER_FONT
    elif shift.verdict == compare.SAME:
        cell.font = QUIET_FONT


def _title(page, site: str, gaps: Sequence[Gap], lone: Sequence[Lone],
           confirmed_only: bool, now: datetime, width: int) -> int:
    """
    What this is, in the first rows, because a file explains itself.

    Two lines and not four. The two that went explained the grade scale and
    the rules the read was made under, and they were the wrong length for a
    spreadsheet: a paragraph merged across twenty columns is a wall
    somebody scrolls past to reach the table. What a reader has to get
    right about a grade is in the column head and in the cell, where they
    are actually looking.

    Above the table rather than on a tab of its own, because a cover sheet
    is a tab somebody has to go and find.
    """
    figures = compare.summary(gaps)
    said = [
        f'Inspection gap analysis · {site or "not named"} '
        f'· written {now:%d %b %Y at %H:%M}',
        f'{figures["risers"]} joints compared against their own previous '
        f'inspection · {figures["worsened"]} with something worse '
        f'· {figures[compare.BLOCKED]} parts not reached '
        f'· {len(lone)} could not be compared, at the foot of this '
        'sheet'
        + (f' · confirmed inspections only'
           if confirmed_only else
           ' · confirmed, pending and draft inspections'),
    ]
    for row, line in enumerate(said, start=1):
        cell = cells.write(page.cell(row=row, column=1), line)
        cell.font = Font(bold=row == 1, size=11 if row == 1 else 9,
                         color='1A1D21' if row == 1 else '5A6069')
        cell.alignment = Alignment(vertical='center')
        page.merge_cells(start_row=row, start_column=1,
                         end_row=row, end_column=max(width, 6))
    return len(said) + 2


def _group_cell(page, row: int, first: int, last: int, label: str):
    if last > first:
        page.merge_cells(start_row=row, start_column=first,
                         end_row=row, end_column=last)
    cell = cells.write(page.cell(row=row, column=first), label)
    cell.fill = GROUP_FILL
    cell.font = Font(bold=True, size=9, color='4A4A8A')
    cell.alignment = Alignment(horizontal='center', vertical='center')


def _heads(page, first: int, columns, with_site: bool):
    """Two rows: which end of the joint, then which line on it."""
    leads = list(LEADS)
    if with_site:
        leads.insert(2, 'Site')
    group_row, head_row = first, first + 1

    for index, label in enumerate(leads, start=1):
        cell = cells.write(page.cell(row=head_row, column=index), label)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(vertical='center')

    # One merged cell per component over the lines that belong to it, so a
    # row of twenty line names still reads as box, body, pin.
    at = len(leads) + 1
    start, last = at, None
    for component, part, _key in columns:
        if last is not None and component != last:
            _group_cell(page, group_row, start, at - 1, last)
            start = at
        last = component
        cell = cells.write(page.cell(row=head_row, column=at), part)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal='center', vertical='bottom',
                                   wrap_text=True)
        page.column_dimensions[get_column_letter(at)].width = 13
        at += 1
    if last is not None:
        _group_cell(page, group_row, start, at - 1, last)

    widths = [14, 24, 26, 12, 12] if with_site else [14, 24, 12, 12]
    for index, width in enumerate(widths, start=1):
        page.column_dimensions[get_column_letter(index)].width = width
    page.row_dimensions[head_row].height = 30
    # Joint and serial stay put while somebody reads across the lines.
    page.freeze_panes = page.cell(row=head_row + 1, column=len(leads) + 1)
    return head_row + 1, len(leads)


def _rows(page, at: int, gaps: Sequence[Gap], columns, leads: int,
          with_site: bool) -> int:
    """A joint a row, worst first."""
    for gap in gaps:
        found = {compare.plain(shift.part): shift for shift in gap.shifts}
        lead = [gap.joint, gap.serial]
        if with_site:
            lead.append(gap.site)
        lead += [gap.previous.when, gap.latest.when]
        for index, value in enumerate(lead, start=1):
            cell = cells.write(page.cell(row=at, column=index), value)
            cell.border = Border(left=RULE, right=RULE, top=RULE, bottom=RULE)
        dates = 4 if with_site else 3
        page.cell(row=at, column=dates).number_format = DATE_FORMAT
        page.cell(row=at, column=dates + 1).number_format = DATE_FORMAT

        column = leads + 1
        for _component, _part, key in columns:
            shift = found.get(key)
            cell = cells.write(page.cell(row=at, column=column),
                               said_in_a_cell(shift) or None)
            _dress(cell, shift)
            column += 1
        at += 1
    return at


def _not_compared(page, at: int, lone: Sequence[Lone], width: int) -> int:
    """
    The joints this says nothing about, at the foot of the same sheet.

    On the sheet rather than beside it. A table of forty joints reads as a
    survey of the rig, and the ones only ever inspected once are what makes
    that untrue -- so they go where somebody will see them.
    """
    if not lone:
        return at
    at += 1
    cell = cells.write(page.cell(row=at, column=1),
                       f'Not compared — {len(lone)} joints with no '
                       'second inspection to compare against')
    cell.font = Font(bold=True, size=10, color='8A6414')
    page.merge_cells(start_row=at, start_column=1, end_row=at,
                     end_column=max(width, 6))
    at += 1
    for one in lone:
        cells.write(page.cell(row=at, column=1), one.joint)
        cells.write(page.cell(row=at, column=2), one.serial)
        when = cells.write(page.cell(row=at, column=3),
                           one.only.when if one.only else None)
        when.number_format = DATE_FORMAT
        cells.write(page.cell(row=at, column=4),
                    (one.only.kind if one.only else '') or one.why)
        for column in range(1, 5):
            page.cell(row=at, column=column).font = QUIET_FONT
        at += 1
    return at


def write(site: str, gaps: Sequence[Gap], lone: Sequence[Lone],
          confirmed_only: bool = True,
          now: Optional[datetime] = None) -> bytes:
    """
    The workbook, as bytes ready to hand to a browser.

    Only what it is given, which is what the page has ticked. An export
    quietly holding more than the screen did is how two people end up
    arguing from one filename.
    """
    now = now or datetime.now()
    gaps = sorted(gaps, key=lambda g: g.rank, reverse=True)
    columns = columns_for(gaps)
    with_site = len({gap.site for gap in gaps if gap.site}) > 1

    book = Workbook()
    page = book.active
    page.title = 'Gap analysis'
    width = len(LEADS) + (1 if with_site else 0) + len(columns)

    at = _title(page, site, gaps, lone, confirmed_only, now, width)
    at, leads = _heads(page, at, columns, with_site)
    at = _rows(page, at, gaps, columns, leads, with_site)
    _not_compared(page, at, lone, width)

    blob = io.BytesIO()
    book.save(blob)
    return blob.getvalue()


def filename(site: str, now: Optional[datetime] = None) -> str:
    """
    A name that says which sites and when.

    More than one site and the names are not worth the length: the sheet's
    own first row holds them, and a filename nobody can read is worse than
    a count.
    """
    now = now or datetime.now()
    names = [one.strip() for one in (site or '').split(',') if one.strip()]
    if len(names) > 1:
        keep = f'{len(names)}-sites'
    else:
        short = (names[0] if names else 'site').split('(')[0].strip()
        keep = ''.join(c for c in short.replace(' ', '_')
                       if c.isalnum() or c in '-_')
    return f'inspection-gaps-{keep or "site"}-{now:%Y%m%d-%H%M}.xlsx'
