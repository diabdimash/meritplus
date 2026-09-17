"""
The comparison as a workbook.

Four sheets, each answering one question a person actually asks:

    What this is      what was compared, on which site, under which
                      rules, and when. A file found on a desktop in three
                      months has to explain itself.
    Joints            one row per riser, worst first.
    Changes           one row per sub-component that moved.
    Not compared      the risers this report says nothing about.

That last sheet is the one it would be easy to leave out, and the one that
makes the rest honest. A workbook listing forty joints reads as a survey of
the site; without the joints that had only ever been inspected once, it
is a survey of the joints that happened to qualify.

Only the risers ticked on screen are written. What the page shows and what
the file contains are the same set, deliberately: an export quietly holding
more than the screen did is how two people end up arguing from one filename.
"""

import io
from datetime import datetime
from typing import Dict, Optional, Sequence

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from features.gap import compare
from features.gap.compare import Gap, Lone

HEADER_FILL = PatternFill('solid', fgColor='4A4A8A')
HEADER_FONT = Font(color='FFFFFF', bold=True, size=10)

#: Worsening is the thing being looked for, so it is the thing that is
#: coloured. Nothing else is: a sheet where every row is shaded is a sheet
#: where nothing stands out.
WORSE_FILL = PatternFill('solid', fgColor='F6D9D9')
BLOCKED_FILL = PatternFill('solid', fgColor='FBEED2')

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


def _cover(book: Workbook, site: str, gaps: Sequence[Gap],
           lone: Sequence[Lone], confirmed_only: bool, now: datetime):
    page = book.active
    page.title = 'What this is'
    page.column_dimensions['A'].width = 30
    page.column_dimensions['B'].width = 78

    figures = compare.summary(gaps)
    said = [
        ('Merit Plus', 'Inspection gap analysis'),
        ('Written', now.strftime('%d %b %Y at %H:%M')),
        ('Sites', site or 'not named'),
        ('', ''),
        ('Compared', f'{figures["risers"]} joints, each against its own '
                     'previous inspection'),
        ('Something worse', f'{figures["worsened"]} joints'),
        ('Parts not reached', f'{figures[compare.BLOCKED]} across all joints'),
        ('Parts no longer recorded',
         f'{figures[compare.DROPPED]} across all joints'),
        ('Nothing changed', f'{figures["unchanged"]} joints'),
        ('Not compared', f'{len(lone)} joints, on the Not compared sheet'),
        ('', ''),
        ('Inspections used',
         'Confirmed only' if confirmed_only
         else 'Confirmed, pending and draft. Rejected inspections are never '
              'used.'),
        ('Not like for like',
         f'{figures["not_like_for_like"]} of the {figures["risers"]} pairs '
         'compare two different kinds of inspection'),
        ('', ''),
        ('Not listed',
         'A sub-component neither inspection recorded anything against -- no '
         'grade, no note -- is left out. Merit lists every component a joint '
         'could have, and an empty row is not a finding.'),
        ('', 'Weld conditions are left out as well: they are graded from '
             'scan results rather than from what an inspector can see. The '
             'Joints sheet counts what was passed over per joint.'),
        ('', ''),
        ('How to read a grade',
         'Merit grades a sub-component 1 (no damage) to 5 (severe). 0 means '
         'Access Not Permitted -- nobody could reach the part.'),
        ('', 'So a part that was 4 and is now 0 has not been repaired: it has '
             'not been looked at. Those are reported as "Not reached this '
             'time" and are never counted as an improvement.'),
        ('', 'A part recorded by one inspection and not the other is reported '
             'as such, not as a change to nothing.'),
    ]
    for row, (label, value) in enumerate(said, start=1):
        page.cell(row=row, column=1, value=label).font = Font(bold=True,
                                                              size=10)
        cell = page.cell(row=row, column=2, value=value)
        cell.alignment = Alignment(vertical='top', wrap_text=True)
    return page


