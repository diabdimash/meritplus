"""
A report as a workbook: a sheet per rig, a combined one, and a summary.

The layout is the same whatever the report says, because the report says
what the columns are and the workbook has no opinion about that. What it
has an opinion about is the three things every one of these reports was
hand-written to do:

  * One sheet per rig, plus an All Rigs sheet with the rig on the left.
    A joint number is only unique within a rig, so a combined sheet
    without that column has rows that cannot be told apart.
  * A block that reads as one entry. A joint expanded over four lines
    repeats its number four times, and merging the cells that do not
    change down the block is what makes it readable rather than a wall.
  * The thing worth looking at, marked. A joint appearing twice in a
    report of latest assessments means it was assessed twice, which is
    the finding -- so it is tinted rather than left to be counted.

Nothing here is required. A report with no expansion has no blocks to
merge and nothing is merged; one over a single rig gets one sheet and no
All Rigs. The options are the layout deciding what applies, not somebody
being asked to configure a spreadsheet.
"""

import io
import re
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Sequence

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.merge import MergedCellRange

from core import cells

HEADER_FILL = PatternFill('solid', fgColor='4A4A8A')
HEADER_FONT = Font(color='FFFFFF', bold=True, size=10)
TITLE_FONT = Font(bold=True, size=12)
QUIET_FONT = Font(color='8A8F96', size=10)
#: A row worth a second look -- a joint that appears more than once.
FLAG_FILL = PatternFill('solid', fgColor='FDF3D0')
#: A merged cell's text, in the middle of the rows it covers.
MIDDLE = Alignment(vertical='center', wrap_text=True)

#: How a date reads, the same as every other workbook this app writes.
#:
#: Merit keeps dates as timestamps, so an assessed date arrives carrying a
#: time somebody never entered -- 2026-07-03 07:00:00 in a column headed
#: Assessed Date, where the seven o'clock is an artefact of the epoch
#: being read in local time. Formatted rather than turned into text, so
#: the cell stays a date and sorts and filters as one.
DATE_FORMAT = 'dd-mmm-yy'

#: Excel refuses these in a sheet name, and silently truncates past 31.
BANNED = re.compile(r'[\\/*?:\[\]]')
LIMIT = 31

#: What an empty cell says. Blank rather than "N/A": a column of blanks
#: reads as nothing recorded, which is what it is, and sorts together.
EMPTY = ''

#: The sheet, and the summary line, for rows with no rig. The page's
#: preview names its tab the same, so the two can be compared.
NO_RIG = 'Unknown rig'


def tab_name(wanted: str, taken: Sequence[str] = ()) -> str:
    """
    A sheet name Excel will accept, and that has not been used already.

    Two rigs whose names differ past the thirty-first character would both
    truncate to the same thing, and openpyxl answers that by quietly
    renaming the second, so a sheet somebody went looking for is not where
    they looked. Numbered here instead, where it can at least be seen.

    Compared whatever their capitals, as Excel compares them: a rig called
    "summary" beside the Summary sheet is the same name to it, and openpyxl
    made it "summary1".
    """
    clean = BANNED.sub('-', cells.safe(str(wanted or 'Sheet'))).strip() \
        or 'Sheet'
    clean = clean[:LIMIT]
    used = {str(one).casefold() for one in taken}
    if clean.casefold() not in used:
        return clean
    for number in range(2, 100):
        suffix = f' ({number})'
        shorter = f'{clean[:LIMIT - len(suffix)]}{suffix}'
        if shorter.casefold() not in used:
            return shorter
    return clean[:LIMIT]


def _said(value: Any) -> Any:
    """A value as a cell holds it."""
    if value is None:
        return EMPTY
    if isinstance(value, bool):
        return 'Yes' if value else 'No'
    if isinstance(value, (datetime, date, int, float, str)):
        return value
    return str(value)


def _put(page, row: int, column: int, value: Any):
    """
    One cell, written through core.cells: a note from Merit can hold a
    character the file format refuses, or begin with "=" and be taken for
    a formula by whoever opens the workbook.
    """
    return cells.write(page.cell(row=row, column=column), value)


def _dress_head(page, titles: Sequence[str], row: int) -> None:
    for column, title in enumerate(titles, start=1):
        cell = _put(page, row, column, title)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(vertical='center', wrap_text=True)
    page.freeze_panes = page.cell(row=row + 1, column=1)


