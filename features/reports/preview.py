"""
The shape of the spreadsheet, said before a run and after one.

Before a run the page draws a ghost of the file -- a block of rows for one
record and the row for a record with nothing linked -- and after one the
first of the real rows, merged as the workbook merges them. What a cell
says, which columns merge down a block, and how many rows each covers are
decided here, by the same rules as sheet.write.
"""

from datetime import date, datetime
from html import escape
from typing import Dict, List, Sequence

from domain import reporting
from domain.report_fields import FIELDS, LINE_ORDER, SOURCE_TITLES
from domain.reporting import Report
from features.reports import rules, sheet, wording


#: The most rows a run keeps to show, and the page draws: of all of them,
#: and of each rig's. The file has every row; the page is for seeing the
#: report is the one wanted. Kept whole, a twenty thousand row run held
#: every row and the workbook in memory for a day, once more each time it
#: was run again, and drew six and a half megabytes of table.
PREVIEW = 500
PREVIEW_PER_RIG = 100


def where_from(report: Report, key: str) -> str:
    """What a column will hold, said before there is anything in it."""
    found = FIELDS.get(key)
    if found is None:
        return ''
    if found.counts:
        return 'yes or no' if found.counts == 'exists' else 'a count'
    place = reporting.reach(report, found.source)
    if place is None:
        return ''
    if place == 'part':
        return f'per {wording.SPLIT.get(report.expand.over, "part")}'
    return f'from the {SOURCE_TITLES.get(found.source, found.source).lower()}'


def workbook_sheets(rig_names: Sequence[str], has_rig: bool = True,
                    name: str = '') -> List[str]:
    """
    The tabs the file will have, by the same rule as sheet.write: a sheet
    per rig and one of them all where there are several, and one sheet
    where the report has no Rig column to split by.
    """
    if not has_rig:
        return ['Summary', name or 'Report']
    if not rig_names:
        return ['Summary', 'one per rig', 'All Rigs']
    if len(rig_names) == 1:
        return ['Summary', rig_names[0]]
    return ['Summary', *rig_names, 'All Rigs']


def said(value) -> str:
    """A cell's value as the preview shows it -- as the workbook will."""
    if value is None or value == '':
        return ''
    if isinstance(value, bool):
        return 'Yes' if value else 'No'
    if isinstance(value, (datetime, date)):
        return value.strftime('%d-%b-%y')
    if isinstance(value, float):
        return f'{value:g}'
    return str(value)


def part_source(report: Report) -> str:
    if not report.expand or rules.split_problem(report):
        return ''
    return reporting.PART_SOURCE.get(report.expand.over, '')


def merged_keys(report: Report) -> List[str]:
    """
    The columns that do not change down a split row's block, and are
    merged in the file and in the preview: everything not off the part.
    """
    part = part_source(report)
    if not part:
        return []
    # A record chosen per line differs from line to line -- its date is
    # that line's -- so it is not merged down the joint.
    by_line = {link.source for link in report.links if link.per_part}
    return [k for k in report.columns
            if k in FIELDS and FIELDS[k].source != part
            and FIELDS[k].source not in by_line]


def merged_titles(report: Report, rows=None) -> List[str]:
    """The headers of `merged_keys`, as the sheet is headed with these rows."""
    keys = set(merged_keys(report))
    return [head for key, _, head in reporting.headers(report, FIELDS, rows)
            if key in keys]


def head_of(report: Report, rows, title: str) -> str:
    """
    The header of the first column titled `title` -- Rig, Joint Number --
    or ''. Two columns with that title are each headed with their record,
    and the first is the one the sheets are split and flagged by.
    """
    return next((head for key, label, head
                 in reporting.headers(report, FIELDS, rows)
                 if key in FIELDS and not FIELDS[key].spread
                 and label == title), '')