def _joints(book: Workbook, gaps: Sequence[Gap]):
    page = _sheet(book, 'Joints', (
        'Joint', 'Serial', 'Site', 'Previous', 'Previous type', 'Latest',
        'Latest type', 'Days between', 'Like for like', 'Worse',
        'Not reached', 'No longer recorded', 'Newly recorded', 'Better',
        'Unchanged', 'Worst grade now', 'Left out', 'What happened',
    ), (14, 24, 26, 12, 14, 12, 14, 13, 13, 8, 12, 18, 15, 8, 10, 10, 60))

    for gap in gaps:
        counts = gap.counts
        page.append([
            gap.joint, gap.serial, gap.site,
            gap.previous.when, gap.previous.kind,
            gap.latest.when, gap.latest.kind,
            gap.days_between,
            'yes' if gap.like_for_like else 'no',
            counts[compare.WORSE], counts[compare.BLOCKED],
            counts[compare.DROPPED], counts[compare.ADDED],
            counts[compare.BETTER], counts[compare.SAME],
            gap.worst_grade_now,
            (gap.untouched + gap.welds) or None,
            gap.headline,
        ])
        row = page.max_row
        for column in (4, 6):
            page.cell(row=row, column=column).number_format = DATE_FORMAT
        page.cell(row=row, column=18).alignment = Alignment(vertical='center')
        if counts[compare.WORSE]:
            fill = WORSE_FILL
        elif counts[compare.BLOCKED]:
            fill = BLOCKED_FILL
        else:
            continue
        for column in range(1, 19):
            page.cell(row=row, column=column).fill = fill
    return page


def _changes(book: Workbook, gaps: Sequence[Gap]):
    """
    Every sub-component that moved, one to a row.

    Parts that read the same both times are left out. They are the bulk of
    any inspection and none of them is the reason somebody opened this file;
    the Joints sheet counts them, which is all an unchanged part earns.
    """
    page = _sheet(book, 'Changes', (
        'Joint', 'Serial', 'Site', 'Component', 'Sub-component', 'Before',
        'After', 'Grades moved', 'What happened',
        'Inspector notes, previous', 'Inspector notes, latest',
    ), (14, 24, 26, 18, 30, 10, 10, 13, 24, 60, 60))

    # Box-End, Main Tube, Pin-End -- the order the panel shows and the order
    # somebody walks a joint, so the sheet and the screen read the same way
    # round for anybody holding both.
    for gap in gaps:
        moved = [one for _component, parts in gap.by_component
                 for one in parts if one.verdict != compare.SAME]
        for shift in moved:
            page.append([
                gap.joint, gap.serial, gap.site, shift.component,
                shift.part,
                compare.grade_words(shift.before),
                compare.grade_words(shift.after),
                shift.steps or None,
                compare.VERDICT_WORDS.get(shift.verdict, shift.verdict),
                shift.notes_before,
                shift.notes,
            ])
            row = page.max_row
            # Both inspectors' words, side by side. The newest one alone does
            # not say what changed: a part graded 3 on each visit with a
            # different note against it each time has not moved a grade and
            # is not the same part it was.
            for column in (10, 11):
                page.cell(row=row, column=column).alignment = Alignment(
                    vertical='top', wrap_text=True)
            fill = (WORSE_FILL if shift.verdict == compare.WORSE else
                    BLOCKED_FILL if shift.verdict == compare.BLOCKED else None)
            if fill is None:
                continue
            for column in range(1, 12):
                page.cell(row=row, column=column).fill = fill
    return page


def _not_compared(book: Workbook, lone: Sequence[Lone]):
    page = _sheet(book, 'Not compared', (
        'Joint', 'Serial', 'Site', 'Why', 'Only inspection', 'Type',
        'Status',
    ), (14, 24, 26, 26, 16, 14, 14))
    for one in lone:
        page.append([
            one.joint, one.serial, one.site, one.why,
            one.only.when if one.only else None,
            one.only.kind if one.only else '',
            one.only.status if one.only else '',
        ])
        page.cell(row=page.max_row, column=5).number_format = DATE_FORMAT
    return page


def write(site: str, gaps: Sequence[Gap], lone: Sequence[Lone],
          confirmed_only: bool = True,
          now: Optional[datetime] = None) -> bytes:
    """The workbook, as bytes ready to hand to a browser."""
    now = now or datetime.now()
    gaps = sorted(gaps, key=lambda g: g.rank, reverse=True)

    book = Workbook()
    _cover(book, site, gaps, lone, confirmed_only, now)
    _joints(book, gaps)
    _changes(book, gaps)
    _not_compared(book, lone)

    blob = io.BytesIO()
    book.save(blob)
    return blob.getvalue()


def filename(site: str, now: Optional[datetime] = None) -> str:
    """
    A name that says which sites and when.

    More than one site and the names are not worth the length: the cover
    sheet holds them, and a filename nobody can read is worse than a count.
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