def _widths(page, titles: Sequence[str], rows: Sequence[Dict]) -> None:
    for index, title in enumerate(titles, start=1):
        longest = len(str(title))
        for row in rows[:400]:
            longest = max(longest, len(str(_said(row.get(title)))))
        page.column_dimensions[get_column_letter(index)].width = \
            min(42, max(10, longest + 2))


#: A row may say outright which block it belongs to, under this key, which
#: is never a column title. The builder does: it knows which rows were split
#: from one record, and guessing from the values cannot -- a joint whose
#: lines were each read from a different assessment carries a different
#: date on every line and is still one joint.
BLOCK = '\x00block'


def _blocks(rows: Sequence[Dict], over: str) -> List[tuple]:
    """
    Runs of consecutive rows that belong to one entry, as (first, last).

    Consecutive on purpose. Two separate assessments of one joint are two
    blocks and must stay two: merging them because the joint number
    matches would hide the duplicate the report exists to show.
    """
    said = bool(rows) and BLOCK in rows[0]
    out, start = [], 0
    for index in range(1, len(rows) + 1):
        if said:
            ended = (index == len(rows)
                     or rows[index].get(BLOCK) != rows[start].get(BLOCK))
        else:
            ended = (index == len(rows)
                     or rows[index].get(over) != rows[start].get(over)
                     or _changed_beyond(rows[index], rows[start], over))
        if ended:
            if index - start > 1:
                out.append((start, index - 1))
            start = index
    return out


def _changed_beyond(row: Dict, first: Dict, over: str) -> bool:
    """
    Whether anything that identifies the entry has changed.

    A block is one entry, so a row whose date differs starts a new one even
    where the joint number matches. That is what tells a joint assessed
    twice from a joint with four lines.
    """
    for key, value in first.items():
        if key == over:
            continue
        if 'Date' in key and row.get(key) != value:
            return True
    return False


def _merge_blocks(page, titles: Sequence[str], rows: Sequence[Dict],
                  first_row: int, repeated: Sequence[str]) -> None:
    """Merge the cells that do not change down each block."""
    if not repeated or len(rows) < 2:
        return
    lead = repeated[0]
    columns = [list(titles).index(title) + 1 for title in repeated
               if title in titles]
    for start, last in _blocks(rows, lead):
        for column in columns:
            _merge(page, first_row + start, first_row + last, column)
            page.cell(row=first_row + start, column=column).alignment = \
                MIDDLE


def _merge(page, top: int, bottom: int, column: int) -> None:
    """
    One column of one block merged, added to the sheet directly.

    openpyxl's merge_cells first checks the new range against every merge
    the sheet already has -- a scan each time, so the sheet's merges cost
    the square of their number, and twenty thousand rows of joints split by
    line took a minute and a half to write. These are each one column of
    one block and cannot overlap, so the check could only ever pass. The
    rest is merge_cells's own second step: every cell under the first made
    a MergedCell, the borders carried across.
    """
    letter = get_column_letter(column)
    merged = MergedCellRange(page, f'{letter}{top}:{letter}{bottom}')
    page.merged_cells.ranges.add(merged)
    page._clean_merge_range(merged)


def _flag_repeats(page, titles: Sequence[str], rows: Sequence[Dict],
                  first_row: int, on: str, within: str = '') -> List[str]:
    """
    Tint the identifying cell wherever its value appears in more than one
    block, and return those values for the summary.

    `within` names a column the value is only unique inside -- the rig, on
    the All Rigs sheet, because joint 12 on one rig and joint 12 on another
    are two joints, and tinting both said each had been assessed twice.
    """
    if on not in titles:
        return []
    column = list(titles).index(on) + 1
    blocks = _blocks(rows, on) or [(i, i) for i in range(len(rows))]
    # A row starts an entry if it starts a block or is in none. Said with a
    # set of the rows inside blocks: asked of every block for every row, it
    # was the square of the sheet, and the slowest part of writing one.
    inside = {i for a, b in blocks for i in range(a + 1, b + 1)}
    starts = {i for i in range(len(rows)) if i not in inside}

    def key(index):
        value = rows[index].get(on)
        if value in (None, ''):
            return None
        return (rows[index].get(within), value) if within else value

    counted: Dict[Any, int] = {}
    for index in sorted(starts):
        found = key(index)
        if found is not None:
            counted[found] = counted.get(found, 0) + 1

    twice = {found for found, many in counted.items() if many > 1}
    for index in sorted(starts):
        if key(index) in twice:
            page.cell(row=first_row + index, column=column).fill = FLAG_FILL
    return sorted(str(found[1] if within else found) for found in twice)