def ghost(report: Report) -> List[Dict]:
    """
    The shape of the file before there is anything in it.

    A block of rows for one record -- four for a joint split by line, two
    for "every" inspection -- then the row for a record with nothing
    linked, which is the one a report like this is usually for. Each cell
    is '' for a placeholder bar, text where the shape alone says what goes
    there (the line names, Yes and No), or None for a blank.
    """
    part = part_source(report)
    bad = rules.column_problems(report)
    links = [link for link in report.links
             if not rules.link_problem(report, link)]
    many = next((link for link in links if link.multiplies), None)

    if part == 'lines':
        parts = LINE_ORDER if report.expand.over == 'anomalies' \
            else ('Main Tube', 'Kill Line')
    elif part == 'welds':
        parts = ('A', 'B', 'C')
    elif part == 'parts':
        parts = ('Box end › Riser Hardware', 'Main tube › Main Tube',
                 'Pin end › Kill Line')
    elif many is not None:
        parts = (None, None)
    else:
        parts = (None,)

    linked_sources = {link.source for link in links}

    def cell(key: str, part_name, matched: bool):
        found = FIELDS.get(key)
        if found is None or key in bad:
            return None
        if found.spread:
            # Its columns are the fields the run finds, so before a run it
            # can only say what will be there.
            return 'a column per field found' if matched else None
        if found.counts:
            if matched:
                return 'Yes' if found.counts == 'exists' else '2'
            return 'No' if found.counts == 'exists' else '0'
        if not matched and found.source in linked_sources | {part}:
            return None
        if part == 'parts' and found.source == part and part_name:
            end, _, name = part_name.partition(' › ')
            said = {'label': part_name, 'end': end, 'name': name}
            if found.path in said:
                return said[found.path]
        elif part and found.source == part and found.path in ('part', 'name'):
            return part_name
        return ''

    out = []
    for name in parts:
        out.append({'block': 0, 'gap': '',
                    'cells': {k: cell(k, name, True) for k in report.columns}})
    kept = [link for link in links if not link.required]
    if kept:
        row = wording.ONE_ROW.get(report.spine, report.spine)
        first = kept[0]
        thing = wording.ATTACHED.get(first.source, first.source)
        which = ' that matches' if first.where else ''
        gap = (f'No {thing}{which}. The {row} stays, so the gap shows.'
               if any(link.keeps_record for link in kept) else '')
        out.append({'block': 1, 'gap': gap,
                    'cells': {k: cell(k, None, False)
                              for k in report.columns}})
    out.append({'block': 2, 'gap': '',
                'cells': {k: cell(k, parts[0], True)
                          for k in report.columns}})
    return out


def blocks_of(rows: Sequence[reporting.Row],
              by_line: Sequence[str] = ()) -> List[int]:
    """
    A block number per row: rows split from one record share one.

    `by_line` names links whose record is chosen per line, and so changes
    from line to line within one joint's block without ending it.
    """
    out = []
    seen = None
    block = -1
    for row in rows:
        mark = (id(row.spine),
                tuple(sorted((k, id(v)) for k, v in row.linked.items()
                             if k not in by_line)))
        if mark != seen:
            block += 1
            seen = mark
        out.append(block)
    return out


def spans(rows: Sequence[Dict]) -> List[int]:
    """
    How many rows each row's merged cells cover: the block's size on its
    first row and 0 on the rest, where the cell is not drawn at all.
    """
    out = []
    at = 0
    while at < len(rows):
        end = at
        while end + 1 < len(rows) and rows[end + 1]['block'] == rows[at]['block']:
            end += 1
        out.append(end - at + 1)
        out.extend([0] * (end - at))
        at = end + 1
    return out


def gaps_in(report: Report, rows: Sequence[reporting.Row]) -> Dict[str, int]:
    """How many rows' records had none of each link, by its source."""
    return {link.source: len({id(r.spine) for r in rows
                              if not r.matched(link.source)})
            for link in report.links}


def rig_of(cells: Dict, rig_title: str) -> str:
    """The rig a row is on, as its tab is named: a blank one is NO_RIG."""
    return str(cells.get(rig_title) or '') or sheet.NO_RIG


def rows_html(made: Dict, rows: Sequence[Dict]) -> str:
    """
    After a run: the rows of the real answer, merged as the file is.

    The first PREVIEW of them, written as one piece of HTML. Every row of
    a fleet was six and a half megabytes of table sent to the browser, for
    a page whose job is to show the report is the one wanted; the foot says
    how many there are, and the file has them all.
    """
    rows = list(rows[:PREVIEW])
    merge = set(made.get('merge') or ())
    span = spans(rows)
    titles = made['heads']
    out = []
    for at, row in enumerate(rows):
        cells = []
        for title in titles:
            if title in merge and span[at] == 0:
                continue
            value = row['cells'].get(title)
            number = isinstance(value, (int, float)) and \
                not isinstance(value, bool)
            attrs = ' class="num"' if number else ''
            if title in merge and span[at] > 1:
                attrs += f' rowspan="{span[at]}"'
            cells.append(f'<td{attrs}>{escape(said(value))}</td>')
        out.append(f'<tr>{"".join(cells)}<td class="end"></td></tr>')
    return ''.join(out)