def _write(page, titles: Sequence[str], rows: Sequence[Dict], heading: str,
           repeated: Sequence[str] = (), flag_on: str = '',
           within: str = '') -> List[str]:
    _put(page, 1, 1, heading).font = TITLE_FONT
    _dress_head(page, titles, 3)
    for offset, row in enumerate(rows):
        for column, title in enumerate(titles, start=1):
            cell = _put(page, 4 + offset, column, _said(row.get(title)))
            if isinstance(cell.value, (datetime, date)):
                cell.number_format = DATE_FORMAT
    _widths(page, titles, rows)
    _merge_blocks(page, titles, rows, 4, repeated)
    return _flag_repeats(page, titles, rows, 4, flag_on, within) \
        if flag_on else []


def write(name: str, titles: Sequence[str], rows: Sequence[Dict],
          rig_column: str = 'Rig', repeated: Sequence[str] = (),
          flag_on: str = '') -> bytes:
    """
    The workbook, as bytes.

    `repeated` names the columns that do not change down a block and are
    merged. `flag_on` names the column to tint where its value turns up in
    more than one block.
    """
    book = Workbook()
    book.remove(book.active)

    by_rig: Dict[str, List[Dict]] = {}
    for row in rows:
        by_rig.setdefault(str(row.get(rig_column) or ''), []).append(row)
    several = len(by_rig) > 1

    summary = book.create_sheet('Summary')
    taken = ['Summary']

    flagged: Dict[str, List[str]] = {}
    if several:
        for rig, theirs in by_rig.items():
            tab = tab_name(rig or NO_RIG, taken)
            taken.append(tab)
            flagged[rig] = _write(book.create_sheet(tab), titles, theirs,
                                  f'{name} - {rig or NO_RIG}', repeated,
                                  flag_on)
        combined = tab_name('All Rigs', taken)
        taken.append(combined)
        _write(book.create_sheet(combined), titles, list(rows),
               f'{name} - all rigs', repeated, flag_on, within=rig_column)
    else:
        only = next(iter(by_rig), '')
        tab = tab_name(only or name, taken)
        taken.append(tab)
        flagged[only] = _write(book.create_sheet(tab), titles, list(rows),
                               f'{name} - {only}' if only else name,
                               repeated, flag_on)

    _summarise(summary, name, titles, by_rig, flagged, flag_on)
    held = io.BytesIO()
    book.save(held)
    return held.getvalue()


def _summarise(page, name: str, titles: Sequence[str],
               by_rig: Dict[str, List[Dict]], flagged: Dict[str, List[str]],
               flag_on: str) -> None:
    """
    What this report is and what it covers, on the sheet it opens on.

    A workbook that opens on a wall of rows says nothing about where it
    came from, and one sent on to somebody else says even less.
    """
    _put(page, 1, 1, name).font = TITLE_FONT
    _put(page, 2, 1, f'Generated {datetime.now():%d %b %Y at %H:%M}') \
        .font = QUIET_FONT

    _dress_head(page, ['Rig', 'Rows'] + ([f'{flag_on} more than once']
                                         if flag_on else []), 4)
    at = 5
    for rig, theirs in sorted(by_rig.items()):
        _put(page, at, 1, rig or NO_RIG)
        _put(page, at, 2, len(theirs))
        if flag_on:
            repeats = flagged.get(rig) or []
            _put(page, at, 3, ', '.join(repeats[:20]) if repeats else EMPTY)
        at += 1

    _put(page, at + 1, 1, 'Total').font = Font(bold=True)
    _put(page, at + 1, 2, sum(len(t) for t in by_rig.values())) \
        .font = Font(bold=True)
    _put(page, at + 3, 1, 'Columns').font = QUIET_FONT
    _put(page, at + 3, 2, ', '.join(titles)).font = QUIET_FONT

    page.column_dimensions['A'].width = 28
    page.column_dimensions['B'].width = 12
    page.column_dimensions['C'].width = 60


def filename(name: str) -> str:
    safe = re.sub(r'[^A-Za-z0-9 _-]', '', str(name or 'Report')).strip()
    return f'{safe or "Report"} {datetime.now():%Y%m%d-%H%M}.xlsx'
