"""
Report Builder: pick a report, pick the rigs, get a spreadsheet.

A library and a workbench. The reports somebody keeps on the left, the one
in hand on the right -- most visits are "run the monthly list" rather than
"design something", and a page opening on a blank builder makes the common
case do the rare case's work.

The workbench, top to bottom:

  What the report is   a line per choice, each joined to the one above:
                       One row per [riser] / with [the latest] [assessment]
                       / where [Status is Confirmed] / and [whether there
                       is any] [inspection] / split into [each line]. The
                       highlighted words are the controls.
  The spreadsheet      the columns as the header row of the file, each
                       tagged with the record it comes from and dragged to
                       where it should sit. Before a run a ghost of the
                       file's shape; after one, the real rows, a tab per
                       sheet.
  Run on               the rigs, what it will ask Merit for, and the run,
                       with anything stopping it listed underneath.

Every choice depends on the ones above it, and the page never decides that
itself: features/reports/rules.py says what each step allows and why not,
and this draws an option that does not fit greyed with that reason beside
it. A change that strands something already chosen marks it in red and
lists it under Run, rather than deleting what somebody built.

The look is a working tool's, not a poster's: 13px text, controls the
height of a line of it, and colour kept for what the colour means -- the
record a column comes from, and what is wrong.

What this page does not do is decide anything about reports. The shape of
one is domain/reporting.py, the fields domain/report_fields.py, what is
allowed rules.py, the reading gather.py and the workbook sheet.py.
"""

import asyncio
import json
from dataclasses import replace
from datetime import date, datetime
from html import escape
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence

from nicegui import ui

from config.settings import settings
from core import session, sites
from core.api_client import MeritAPIClient
from core.job_manager import JobStatus, job_manager
from core.logger import logger
from domain import reporting
from domain.report_fields import FIELDS, LINE_ORDER, SOURCE_TITLES
from domain.reporting import CHOICE, DATE, NUMBER, Attach, Expand, Narrow, Report
from features.reports import gather, look, rules, saved, sheet, wording
from features.reports.rules import ON_PARTS, ON_ROWS, Option, on_link
from ui import blocks, sitepicker
from ui.layout import app_shell, require_sign_in

KIND = 'report'

#: The built-in offered first on the start screen.
QUICK_START = 'Latest remaining life per line'


#: A choice list longer than this gets a box to find a value in.
FIND_FROM = 8

#: The most rows a run keeps to show, and the page draws: of all of them,
#: and of each rig's. The file has every row; the page is for seeing the
#: report is the one wanted. Kept whole, a twenty thousand row run held
#: every row and the workbook in memory for a day, once more each time it
#: was run again, and drew six and a half megabytes of table.
PREVIEW = 500
PREVIEW_PER_RIG = 100

#: The columns a new report starts with, by what a row is.
STARTING_COLUMNS = {
    'risers': ('risers.site_name', 'risers.joint_number',
               'risers.serial_number', 'risers.state'),
    'assessments': ('risers.site_name', 'risers.joint_number',
                    'assessments.assessed_date', 'assessments.assessor',
                    'assessments.inspection_type',
                    'assessments.status_name'),
    'inspections': ('risers.site_name', 'risers.joint_number',
                    'inspections.date', 'inspections.type',
                    'inspections.status', 'inspections.created_by'),
    'operations': ('operations.rig_name', 'operations.well_name',
                   'operations.latched', 'operations.unlatched',
                   'operations.days'),
    'library': ('library.rig', 'library.title', 'library.type_name',
                'library.number', 'library.issued', 'library.expires'),
    'bolts': ('bolts.rig', 'bolts.serial_number', 'bolts.kind',
              'bolts.state', 'bolts.condition', 'bolts.next_inspection',
              'bolts.next_inspection_type'),
    'bolt_inspections': ('bolt_inspections.rig',
                         'bolt_inspections.serial_number',
                         'bolt_inspections.kind', 'bolt_inspections.date',
                         'bolt_inspections.type',
                         'bolt_inspections.status'),
}

#: The columns that come with linking something, so a link shows up in the
#: spreadsheet the moment it is made.
LINKED_COLUMNS = {
    'assessments': ('assessments.assessed_date', 'assessments.status_name'),
    'inspections': ('inspections.date', 'inspections.type'),
    'certificates': ('certificates.number', 'certificates.expires'),
    'operations': ('operations.well_name', 'operations.latched'),
    'bolt_inspections': ('bolt_inspections.date', 'bolt_inspections.type'),
    'daily_reports': ('daily_reports.day', 'daily_reports.max_wave_height',
                      'daily_reports.max_riser_angle'),
}

SPLIT_COLUMNS = {
    'anomalies': ('lines.part', 'lines.remaining_life'),
    'recorded_anomalies': ('lines.part', 'lines.severity'),
    'welds': ('welds.name', 'welds.life'),
    'parts': ('parts.end', 'parts.name', 'parts.grade_number',
              'parts.notes'),
}

#: Column dragging. Native drag and drop, sent to the server as one move;
#: the grip also takes the arrow keys, for anybody not using a mouse.
DRAG_JS = """<script>
(function () {
  if (window.rpDrag) return;
  window.rpDrag = true;
  var held = null;
  function clear() {
    document.querySelectorAll('.rp-drop-before, .rp-drop-after')
      .forEach(function (x) {
        x.classList.remove('rp-drop-before', 'rp-drop-after');
      });
  }
  function side(th, e) {
    var r = th.getBoundingClientRect();
    return e.clientX > r.left + r.width / 2;
  }
  document.addEventListener('dragstart', function (e) {
    var th = e.target.closest && e.target.closest('[data-rp-col]');
    if (!th) return;
    held = th.getAttribute('data-rp-col');
    e.dataTransfer.effectAllowed = 'move';
    e.dataTransfer.setData('text/plain', held);
    th.classList.add('rp-dragging');
  });
  document.addEventListener('dragend', function () {
    document.querySelectorAll('.rp-dragging')
      .forEach(function (x) { x.classList.remove('rp-dragging'); });
    clear();
    held = null;
  });
  document.addEventListener('dragover', function (e) {
    var th = e.target.closest && e.target.closest('[data-rp-col]');
    if (!th || !held) return;
    e.preventDefault();
    clear();
    th.classList.add(side(th, e) ? 'rp-drop-after' : 'rp-drop-before');
  });
  document.addEventListener('drop', function (e) {
    var th = e.target.closest && e.target.closest('[data-rp-col]');
    if (!th || !held) return;
    e.preventDefault();
    var to = th.getAttribute('data-rp-col');
    if (to !== held) {
      emitEvent('rp_move', {key: held, to: to, after: side(th, e)});
    }
    clear();
  });
  document.addEventListener('keydown', function (e) {
    var grip = e.target.closest && e.target.closest('[data-rp-grip]');
    if (!grip || (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight')) return;
    e.preventDefault();
    emitEvent('rp_step', {key: grip.getAttribute('data-rp-grip'),
                          step: e.key === 'ArrowLeft' ? -1 : 1});
  });
})();
</script>"""


# ------------------------------------------------- the decisions, testable

def shown(reports: Sequence[Report], find: str) -> List[Report]:
    """The reports a search leaves, matched on the name or the sentence."""
    wanted = (find or '').strip().casefold()
    if not wanted:
        return list(reports)
    return [r for r in reports
            if wanted in r.name.casefold()
            or wanted in wording.sentence(r).casefold()]


def moved(columns: Sequence[str], key: str, step: int) -> tuple:
    """The columns with one moved a place left (-1) or right (+1)."""
    out = list(columns)
    if key not in out:
        return tuple(out)
    at = out.index(key)
    to = at + step
    if 0 <= to < len(out):
        out[at], out[to] = out[to], out[at]
    return tuple(out)


def placed(columns: Sequence[str], key: str, to: str, after: bool) -> tuple:
    """The columns with `key` dropped before or after `to`."""
    out = [k for k in columns if k != key]
    if key not in columns or to not in out:
        return tuple(columns)
    at = out.index(to) + (1 if after else 0)
    out.insert(at, key)
    return tuple(out)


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


def starting(spine: str, name: str) -> Report:
    """A new report of somebody's own, ready to run as it stands."""
    return Report(name=name, spine=spine,
                  columns=STARTING_COLUMNS.get(spine, ()))


def _add_columns(columns: Sequence[str], extra: Sequence[str]) -> tuple:
    return tuple(columns) + tuple(k for k in extra if k not in columns)


def _new_link(source: str, reduce: str = 'latest') -> Attach:
    return Attach(source, on=gather.JOINS.get(source, 'riser_id'),
                  to=gather.LINK_TO.get(source, 'id'),
                  by=gather.NEWEST_BY.get(source, ''), reduce=reduce)


def linked(report: Report, source: str) -> Report:
    """The report with `source` linked to its rows, and its columns added."""
    if report.link(source) is not None:
        return report
    return replace(report.with_link(_new_link(source)),
                   columns=_add_columns(report.columns,
                                        LINKED_COLUMNS.get(source, ())))


def unlinked(report: Report, source: str) -> Report:
    """
    The report without its link to `source`.

    Its columns and conditions stay, and are flagged: removing them
    unasked is how a careful set of twelve columns becomes four without
    anybody noticing which went.
    """
    return report.without_link(source)


def relinked(report: Report, old: str, new: str) -> Report:
    """The link to `old` swapped for one to `new`, in the same place."""
    link = report.link(old)
    if link is None or old == new or report.link(new) is not None:
        return report
    made = _new_link(new, link.reduce)
    return replace(report,
                   links=tuple(made if one.source == old else one
                               for one in report.links),
                   columns=_add_columns(report.columns,
                                        LINKED_COLUMNS.get(new, ())))


def reduced(report: Report, source: str, how: str) -> Report:
    """One link's records reduced another way."""
    link = report.link(source)
    if link is None or link.reduce == how:
        return report
    extra = {'exists': (f'{source}.found',), 'count': (f'{source}.count',)}
    return replace(report.with_link(replace(link, reduce=how)),
                   columns=_add_columns(report.columns,
                                        extra.get(how, ())))


def per_parted(report: Report, source: str, on: bool) -> Report:
    """
    The link taking each part from its own record, or all from one.

    Turned on, Assessed Date is added if it is not a column: each line may
    then come from a different assessment, and without the date nobody can
    see which, or check it.
    """
    link = report.link(source)
    if link is None or link.per_part == on:
        return report
    made = report.with_link(replace(link, per_part=on))
    if on and source == 'assessments':
        made = replace(made, columns=_add_columns(
            made.columns, ('assessments.assessed_date',)))
    return made


def required(report: Report, source: str, on: bool) -> Report:
    link = report.link(source)
    if link is None:
        return report
    return report.with_link(replace(link, required=on))


def split(report: Report, over: str) -> Report:
    """The report with its rows split over `over`, or not split ('')."""
    if not over:
        return replace(report, expand=None)
    if report.expand and report.expand.over == over:
        return report
    if over == 'anomalies':
        # Every line, blank or not: a line nothing was recorded on is part
        # of the answer, and filtering it out unasked hid the hydraulic
        # lines and every joint never given a remaining life.
        made = Expand(over=over, order=LINE_ORDER, order_on='part')
    elif over == 'recorded_anomalies':
        made = Expand(over=over, order=LINE_ORDER, order_on='part')
    elif over == 'welds':
        made = Expand(over=over, order=('A', 'B', 'C'), order_on='name')
    else:
        made = Expand(over=over)
    return replace(report, expand=made,
                   columns=_add_columns(report.columns,
                                        SPLIT_COLUMNS.get(over, ())))


def conditions_in(report: Report, place: str) -> tuple:
    if place == ON_ROWS:
        return report.where
    if place == ON_PARTS:
        return report.expand.where if report.expand else ()
    link = report.link(rules.linked_source(place))
    return link.where if link else ()


def _with_conditions(report: Report, place: str, items: tuple) -> Report:
    if place == ON_ROWS:
        return replace(report, where=items)
    if place == ON_PARTS:
        if report.expand:
            return replace(report, expand=replace(report.expand, where=items))
        return report
    link = report.link(rules.linked_source(place))
    if link is None:
        return report
    return report.with_link(replace(link, where=items))


def with_rule(report: Report, place: str, at: Optional[int],
              rule: Narrow) -> Report:
    """The report with a condition added (at None) or one replaced."""
    items = list(conditions_in(report, place))
    if at is None or not 0 <= at < len(items):
        items.append(rule)
    else:
        items[at] = rule
    return _with_conditions(report, place, tuple(items))


def without_rule(report: Report, place: str, at: int) -> Report:
    items = tuple(r for i, r in enumerate(conditions_in(report, place))
                  if i != at)
    return _with_conditions(report, place, items)


def place_of_column(report: Report, key: str) -> Optional[str]:
    """Where a condition on this column would go, or None if it cannot."""
    found = FIELDS.get(key)
    if found is None or not found.path:
        return None
    reach = reporting.reach(report, found.source)
    if reach in ('spine', 'spine.riser'):
        return ON_ROWS
    if reach == 'part':
        return ON_PARTS
    if reach and reach.startswith('link.'):
        return on_link(found.source)
    return None


def _part_source(report: Report) -> str:
    if not report.expand or rules.split_problem(report):
        return ''
    return reporting.PART_SOURCE.get(report.expand.over, '')


def merged_keys(report: Report) -> List[str]:
    """
    The columns that do not change down a split row's block, and are
    merged in the file and in the preview: everything not off the part.
    """
    part = _part_source(report)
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
    part = _part_source(report)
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


# -------------------------------------------------------------------- page

def create_reports_page():
    """Compose the page."""
    if not require_sign_in():
        return

    app_shell('Report Builder',
              'Pick what each row is and which columns it carries, then run '
              'it across your rigs')
    ui.add_head_html('<style>' + blocks.CSS + sitepicker.CSS + look.CSS
                     + '</style>')
    ui.add_body_html(sitepicker.JS)
    ui.add_body_html(DRAG_JS)

    state: Dict = {
        'reports': saved.mine(),
        'chosen': None,
        'view': 'edit',
        'find': '',
        'sites': [],
        'owner': session.current().id,
        'job': None,
        'made': None,         # what the last run produced, for `made_for`
        'made_for': '',       # which report: saved.identity, not its name
        'made_as': '',        # what it asked then: saved.definition
        'failed': '',
        'cancelled': False,
        'stale': False,       # it finished, but the report had changed
        'editing': False,
        'renaming': False,
        'tab': '',
        'note': ('saved', 'Saved'),
        'seen': None,
    }
    state['chosen'] = state['reports'][0] if state['reports'] else None
    _restore(state)

    with ui.element('div').classes('rp-shell page-width'):
        state['library'] = ui.element('section') \
            .classes('rp-card rp-lib-card').props('aria-label="Reports"')
        with ui.element('div').classes('rp-main'):
            state['head'] = ui.element('div')
            state['start'] = ui.element('div')
            state['builder'] = ui.element('div')
            state['status'] = ui.element('div')
            state['sheet'] = ui.element('div')
            state['runbar'] = ui.element('section').classes('rp-runbar') \
                .props('aria-label="Run on"')
            with state['runbar']:
                with ui.element('div').classes('rp-runbar-row'):
                    ui.html('<h2 class="rp-h">Run on</h2>')
                    state['picker'] = sitepicker.Picker(
                        roster=sites.options(), chosen=list(state['sites']),
                        on_change=lambda chosen: _resite(state, chosen),
                        add_label='Add rig',
                        empty_words='No rig yet', most=2, compact=True)
                    # The rigs the picker shows, which leave out any the
                    # roster no longer has -- so a run cannot include a rig
                    # that is on nobody's screen.
                    state['sites'] = list(state['picker'].chosen)
                    state['picker'].draw()
                    state['run'] = ui.element('div') \
                        .classes('rp-runbar-row')
                state['blockers'] = ui.element('div')

    # Where dialogs are made. Made inside the menu that asked for one, a
    # dialog went with the menu as it closed, and never opened.
    state['dialogs'] = ui.element('div')
    ui.on('rp_move', lambda e: _dropped(state, getattr(e, 'args', None)))
    ui.on('rp_step', lambda e: _stepped(state, getattr(e, 'args', None)))
    _redraw(state)
    ui.timer(0.7, lambda: _tick(state))


def _restore(state: Dict):
    """
    Pick up a run this person started before reloading or leaving.

    The file waits on the server; the page used to forget it the moment it
    was reloaded, and the report had to be run again to be downloaded.
    """
    jobs = job_manager.get_jobs_for(state['owner'], kind=KIND)
    if not jobs:
        return
    latest = max(jobs, key=lambda j: j.created_at)
    found = _report_of(state, latest.payload)
    if found is None:
        return
    state['chosen'] = found
    state['sites'] = list(latest.payload.get('sites', []))
    if latest.status in (JobStatus.QUEUED, JobStatus.RUNNING):
        state['job'] = latest.id
    else:
        _finished(state, latest)


def _report_of(state: Dict, payload: Dict) -> Optional[Report]:
    """
    The report a run was of, by which report it is rather than its name:
    renamed while it ran, it is still that report's run. A run from before
    reports had ids is found by its name.
    """
    wanted = payload.get('id', '')
    found = next((r for r in state['reports']
                  if wanted and saved.identity(r) == wanted), None)
    if found is None and not wanted:
        found = next((r for r in state['reports']
                      if r.name == payload.get('report', '')), None)
    return found


def _redraw(state: Dict, *parts: str):
    every = ('library', 'head', 'start', 'builder', 'status', 'sheet', 'run')
    for part in parts or every:
        {'library': _draw_library, 'head': _draw_head, 'start': _draw_start,
         'builder': _draw_builder, 'status': _draw_status,
         'sheet': _draw_sheet, 'run': _draw_run}[part](state)
    runbar = state.get('runbar')
    if _alive(runbar):
        runbar.set_visibility(state['view'] == 'edit'
                              and state['chosen'] is not None)


def _locked(state: Dict) -> bool:
    report = state['chosen']
    return report is not None and saved.is_built_in(report.name)


def _mine(state: Dict) -> bool:
    """Whether what the last run left -- rows, a failure -- is this report's."""
    report = state['chosen']
    return report is not None and state['made_for'] == saved.identity(report)


def _result(state: Dict) -> Optional[Dict]:
    """
    The last run's rows, if they answer the report as it stands: of this
    report, and of this definition of it -- an edit since means they are
    the answer to something else.
    """
    if not _mine(state) or state['made'] is None \
            or state['made_as'] != saved.definition(state['chosen']):
        return None
    return state['made']


# ---------------------------------------------------------------- library

def _draw_library(state: Dict):
    spot = state.get('library')
    if not _alive(spot):
        return
    spot.clear()
    with spot, ui.element('div').classes('rp-lib'):
        ui.button('New report', icon='add',
                  on_click=lambda: _new(state)) \
            .props('unelevated no-caps dense').classes('rp-new w-full')
        box = ui.input(placeholder='Find a report', value=state['find']) \
            .props('outlined dense clearable hide-bottom-space '
                   'aria-label="Find a report"').classes('w-full rp-find')
        with box.add_slot('prepend'):
            ui.icon('search').classes('text-sm')
        box.on_value_change(lambda e: _find(state, e.value))
        state['shelves'] = ui.element('div') \
            .classes('flex flex-col gap-3 w-full')
        _draw_shelves(state)


def _draw_shelves(state: Dict):
    spot = state.get('shelves')
    if not _alive(spot):
        return
    spot.clear()
    found = shown(state['reports'], state['find'])
    theirs = [r for r in found if not saved.is_built_in(r.name)]
    built = [r for r in found if saved.is_built_in(r.name)]
    searching = bool(state['find'].strip())
    with spot:
        for title, items in (('Your reports', theirs),
                             ('Templates', built)):
            with ui.element('div').classes('rp-shelf'):
                ui.html(f'<div class="rp-shelf-head"><span class="rp-shelf-'
                        f'name">{title}</span><span class="rp-shelf-count">'
                        f'{len(items)}</span></div>')
                if title == 'Templates':
                    ui.html('<div class="rp-shelf-hint">Ship with the app. '
                            'Copy one to make it yours.</div>')
                if not items:
                    words = ('Nothing here matches.' if searching
                             else 'None yet. Use New report above, or copy '
                                  'a template below.')
                    ui.html(f'<div class="rp-none">{words}</div>')
                # Your own reports scroll past twenty rows, so the templates
                # under them stay in reach however many there are.
                with ui.element('div').classes(
                        'rp-shelf-list' + (' own' if title == 'Your reports'
                                           else '')):
                    for report in items:
                        _library_item(state, report)


def _library_item(state: Dict, report: Report):
    """
    One report in the list, on one line: its name -- the whole sentence on
    hover -- and what can be done with it, there, rather than only once it
    is open.
    """
    chosen = state['chosen']
    on = chosen is not None and chosen.name == report.name \
        and state['view'] == 'edit'
    built = saved.is_built_in(report.name)
    colour = look.SOURCE_COLOURS.get(report.spine, '#5f6b7a')
    with ui.element('div').classes(f'rp-item{" on" if on else ""}'):
        pick = ui.element('button').classes('rp-item-pick').props(
            'type=button' + (' aria-current=true' if on else ''))
        _attrs(pick, title=wording.sentence(report))
        pick.on('click', lambda r=report: _choose(state, r))
        with pick:
            ui.html(f'<span class="rp-item-name"><span class="rp-dot" '
                    f'style="background:{colour}"></span><span class="rp-'
                    f'item-text">{escape(report.name)}</span></span>',
                    tag='span').classes('flex min-w-0')
        if built:
            copy = ui.button(icon='content_copy',
                             on_click=lambda r=report: _duplicate(state, r)) \
                .props('flat round dense size=sm') \
                .classes('rp-item-act').tooltip('Copy to make it yours')
            _attrs(copy, aria_label=f'Copy {report.name} to make it yours')
            return
        actions = ui.button(icon='more_vert') \
            .props('flat round dense size=sm').classes('rp-item-act')
        _attrs(actions, aria_label=f'Actions for {report.name}')
        with actions:
            with ui.menu().classes('rp-menu'):
                _option_item(Option('rename', 'Rename'), False,
                             lambda _, r=report: _rename_from_list(state, r))
                _option_item(Option('copy', 'Duplicate'), False,
                             lambda _, r=report: _duplicate(state, r))
                _option_item(Option('delete', 'Delete…'), False,
                             lambda _, r=report: _confirm_delete(state, r))


def _rename_from_list(state: Dict, report: Report):
    """Open the report, then put the cursor in its name."""
    chosen = state['chosen']
    if chosen is None or chosen.name != report.name \
            or state['view'] != 'edit':
        _choose(state, report)
    _start_rename(state)


def _find(state: Dict, wanted: Optional[str]):
    state['find'] = wanted or ''
    _draw_shelves(state)


def _choose(state: Dict, report: Report):
    state['chosen'] = report
    state['view'] = 'edit'
    state['editing'] = False
    state['renaming'] = False
    state['tab'] = ''
    state['note'] = ('saved', 'Saved')
    _redraw(state)


def _new(state: Dict):
    state['chosen'] = None
    state['view'] = 'start'
    _redraw(state)


# ------------------------------------------------------------------- head

def _draw_head(state: Dict):
    spot = state.get('head')
    if not _alive(spot):
        return
    spot.clear()
    report = state['chosen']
    # The page's own heading is the shell's, as on every other page; this is
    # the open report's bar, a card like the rest of what is under it.
    with spot, ui.element('section').classes('rp-card rp-head') \
            .props('aria-label="This report"'):
        with ui.element('div').classes('rp-head-text'):
            with ui.element('div').classes('rp-title-row'):
                if report is None:
                    ui.html('<h2 class="rp-title-text">New report</h2>')
                    ui.html('<span class="rp-state quiet">Saved once you '
                            'choose what a row is</span>')
                    return
                # The name is text, as long as it is; a box only to rename.
                # An input sized to its own text cut the last letters off.
                if state['renaming'] and not _locked(state):
                    title = ui.input(value=report.name) \
                        .props('outlined dense hide-bottom-space autofocus '
                               'aria-label="Report name"').classes('rp-title')
                    state['title'] = title
                    title.on('blur', lambda: _rename(state, title.value))
                    title.on('keydown.enter',
                             lambda: _rename(state, title.value))
                    title.on('keydown.esc', lambda: _stop_rename(state))
                    ui.html('<span class="rp-title-keys">Enter to save · Esc '
                            'to cancel</span>')
                else:
                    ui.html(f'<h2 class="rp-title-text">'
                            f'{escape(report.name)}</h2>')
                    if not _locked(state):
                        ui.button(icon='edit',
                                  on_click=lambda: _start_rename(state)) \
                            .props('flat round dense size=sm '
                                   'aria-label="Rename report"') \
                            .classes('rp-title-pen').tooltip('Rename')
                kind, words = ('quiet', 'Template · read-only') \
                    if _locked(state) else state['note']
                icon = {'saved': 'check', 'quiet': 'lock',
                        'bad': 'error_outline'}[kind]
                if not state['renaming']:
                    with ui.element('span').classes(f'rp-state {kind}'):
                        ui.icon(icon)
                        ui.html(escape(words), tag='span')
            colour = look.SOURCE_COLOURS.get(report.spine, '#5f6b7a')
            ui.html(f'<p class="rp-head-says"><span class="rp-dot" style="'
                    f'background:{colour}"></span><span>'
                    f'{escape(wording.brief(report))}</span></p>')
        if report is None:
            return
        locked = _locked(state)
        with ui.element('div').classes('flex gap-1.5 items-center'):
            if locked:
                ui.button('Copy to edit', icon='content_copy',
                          on_click=lambda: _duplicate(state)) \
                    .props('unelevated no-caps dense').classes('rp-small-btn')
            else:
                ui.button('Duplicate', icon='content_copy',
                          on_click=lambda: _duplicate(state)) \
                    .props('flat no-caps dense').classes('rp-quiet-btn')
            with ui.button(icon='more_horiz') \
                    .props('flat dense aria-label="More actions"') \
                    .classes('rp-quiet-btn rp-icon-btn'):
                with ui.menu().classes('rp-menu'):
                    _option_item(
                        Option('rename', 'Rename', enabled=not locked,
                               why='Templates keep their names. Copy one to '
                                   'name your own.'),
                        False, lambda _: _start_rename(state))
                    _option_item(Option('copy', 'Copy to edit' if locked
                                        else 'Duplicate'), False,
                                 lambda _: _duplicate(state))
                    _option_item(
                        Option('delete', 'Delete…',
                               enabled=not _locked(state),
                               why='Templates ship with the app.'),
                        False, lambda _: _confirm_delete(state))


def _rename(state: Dict, wanted: str):
    # Enter saves, and the box going then blurs it: the second is a no-op.
    if not state['renaming']:
        return
    state['renaming'] = False
    report = state['chosen']
    wanted = (wanted or '').strip()
    if report is None or not wanted or wanted == report.name:
        _draw_head(state)
        return
    problem = saved.name_problem(wanted)
    if problem:
        ui.notify(problem, type='warning')
        _draw_head(state)
        return
    # A first look at the list this page has; the file, which may hold a
    # name somebody else has saved since, is asked as it saves.
    taken = {r.name for r in state['reports'] if r.name != report.name}
    if wanted in taken:
        ui.notify(f'There is already a report called {wanted}',
                  type='warning')
        _draw_head(state)
        return
    _change(state, replace(report, name=wanted))


def _start_rename(state: Dict):
    """Turn the name into a box, all of it selected."""
    if state['chosen'] is None or _locked(state):
        return
    state['renaming'] = True
    _draw_head(state)
    title = state.get('title')
    if _alive(title):
        title.run_method('select')


def _stop_rename(state: Dict):
    state['renaming'] = False
    _draw_head(state)


def _duplicate(state: Dict, report: Optional[Report] = None):
    report = report or state['chosen']
    made = saved.copy_of(report, {r.name for r in state['reports']})
    _keep_new(state, made)


def _keep_new(state: Dict, made: Report):
    """
    Save a new report under its name or the next one free in the file --
    somebody else may have taken it since this page read the list -- and
    open it.
    """
    try:
        made = saved.keep_new(made)
    except Exception as exc:
        logger.error(f'could not save report: {exc}')
        ui.notify(_not_saved(exc, 'That report could not be saved'),
                  type='negative', multi_line=True)
        return
    state['reports'] = saved.mine()
    _choose(state, _same_report(state['reports'], made) or made)


def _same_report(reports: Sequence[Report],
                 report: Report) -> Optional[Report]:
    """`report` as it is in a list read again, found by which report it is."""
    wanted = saved.identity(report)
    return next((r for r in reports if saved.identity(r) == wanted), None)


def _not_saved(exc: Exception, words: str) -> str:
    """
    What to tell somebody a save failed with. The saved reports file
    unreadable, or a name taken, says so; anything else is the plain words.
    """
    if isinstance(exc, (saved.Unreadable, saved.NameTaken)):
        return str(exc)
    if isinstance(exc, ValueError) and str(exc):
        return str(exc)
    return words


def _confirm_delete(state: Dict, report: Optional[Report] = None):
    report = report or state['chosen']
    with state['dialogs'], ui.dialog() as dialog, \
            ui.card().classes('rp-dlg'):
        dialog.on('hide', dialog.delete)
        ui.html(f'<div class="rp-dlg-title">Delete {escape(report.name)}?'
                f'</div><div class="rp-quiet" style="margin-top:6px;">The '
                f'definition goes for everyone on this deployment. Files '
                f'already downloaded are not affected.</div>')
        with ui.element('div').classes('rp-dlg-foot'):
            ui.button('Cancel', on_click=dialog.close) \
                .props('flat no-caps dense').classes('rp-quiet-btn')
            ui.button('Delete', on_click=lambda: (dialog.close(),
                                                  _delete(state, report))) \
                .props('unelevated no-caps dense color=negative') \
                .classes('rp-small-btn')
    dialog.open()


def _delete(state: Dict, report: Optional[Report] = None):
    report = report or state['chosen']
    try:
        saved.drop(report.name, report.id)
    except Exception as exc:
        logger.error(f'could not delete report {report.name!r}: {exc}')
        ui.notify(_not_saved(exc, 'That report could not be deleted'),
                  type='negative', multi_line=True)
        return
    state['reports'] = saved.mine()
    chosen = state['chosen']
    if chosen is None or saved.identity(chosen) == saved.identity(report):
        _choose(state, state['reports'][0])
    else:
        _draw_shelves(state)


# ------------------------------------------------------------------ start

def _draw_start(state: Dict):
    spot = state.get('start')
    if not _alive(spot):
        return
    spot.clear()
    if state['view'] != 'start':
        return
    with spot, ui.element('section').classes('rp-card rp-start') \
            .props('aria-labelledby="start-q"'):
        ui.html('<h2 id="start-q" class="rp-start-q">What should each row '
                'of the spreadsheet be?</h2><p class="rp-start-sub">Everything '
                'else hangs off this: you can link other records to it, '
                'filter, and split rows afterwards.</p>')
        quick = next((r for r in saved.BUILT_IN
                      if r.name == QUICK_START), None)
        if quick is not None:
            # The report asked for most, one click away: nobody should
            # have to learn how a line's condition works to get it.
            card = ui.element('button').classes('rp-quick') \
                .props('type=button')
            card.on('click', lambda: _keep_new(state, saved.copy_of(
                quick, {x.name for x in state['reports']})))
            with card:
                ui.html('<span class="rp-quick-tag">Most asked</span>'
                        f'<span class="rp-quick-name">{escape(QUICK_START)}'
                        '</span><span class="rp-quick-means">Every joint, '
                        'every line, each line\'s remaining life from the '
                        'newest confirmed assessment that recorded it — '
                        'with that assessment\'s date beside it.</span>',
                        tag='span').classes('flex flex-col gap-0.5')
            ui.html('<div class="rp-label" style="margin-top:16px;">Or '
                    'start from what each row should be</div>')
        with ui.element('div').classes('rp-spines'):
            for option in rules.spine_options():
                card = ui.element('button').classes('rp-spine') \
                    .props('type=button')
                card.on('click', lambda o=option: _begin(state, o.value))
                with card:
                    ui.html(f'<span class="rp-spine-name">One row per '
                            f'{escape(option.label)}</span>'
                            f'<span class="rp-spine-means">'
                            f'{escape(option.hint)}.</span>'
                            f'<span class="rp-spine-eg">e.g. '
                            f'{escape(rules.EXAMPLES[option.value])}</span>',
                            tag='span').classes('flex flex-col gap-1 h-full')
        with ui.element('div').classes('rp-copies'):
            ui.html('<div class="rp-label">Or copy a built-in report</div>')
            with ui.element('div').classes('rp-chip-row'):
                for report in saved.BUILT_IN:
                    ui.button(report.name,
                              on_click=lambda r=report: _keep_new(
                                  state, saved.copy_of(
                                      r, {x.name for x in state['reports']}))) \
                        .props('flat no-caps dense').classes('rp-copy')


def _begin(state: Dict, spine: str):
    row = wording.ONE_ROW.get(spine, spine)
    name = saved.untaken(f'Every {row}', {r.name for r in state['reports']})
    _keep_new(state, starting(spine, name))


# ---------------------------------------------------------------- builder

def _draw_builder(state: Dict):
    spot = state.get('builder')
    if not _alive(spot):
        return
    spot.clear()
    report = state['chosen']
    if report is None or state['view'] != 'edit':
        return
    with spot:
        # A template says so in the bar above, with Copy to edit beside it.
        if _result(state) is not None and not state['editing']:
            _draw_fold(state, report)
            return
        with ui.element('section').classes('rp-card') \
                .props('aria-labelledby="what-h"'):
            with ui.element('div').classes('rp-card-head ruled'):
                ui.html('<h2 id="what-h" class="rp-h">What the report is</h2>')
                ui.html('<span class="rp-note">Greyed choices say why '
                        'not.</span>')
            # The split is drawn above the links where one of them picks a
            # record per line: "that line" needs the rows to be lines, and
            # the builder reads top to bottom in the order it is done, as
            # the sentence does.
            split_first = bool(report.expand) and any(
                link.per_part for link in report.links)
            with ui.element('div').classes('rp-clauses'):
                _clause_spine(state, report)
                _clause_conditions(state, report, ON_ROWS)
                if split_first:
                    _clause_split(state, report)
                    _clause_conditions(state, report, ON_PARTS)
                for at, link in enumerate(report.links):
                    _clause_link(state, report, link, first=at == 0)
                _clause_add_link(state, report)
                if not split_first:
                    _clause_split(state, report)
                    if report.expand:
                        _clause_conditions(state, report, ON_PARTS)


def _draw_fold(state: Dict, report: Report):
    """After a run: what was asked, in one line, with the way back in."""
    with ui.element('section').classes('rp-card rp-fold'):
        ui.html('<span class="rp-h">The report</span>') \
            .style('flex: 0 0 auto;')
        ui.html(f'<span>{escape(wording.sentence(report))}</span>') \
            .classes('rp-fold-says')
        if not _locked(state):
            ui.button('Edit', icon='edit',
                      on_click=lambda: _edit_again(state)) \
                .props('flat no-caps dense').classes('rp-quiet-btn')


def _edit_again(state: Dict):
    state['editing'] = True
    _draw_builder(state)


def _clause(join: str, *, sub: bool = False, bad: bool = False):
    """One line of the definition: the joining word, the controls, a remove."""
    row = ui.element('div').classes(
        f'rp-clause{" sub" if sub else ""}{" bad" if bad else ""}')
    with row:
        ui.html(f'<span class="rp-join">{escape(join)}</span>')
        what = ui.element('div').classes('rp-what')
        end = ui.element('div').classes('rp-end')
    return what, end


def _hint(text: str):
    if text:
        ui.html(f'<span class="rp-hint">{escape(text)}</span>')


def _clause_spine(state: Dict, report: Report):
    what, _ = _clause('One row per')
    locked = _locked(state)
    options = rules.spine_options()
    current = next((o for o in options if o.value == report.spine), None)
    with what:
        _token(current.label if current else report.spine, options,
               report.spine, lambda v: _change(state, replace(
                   report, spine=v)),
               'What one row is', locked)
        if report.spine == 'risers':
            ui.checkbox('include scrapped and not-in-programme',
                        value=report.whole_fleet,
                        on_change=lambda e: _change(state, replace(
                            report, whole_fleet=bool(e.value)))) \
                .props('dense size=xs' + (' disable' if locked else '')) \
                .classes('rp-tick-box')


def _clause_link(state: Dict, report: Report, link: Attach, first: bool):
    locked = _locked(state)
    problem = rules.link_problem(report, link)
    what, end = _clause('with' if first else 'and', bad=bool(problem))
    reduces = rules.reduce_options(report, link.source)
    with what:
        _token(next((o.label for o in reduces if o.value == link.reduce),
                    wording.REDUCED.get(link.reduce, link.reduce)),
               reduces, link.reduce,
               lambda v: _change(state, reduced(report, link.source, v)),
               'Which of them', locked)
        _token(wording.ATTACHED.get(link.source, link.source),
               rules.link_options(report, current=link.source), link.source,
               lambda v: _change(state, relinked(report, link.source, v)),
               'Linked record', locked, bad=bool(problem))
        if problem:
            _why(problem)
        elif link.source == 'certificates':
            _hint('one read per riser')
        elif link.per_part:
            _hint(f'read {"oldest" if link.reduce == "first" else "newest"} '
                  f'first, up to {gather.MOST_PER_JOINT} a joint')
        elif gather.detail_rules(link):
            # A condition only the detail answers: read until one passes.
            _hint(f'by {rules.BY.get(link.source, "date")}, read '
                  + ('newest' if link.reduce == 'latest' else 'oldest')
                  + f' first until one passes, up to '
                    f'{gather.MOST_PER_JOINT} a joint'
                  if link.reduce in ('latest', 'first') else
                  'each one read to check its conditions')
        elif link.source == 'operations':
            _hint("on the riser's rig"
                  + (', by latch date' if link.keeps_record
                     and not link.multiplies else ''))
        elif link.reduce in ('latest', 'first'):
            _hint(f'by {rules.BY.get(link.source, "date")}')
    if not locked:
        with end:
            _remove_button(f'Remove the linked '
                           f'{wording.ATTACHED.get(link.source, "record")}',
                           lambda: _change(state,
                                           unlinked(report, link.source)))
    _clause_parts(state, report, link)
    _clause_conditions(state, report, on_link(link.source))
    _clause_required(state, report, link)


def _clause_parts(state: Dict, report: Report, link: Attach):
    """
    Where the rows are split into this record's parts: whether they all
    come from one record -- the default -- or each from its own. One flag
    for the link, so every condition on a part means the same thing.
    """
    if not report.expand or report.expand.over not in reporting.PART_LISTS \
            or report.expand.carried_by(report) != f'link.{link.source}':
        return
    options = rules.per_part_options(report, link)
    current = options[1] if link.per_part else options[0]
    one, many = rules.part_words(report)
    what, _ = _clause('taking', sub=True)
    with what:
        _token(current.label, options, current.value,
               lambda v: _change(state, per_parted(report, link.source,
                                                   v == 'own')),
               f'Where the {many} come from', _locked(state))
        if link.per_part:
            _hint(f'{many} can come from different '
                  f'{wording.plural(wording.ATTACHED.get(link.source, "record"))}'
                  f' — the Assessed Date column shows which')
        else:
            _hint(f'one date for the whole joint')


def _clause_required(state: Dict, report: Report, link: Attach):
    what, _ = _clause('', sub=True)
    row = wording.ONE_ROW.get(report.spine, report.spine)
    thing = wording.ATTACHED.get(link.source, 'record')
    with what:
        ui.checkbox(f'leave out {wording.plural(row)} with no {thing}'
                    + (' that matches' if link.where else ''),
                    value=link.required,
                    on_change=lambda e: _change(state, required(
                        report, link.source, bool(e.value)))) \
            .props('dense size=xs'
                   + (' disable' if _locked(state) else '')) \
            .classes('rp-tick-box')


def _clause_add_link(state: Dict, report: Report):
    options = rules.link_options(report)
    if not options:
        return
    enabled = [o for o in options if o.enabled]
    if report.links and not enabled:
        return
    what, _ = _clause('with' if not report.links else 'and')
    with what:
        _add_menu('Link a record' if not report.links
                  else 'Link another record', options, None,
                  lambda v: _change(state, linked(report, v)),
                  _locked(state) or not enabled)
        if not enabled:
            _why(options[0].why, quiet=True)
        elif not report.links:
            _hint('optional — its latest, every one, or a count of them')


def _clause_split(state: Dict, report: Report):
    locked = _locked(state)
    problem = rules.split_problem(report)
    options = rules.split_options(report)
    if not options and not report.expand:
        return
    what, end = _clause('split into', bad=bool(problem))
    with what:
        if report.expand:
            current = next((o for o in options
                            if o.value == report.expand.over), None)
            _token(current.label if current else report.expand.over,
                   options, report.expand.over,
                   lambda v: _change(state, split(report, v)),
                   'Split into', locked, bad=bool(problem))
            if problem:
                _why(problem)
            elif current:
                _hint(current.hint)
        else:
            enabled = [o for o in options if o.enabled]
            _add_menu('Split rows', options, None,
                      lambda v: _change(state, split(report, v)),
                      locked or not enabled)
            if not enabled:
                _why(options[0].why, quiet=True)
            else:
                said = [o.label.removeprefix('each ') for o in enabled
                        if o.value != 'recorded_anomalies']
                _hint('optional — a row per ' + ' or '.join(said))
    if report.expand and not locked:
        with end:
            _remove_button('Stop splitting rows',
                           lambda: _change(state, split(report, '')))


def _clause_conditions(state: Dict, report: Report, place: str):
    locked = _locked(state)
    items = conditions_in(report, place)
    problems = rules.condition_problems(report)
    sub = place != ON_ROWS
    join = {ON_ROWS: 'where', ON_PARTS: 'keeping'}.get(place, 'where')
    bad = any((place, at) in problems for at in range(len(items)))
    choosable = [c for c in rules.condition_fields(report, place)
                 if c.option.enabled]
    if sub and not items and (locked or not choosable):
        return
    what, _ = _clause(join, sub=sub, bad=bad)
    with what:
        for at, rule in enumerate(items):
            _condition_chip(state, report, place, at, rule,
                            problems.get((place, at), ''), locked)
        if not locked and choosable:
            ui.button('Condition', icon='add',
                      on_click=lambda: _edit_condition(state, place)) \
                .props('flat no-caps dense').classes('rp-add')
        if not items:
            row = wording.ONE_ROW.get(report.spine, report.spine)
            source = rules.linked_source(place)
            _hint({ON_ROWS: f'optional — only the {wording.plural(row)} that match',
                   ON_PARTS: 'optional — which of them get a row'}.get(
                place, f'optional — which '
                       f'{wording.plural(wording.ATTACHED.get(source, "record"))}'
                       f' count'))


def _condition_chip(state: Dict, report: Report, place: str, at: int,
                    rule: Narrow, problem: str, locked: bool):
    found = rules.field_for(report, place, rule.field)
    title = found.title if found else wording.plainly(rule.field)
    if rule.field.startswith('riser.') and report.spine != 'risers':
        title = f'Riser {title.lower()}'
    operator = rules.operator_of(rule, found)
    words = dict(rules.OPERATORS.get(found.kind if found else '', ())) \
        or dict(rules.OPERATORS[reporting.TEXT])
    op = words.get(operator, operator)
    clause = wording.a_rule(rule, _source_for(report, place))
    # Several values ticked are several pills, each with its own remove:
    # taking Annual out of "Major or Annual" should not mean deleting the
    # condition and making it again.
    values = list(rule.among) if rule.among and len(rule.among) > 1 else []
    value = '' if values else wording.value_of(rule)
    group = ui.element('div').classes(
        f'rp-cond{" bad" if problem else ""}{" locked" if locked else ""}') \
        .props('role=group')
    _attrs(group, aria_label=f'Condition: {clause}')
    with group:
        body = ui.element('button').classes('rp-cond-body') \
            .props('type=button')
        _attrs(body, aria_label=f'Change condition: {clause}')
        if not locked:
            body.on('click', lambda: _edit_condition(state, place, at))
        with body:
            ui.html(f'<span class="rp-cond-field">{escape(title)}</span> '
                    f'<span class="rp-cond-op">{escape(op)}</span> '
                    + (f'<span class="rp-cond-val">{escape(value)}</span>'
                       if value else ''), tag='span')
            if found is not None and found.about:
                ui.tooltip(found.about).props('max-width=320px')
        for one in values:
            with ui.element('span').classes('rp-cond-pill'):
                ui.html(escape(reporting.pretty(one)
                               if isinstance(one, str) else str(one)),
                        tag='span')
                if not locked:
                    rest = tuple(v for v in rule.among if v != one)
                    pill_x = ui.element('button').classes('rp-pill-x') \
                        .props('type=button')
                    _attrs(pill_x, aria_label=f'Remove {one} from this '
                                              f'condition')
                    pill_x.on('click', lambda rest=rest: _change(
                        state, with_rule(report, place, at,
                                         replace(rule, among=rest))))
                    with pill_x:
                        ui.icon('close')
        if not locked:
            x = ui.element('button').classes('rp-cond-x') \
                .props('type=button')
            _attrs(x, aria_label=f'Remove condition: {clause}')
            x.on('click', lambda: _change(state,
                                          without_rule(report, place, at)))
            with x:
                ui.icon('close')
            x.tooltip('Remove the whole condition')
        if problem:
            ui.tooltip(problem)
    if problem:
        _why(problem)


def _source_for(report: Report, place: str) -> str:
    if place == ON_ROWS:
        return report.spine
    if place == ON_PARTS:
        return wording.part_source(report)
    return rules.linked_source(place)


# ------------------------------------------------- shared bits of drawing

def _option_item(option: Option, on: bool, on_pick: Callable[[str], None],
                 show_why: bool = True, tip: str = ''):
    """A menu entry: what it is, what it gives, and why not if it cannot."""
    item = ui.menu_item(on_click=lambda: on_pick(option.value)) \
        .classes(f'rp-opt{" on" if on else ""}')
    if not option.enabled:
        item.props('disable')
    with item:
        with ui.element('div').classes('flex flex-col w-full'):
            with ui.element('div').classes('rp-opt-row'):
                ui.html(f'<span class="rp-opt-title">{escape(option.label)}'
                        f'</span>')
                if on:
                    ui.icon('check').classes('rp-tick')
            if option.hint:
                ui.html(f'<div class="rp-opt-means">{escape(option.hint)}'
                        f'</div>')
            if show_why and not option.enabled and option.why:
                ui.html(f'<div class="rp-opt-why">{escape(option.why)}'
                        f'</div>')
        if tip:
            ui.tooltip(tip).props('max-width=320px anchor="center right" '
                                  'self="center left" :offset="[8, 0]"')


def _token(label: str, options: Sequence[Option], current: str,
           on_pick: Callable[[str], None], what: str, locked: bool,
           bad: bool = False):
    """A highlighted word that opens the choices for that word."""
    button = ui.button(label).props(
        'flat no-caps dense icon-right=expand_more aria-haspopup=menu') \
        .classes(f'rp-token{" bad" if bad else ""}')
    _attrs(button, aria_label=f'{what}: {label}. Change')
    if locked:
        button.props(remove='icon-right')
        button.disable()
        return
    with button, ui.menu().classes('rp-menu'):
        for option in options:
            _option_item(option, option.value == current,
                         lambda v: None if v == current else on_pick(v))


def _add_menu(label: str, options: Sequence[Option], current,
              on_pick: Callable[[str], None], disabled: bool):
    button = ui.button(label, icon='add').props('flat no-caps dense') \
        .classes('rp-add')
    if disabled:
        button.disable()
        return
    with button, ui.menu().classes('rp-menu'):
        for option in options:
            _option_item(option, option.value == current, on_pick)


def _remove_button(label: str, on_click: Callable[[], None]):
    _attrs(ui.button(icon='close', on_click=on_click)
           .props('flat round dense size=sm').classes('rp-x').tooltip(label),
           aria_label=label)


def _why(text: str, quiet: bool = False):
    with ui.element('span').classes('rp-why-quiet' if quiet else 'rp-why'):
        ui.icon('info_outline' if quiet else 'error_outline')
        ui.html(escape(text), tag='span')


# ------------------------------------------------------ condition editor

def _edit_condition(state: Dict, place: str, at: Optional[int] = None,
                    starting_on: str = ''):
    """
    One condition, asked in the terms of the field it is on.

    A value from one of Merit's lists is ticked from that list; a date is
    this year, a span back from today, a year from a list, or a range; a
    number is a bound. Nothing enumerable is typed, so nothing can be
    misspelt into a condition that quietly matches no row.

    A condition on a line's field is just that. Whether it is about any of
    a joint's lines or each line's own is the link's to say -- "taking all
    lines from one assessment", or "each line from its own" -- once for
    all its conditions, not condition by condition.
    """
    report = state['chosen']
    fields = rules.condition_fields(report, place)
    if not fields:
        return
    items = conditions_in(report, place)
    rule = items[at] if at is not None and at < len(items) else None
    wanted = rule.field if rule else starting_on
    first = next((c for c in fields if wanted and c.path == wanted), None) \
        or next((c for c in fields if c.option.enabled), fields[0])

    held: Dict = {'field': first, 'op': '', 'values': set(), 'text': '',
                  'low': None, 'high': None, 'year': rules.years()[0],
                  'days': 365, 'start': '', 'end': '', 'find': ''}
    if rule is not None:
        held['op'] = rules.operator_of(rule, first.field)
        held['values'] = set(rule.among or (
            (rule.equals,) if isinstance(rule.equals, str) else ()))
        held['text'] = rule.contains or ''
        held['low'] = rule.at_least
        held['high'] = rule.at_most
        if rule.year and rule.year != reporting.THIS_YEAR:
            held['year'] = rule.year
        held['days'] = rule.within_days or 365
        held['start'] = f'{rule.after:%Y-%m-%d}' if rule.after else ''
        held['end'] = f'{rule.before:%Y-%m-%d}' if rule.before else ''
        if first.field.kind == reporting.TEXT and rule.among:
            held['text'] = str(rule.among[0])
    if not held['op']:
        held['op'] = rules.operator_options(first.field)[0].value

    source = rules.linked_source(place)
    where = {ON_ROWS: f'Only '
                      f'{wording.plural(wording.ONE_ROW.get(report.spine, "row"))}'
                      f' where',
             ON_PARTS: 'Only lines where' if _part_source(report) == 'lines'
             else 'Only parts where'}.get(
        place, f'Only '
               f'{wording.plural(wording.ATTACHED.get(source, "record"))} where')

    with state['dialogs'], ui.dialog() as dialog, \
            ui.card().classes('rp-dlg'):
        ui.html(f'<div class="rp-dlg-title">{escape(where)}</div>')
        # Gone once closed, so dialogs do not pile up in the page.
        dialog.on('hide', dialog.delete)
        body = ui.element('div').classes('rp-form')
        with ui.element('div').classes('rp-dlg-foot'):
            error = ui.html('', tag='span').classes('rp-dlg-err')
            ui.button('Cancel', on_click=dialog.close) \
                .props('flat no-caps dense').classes('rp-quiet-btn')
            ui.button('Apply', on_click=lambda: _apply_condition(
                state, place, at, held, dialog, error)) \
                .props('unelevated no-caps dense').classes('rp-small-btn')

    def draw():
        body.clear()
        error.set_content('')
        chosen = held['field']
        with body:
            ui.html('<label class="rp-form-label">Field</label>')
            with ui.button(_field_title(chosen, report)) \
                    .props('flat no-caps dense aria-haspopup=menu '
                           'icon-right=unfold_more') \
                    .classes('rp-select'):
                with ui.menu().props('max-height=360px').classes('rp-menu'):
                    _field_menu(fields, report, chosen.path, pick_field)
            if chosen.field.about:
                ui.html('<span></span>')
                ui.html(f'<div class="rp-quiet">{escape(chosen.field.about)}'
                        f'</div>')

            ui.html('<label class="rp-form-label">Condition</label>')
            operators = {o.value: o.label
                         for o in rules.operator_options(chosen.field)}
            if held['op'] not in operators:
                held['op'] = next(iter(operators))
            ui.select(operators, value=held['op'],
                      on_change=lambda e: pick_op(e.value)) \
                .props('outlined dense options-dense hide-bottom-space '
                       'aria-label=Condition').classes('rp-form-input')
            _condition_value(held, report)

    def pick_field(path: str):
        held['field'] = next(c for c in fields if c.path == path)
        held['values'] = set()
        held['find'] = ''
        held['op'] = rules.operator_options(held['field'].field)[0].value
        draw()

    def pick_op(value: str):
        if value != held['op']:
            held['op'] = value
            draw()

    draw()
    dialog.open()


def _field_title(one, report: Report) -> str:
    if one.path.startswith('riser.') and report.spine != 'risers':
        return f'Riser: {one.option.label}'
    return one.option.label


def _field_menu(fields, report: Report, current: str,
                on_pick: Callable[[str], None]):
    """
    The fields a condition can be on: the ones it can, then the ones it
    cannot under each reason, said once. Fifteen greyed fields each saying
    "only on the detail" is a wall; one heading saying it is not. Each says
    what it is on hover.
    """
    for one in fields:
        if one.option.enabled:
            _option_item(Option(one.path, _field_title(one, report)),
                         one.path == current, on_pick, tip=one.field.about)
    reasons: Dict[str, List] = {}
    for one in fields:
        if not one.option.enabled:
            reasons.setdefault(one.option.why, []).append(one)
    for why, theirs in reasons.items():
        ui.separator()
        ui.html(f'<div class="rp-menu-note">{escape(why)}</div>')
        for one in theirs:
            _option_item(Option(one.path, _field_title(one, report), False),
                         False, on_pick, tip=one.field.about)


def _condition_value(held: Dict, report: Report):
    field = held['field'].field
    op = held['op']
    if op in ('empty', 'present', 'yes', 'no'):
        return
    if op == 'this_year':
        ui.html('<span></span>')
        ui.html('<div class="rp-quiet">Moves on by itself each January.'
                '</div>')
        return
    label = {'is': 'Values', 'is_not': 'Values', 'last': 'Within',
             'year': 'Year', 'between': 'Between', 'after': 'Date',
             'before': 'Date', 'at_least': 'Value', 'at_most': 'Value',
             'contains': 'Text'}.get(op, 'Value')
    ui.html(f'<label class="rp-form-label top">{label}</label>')
    with ui.element('div').classes('rp-form-value'):
        if field.kind == CHOICE and op in ('is', 'is_not'):
            _checklist(held, field, report)
        elif op == 'last':
            ui.select({days: text.capitalize() for days, text
                       in rules.SPANS}, value=held['days'],
                      on_change=lambda e: held.update(days=e.value)) \
                .props('outlined dense options-dense hide-bottom-space') \
                .classes('rp-form-input')
        elif op == 'year':
            ui.select(rules.years(), value=held['year'],
                      on_change=lambda e: held.update(year=e.value)) \
                .props('outlined dense options-dense hide-bottom-space') \
                .classes('rp-form-input narrow')
        elif field.kind == DATE:
            with ui.element('div').classes('rp-pair'):
                if op in ('between', 'after'):
                    ui.input(value=held['start'],
                             on_change=lambda e: held.update(start=e.value)) \
                        .props('outlined dense type=date hide-bottom-space '
                               'aria-label=From').classes('rp-form-input')
                if op == 'between':
                    ui.html('<span class="rp-quiet">and</span>')
                if op in ('between', 'before'):
                    ui.input(value=held['end'],
                             on_change=lambda e: held.update(end=e.value)) \
                        .props('outlined dense type=date hide-bottom-space '
                               'aria-label=To').classes('rp-form-input')
        elif field.kind == NUMBER:
            with ui.element('div').classes('rp-pair'):
                if op in ('at_least', 'between'):
                    ui.number(value=held['low'],
                              on_change=lambda e: held.update(low=e.value)) \
                        .props('outlined dense hide-bottom-space '
                               'aria-label=From').classes('rp-form-input')
                if op == 'between':
                    ui.html('<span class="rp-quiet">and</span>')
                if op in ('at_most', 'between'):
                    ui.number(value=held['high'],
                              on_change=lambda e: held.update(high=e.value)) \
                        .props('outlined dense hide-bottom-space '
                               'aria-label=To').classes('rp-form-input')
        else:
            ui.input(value=held['text'],
                     on_change=lambda e: held.update(text=e.value or '')) \
                .props('outlined dense hide-bottom-space aria-label=Text') \
                .classes('rp-form-input')
            ui.html('<div class="rp-quiet">Matched whatever its capitals.'
                    '</div>')


def _checklist(held: Dict, field, report: Report):
    """
    Merit's own values for a field, ticked like a spreadsheet's filter.

    A box to find one in when the list is long -- a manufacturer's models
    run to dozens -- and the values Merit's search leaves out shown greyed,
    with why, rather than missing.
    """
    values = rules.values_for(field, report)
    find = None
    if len(values) > FIND_FROM:
        find = ui.input(placeholder='Find a value', value=held['find']) \
            .props('outlined dense clearable hide-bottom-space '
                   'aria-label="Find a value"').classes('rp-form-input') \
            .style('margin-bottom: 6px;')
    box = ui.element('div').classes('rp-checks')

    def draw():
        box.clear()
        wanted = (held['find'] or '').strip().casefold()
        with box:
            for option in values:
                if wanted and wanted not in option.label.casefold():
                    continue
                on = any(option.value.casefold() == str(v).casefold()
                         for v in held['values'])
                tick = ui.checkbox(option.label, value=on,
                                   on_change=lambda e, o=option: pick(
                                       o.value, e.value)) \
                    .props('dense size=xs').classes('rp-check')
                if not option.enabled:
                    tick.props('disable')
                    tick.tooltip(option.why)

    def pick(value: str, on: bool):
        same = {v for v in held['values']
                if str(v).casefold() == value.casefold()}
        held['values'] -= same
        if on:
            held['values'].add(value)

    if find is not None:
        find.on_value_change(lambda e: (held.update(find=e.value or ''),
                                        draw()))
    draw()
    off = [o for o in values if not o.enabled]
    if off:
        ui.html(f'<div class="rp-quiet">{escape(off[0].why)}</div>')
    ui.html('<div class="rp-quiet">From Merit\'s own list. Tick several '
            'for any of them.</div>')


def _apply_condition(state: Dict, place: str, at: Optional[int],
                     held: Dict, dialog, error):
    report = state['chosen']

    def when(text: str) -> Optional[datetime]:
        return datetime.fromisoformat(text) if text else None

    try:
        rule = rules.rule_for(
            held['field'].path, held['op'],
            values=sorted(held['values']), text=held['text'],
            low=held['low'], high=held['high'], year=held['year'],
            days=held['days'], start=when(held['start']),
            end=when(held['end']))
    except ValueError as exc:
        error.set_content(escape(str(exc)))
        return
    dialog.close()
    _change(state, with_rule(report, place, at, rule))


# --------------------------------------------------------------- status

def _draw_status(state: Dict):
    spot = state.get('status')
    if not _alive(spot):
        return
    spot.clear()
    report = state['chosen']
    if report is None or state['view'] != 'edit':
        return
    with spot:
        if state['job']:
            _status_running(state)
        elif _mine(state) and state['failed']:
            _status_card('fail', 'error_outline', "The report didn't finish",
                         f'{state["failed"]} Nothing was downloaded.',
                         [('Try again', 'refresh', True,
                           lambda: _run(state))])
        elif _mine(state) and state['cancelled']:
            _status_card('empty', 'block', 'Stopped',
                         'Nothing was downloaded. The definition is as you '
                         'left it.', [('Run again', 'play_arrow', True,
                                       lambda: _run(state))])
        elif _mine(state) and state['stale']:
            # Shown as this report's, the rows would be the answer to what
            # it asked before the edit, under what it asks now.
            _status_card('empty', 'update',
                         'The report changed while it ran',
                         'What it found answers the report as it was when '
                         'it started, so it is not shown. Run it again for '
                         'the report as it is now.',
                         [('Run again', 'play_arrow', True,
                           lambda: _run(state))])
        elif _result(state) is not None:
            made = _result(state)
            if _file_gone(made):
                _status_card('empty', 'history',
                             'The file from this run has been cleared away',
                             'Files are kept for a while and then removed '
                             'from the server. Run it again for a new one.',
                             [('Run again', 'play_arrow', True,
                               lambda: _run(state))])
            else:
                _status_done(state, made)


def _status_card(kind: str, icon: str, big: str, small: str, buttons,
                 extra: Optional[Callable] = None):
    with ui.element('section').classes(f'rp-card rp-status {kind}') \
            .props('aria-live=polite'):
        with ui.element('div').classes('rp-status-icon'):
            if kind == 'busy':
                ui.spinner(size='16px')
            else:
                ui.icon(icon)
        with ui.element('div').classes('rp-status-text'):
            ui.html(f'<div class="rp-status-big">{escape(big)}</div>'
                    f'<div class="rp-status-small">{escape(small)}</div>')
            if extra:
                extra()
        for label, icon_name, primary, on_click in buttons:
            ui.button(label, icon=icon_name, on_click=on_click) \
                .props('flat no-caps dense' if not primary
                       else 'unelevated no-caps dense') \
                .classes('rp-small-btn' if primary else 'rp-quiet-btn')


def _status_running(state: Dict):
    job = job_manager.get_job(state['job'])
    progress = job.progress if job else None
    what = (progress.message if progress and progress.message
            else 'Starting')
    count = (f'{progress.current} of {progress.total}'
             if progress and progress.total > 1 else '')
    rigs = ', then '.join(_rig_names(state)) or 'the chosen rigs'

    def bar():
        if progress and progress.total > 1:
            ui.linear_progress(value=progress.current / progress.total,
                               show_value=False, size='3px') \
                .classes('rp-progress')

    _status_card('busy', '', f'{what}{" · " + count if count else ""}',
                 f'{rigs}. You can leave this page; the file waits here.',
                 [('Cancel', 'close', False, lambda: _cancel(state))],
                 extra=bar)


def _status_done(state: Dict, made: Dict):
    rigs = made.get('rigs') or []
    on = rigs[0] if len(rigs) == 1 else f'{len(rigs)} rigs'
    at = made.get('at')
    when = f'Run today at {at:%H:%M}' if isinstance(at, datetime) \
        and at.date() == date.today() else \
        (f'Run {at:%d %b at %H:%M}' if isinstance(at, datetime) else 'Run')
    reads = made.get('reads', 0)
    bits = [when, f'{reads} read{"" if reads == 1 else "s"} from Merit']
    report = state['chosen']
    row = wording.ONE_ROW.get(report.spine, report.spine)
    for source, gaps in (made.get('gaps') or {}).items():
        link = report.link(source)
        if not gaps or link is None:
            continue
        thing = wording.ATTACHED.get(source, 'record')
        which = ' matching' if link.where else ''
        bits.append(f'{wording.counted(gaps, row)} with no'
                    f'{which} {thing}')
    if not made['rows']:
        conditions = [wording.rules(report.where, report.spine)] \
            if report.where else []
        conditions += [wording.rules(link.where, link.source)
                       for link in report.links
                       if link.where and link.required]
        why = (f'Nothing there matches: {"; ".join(conditions)}. Try '
               f'another rig, or loosen a condition.' if conditions else
               'Merit holds nothing of this kind on these rigs.')
        _status_card('empty', 'search_off', f'No rows on {on}', why,
                     [('Edit conditions', 'tune', False,
                       lambda: _edit_again(state))])
        return
    many = made['rows']
    _status_card('ok', 'check_circle',
                 f'{many:,} row{"" if many == 1 else "s"} from {on}',
                 ' · '.join(bits),
                 [('Run again', 'refresh', False, lambda: _run(state)),
                  ('Download .xlsx', 'download', True,
                   lambda: _download(state, made))])


def _file_gone(made: Dict) -> bool:
    """Whether the run's workbook is no longer on the server's disk."""
    return not made.get('path') or not Path(made['path']).is_file()


def _download(state: Dict, made: Dict):
    """
    The run's workbook, read from where the run wrote it. The sweep that
    keeps the server's disk from filling may have taken it since.
    """
    if _file_gone(made):
        ui.notify('The file from this run has been cleared away. Run the '
                  'report again for a new one.', type='warning')
        _draw_status(state)
        return
    ui.download(Path(made['path']), made['name'])


# ------------------------------------------------------------ spreadsheet

def _draw_sheet(state: Dict):
    spot = state.get('sheet')
    if not _alive(spot):
        return
    spot.clear()
    report = state['chosen']
    if report is None or state['view'] != 'edit':
        return
    made = _result(state)
    problems = rules.column_problems(report)
    with spot, ui.element('section').classes('rp-card') \
            .props('aria-labelledby="sheet-h"'):
        with ui.element('div').classes('rp-card-head'):
            many = len(report.columns)
            ui.html(f'<div class="flex items-baseline gap-2"><h2 id='
                    f'"sheet-h" class="rp-h">Spreadsheet</h2><span class='
                    f'"rp-note">{many} column{"" if many == 1 else "s"}'
                    + (f' · <span class="rp-bad-text">{len(problems)} '
                       f'cannot be filled</span>' if problems else '')
                    + ('' if _locked(state) else
                       ' · drag a header to move it')
                    + '</span></div>')
            sources = []
            for key in report.columns:
                found = FIELDS.get(key)
                if found and found.source not in sources:
                    sources.append(found.source)
            ui.html('<ul class="rp-legend" aria-label="Where each column '
                    'comes from">' + ''.join(
                        f'<li><span class="rp-dot" style="background:'
                        f'{look.SOURCE_COLOURS.get(s, "#5f6b7a")}"></span>'
                        f'{escape(SOURCE_TITLES.get(s, s))}</li>'
                        for s in sources) + '</ul>')

        if made is not None and made['rows']:
            _sheet_tabs(state, made)
        if made is not None and made['rows'] and state['tab'] == 'Summary':
            _summary(made)
        else:
            _table(state, report, made, problems)

        with ui.element('div').classes('rp-sheet-foot'):
            if made is None or not made['rows']:
                ui.html('<span>The shape of the file. Run it to see the real '
                        'rows.</span>')
            else:
                ui.html(f'<span>{escape(preview_said(state, made))}</span>')
            state['sheets_line'] = ui.html(_sheets_line(state))


def preview_said(state: Dict, made: Dict) -> str:
    """How much of the tab in hand the page shows, and that the file has all."""
    shown_now = len(_tab_rows(state, made))
    total = made['per_rig'].get(state['tab'], made['rows']) \
        if state['tab'] in made['per_rig'] else made['rows']
    if shown_now < total:
        return (f'Showing the first {shown_now:,} of {total:,} rows — the '
                f'download has them all.')
    return f'All {total:,} rows shown, as in the file.'


def _sheets_line(state: Dict) -> str:
    """The sheets the next run's file will have, which follow the rigs."""
    report = state['chosen']
    has_rig = any(FIELDS.get(k) is not None and FIELDS[k].title == 'Rig'
                  for k in report.columns)
    tabs = workbook_sheets(_rig_names(state), has_rig, report.name)
    return f'<span>Sheets: {escape(", ".join(tabs))}</span>'


def _sheet_tabs(state: Dict, made: Dict):
    tabs = ['Summary'] + list(made['per_rig'])
    if len(made['per_rig']) > 1:
        tabs.append('All Rigs')
    if state['tab'] not in tabs:
        state['tab'] = tabs[1] if len(tabs) > 1 else 'Summary'
    with ui.element('div').classes('rp-tabs').props('role=tablist'):
        for tab in tabs:
            on = tab == state['tab']
            button = ui.element('button').classes(f'rp-tab{" on" if on else ""}') \
                .props(f'type=button role=tab aria-selected={str(on).lower()}')
            button.on('click', lambda t=tab: _pick_tab(state, t))
            with button:
                ui.html(escape(tab or 'Report'), tag='span')


def _pick_tab(state: Dict, tab: str):
    state['tab'] = tab
    _draw_sheet(state)


def _tab_rows(state: Dict, made: Dict) -> List[Dict]:
    """
    The rows kept to show for the tab in hand: of them all, or of one rig.

    Rows with no rig are a tab of their own, "Unknown rig" as in the
    workbook. Their tab was '' -- which is also what "every row" is -- and
    showed every row of the report under it.
    """
    tab = state['tab']
    if tab in ('', 'All Rigs', 'Summary') or not made.get('rig_title') \
            or len(made['per_rig']) < 2:
        return made['first']
    return made.get('by_rig', {}).get(tab, [])


def rig_of(cells: Dict, rig_title: str) -> str:
    """The rig a row is on, as its tab is named: a blank one is NO_RIG."""
    return str(cells.get(rig_title) or '') or sheet.NO_RIG


def _summary(made: Dict):
    with ui.element('div').classes('rp-summary'):
        body = ''.join(f'<tr><td>{escape(rig or "No rig")}</td>'
                       f'<td>{n:,}</td></tr>'
                       for rig, n in made['per_rig'].items())
        ui.html(f'<table><thead><tr><th>Rig</th><th>Rows</th></tr></thead>'
                f'<tbody>{body}</tbody></table>')


def _table(state: Dict, report: Report, made: Optional[Dict],
           problems: Dict[str, str]):
    locked = _locked(state)
    with ui.element('div').classes('rp-sheet-wrap'):
        with ui.element('table').classes('rp-sheet'):
            # After a run, a column that spreads is a heading over the
            # columns it became, with theirs in a second row beneath.
            spread = {key: labels for key, labels in
                      ((made or {}).get('spread') or {}).items()
                      if key in report.columns and labels
                      and labels != [FIELDS[key].title]}
            tall = 'rowspan=2' if spread else ''
            with ui.element('thead'):
                with ui.element('tr'):
                    for key in report.columns:
                        _header(state, report, key, problems.get(key, ''),
                                locked, wide=len(spread.get(key, ())),
                                tall=tall if key not in spread else '')
                    with ui.element('th').classes('rp-th-add') \
                            .props(f'scope=col {tall}'):
                        _column_chooser(state, report, locked)
                if spread:
                    ui.html(''.join(
                        f'<th scope="col" class="rp-th-spread">'
                        f'{escape(label)}</th>'
                        for key in report.columns
                        for label in spread.get(key, ())), tag='tr')
            if made is not None and made['rows'] and report.columns:
                # The rows kept to show, as one piece of HTML: a cell
                # element each would be thousands of them.
                ui.html(rows_html(made, _tab_rows(state, made)),
                        tag='tbody')
                return
            with ui.element('tbody'):
                if not report.columns:
                    with ui.element('tr'):
                        with ui.element('td').classes('gap'):
                            ui.html('No columns yet. Add one to start.',
                                    tag='span')
                        ui.element('td').classes('end')
                else:
                    _ghost_rows(report)


def _header(state: Dict, report: Report, key: str, problem: str,
            locked: bool, wide: int = 0, tall: str = ''):
    found = FIELDS.get(key)
    title = found.title if found else key
    source = found.source if found else ''
    colour = look.SOURCE_COLOURS.get(source, '#5f6b7a')
    th = ui.element('th').classes(f'rp-col{" bad" if problem else ""}') \
        .props('scope=col'
               + ('' if locked else ' draggable=true')
               + (f' colspan={wide}' if wide > 1 else '')
               + (f' {tall}' if tall else ''))
    _attrs(th, data_rp_col=key)
    if found is not None and found.about:
        # The browser's own hover text: nothing in the way of dragging.
        _attrs(th, title=found.about)
    with th, ui.element('div').classes('rp-th'):
        if not locked:
            ui.html(f'<span class="rp-grip" tabindex="0" role="button" '
                    f'data-rp-grip="{escape(key)}" aria-label="Move '
                    f'{escape(title)}: drag, or use the left and right arrow '
                    f'keys" title="Drag to move">'
                    f'<span class="material-icons">drag_indicator</span>'
                    f'</span>', tag='span')
        ui.html(f'<span class="rp-th-title">{escape(title)}</span>'
                f'<span class="rp-th-from"><span class="rp-dot" '
                f'style="background:{colour}"></span>'
                f'{escape(SOURCE_TITLES.get(source, "Unknown"))}'
                + (' · <span class="rp-th-slow">slower</span>'
                   if found and found.costly else '')
                + '</span>'
                + (f'<span class="rp-th-bad">{escape(problem)}</span>'
                   if problem else ''), tag='span').classes('rp-th-text')
        if locked:
            return
        options = ui.button(icon='more_vert') \
            .props('flat round dense size=xs').classes('rp-th-menu')
        _attrs(options, aria_label=f'Column options: {title}')
        with options:
            with ui.menu().classes('rp-menu'):
                place = place_of_column(report, key)
                filterable = place is not None and any(
                    c.field.key == key and c.option.enabled
                    for c in rules.condition_fields(report, place))
                _option_item(
                    Option('filter', 'Filter on this column',
                           enabled=filterable,
                           why=('Read from the detail, after the rows are '
                                'chosen, so it cannot choose them.'
                                if found and found.costly
                                else 'Not something a condition can be on.')),
                    False, lambda _: _condition_on(state, key))
                _option_item(Option('remove', 'Remove column'), False,
                             lambda _: _change(state, replace(
                                 report, columns=tuple(
                                     k for k in report.columns
                                     if k != key))))


def _dropped(state: Dict, args):
    """A header dragged onto another: put it before or after that one."""
    report = state['chosen']
    if report is None or _locked(state) or not isinstance(args, dict):
        return
    _change(state, replace(report, columns=placed(
        report.columns, str(args.get('key')), str(args.get('to')),
        bool(args.get('after')))))


def _stepped(state: Dict, args):
    """A header's grip moved with an arrow key."""
    report = state['chosen']
    if report is None or _locked(state) or not isinstance(args, dict):
        return
    key = str(args.get('key'))
    if key not in report.columns:
        return
    _change(state, replace(report, columns=moved(
        report.columns, key, -1 if args.get('step') == -1 else 1)))
    # The header row is redrawn by the move, so the grip is a new element
    # and keyboard focus has to be handed to it again. The key goes in as a
    # JSON string: it came from the browser.
    ui.run_javascript(
        'setTimeout(function () { var k = ' + json.dumps(key) + '; '
        'document.querySelectorAll("[data-rp-grip]").forEach(function (g) '
        '{ if (g.getAttribute("data-rp-grip") === k) g.focus(); }); }, 80)')


def _condition_on(state: Dict, key: str):
    """The condition editor, opened on a new condition on this column."""
    report = state['chosen']
    place = place_of_column(report, key)
    if place is None:
        return
    path = next((c.path for c in rules.condition_fields(report, place)
                 if c.field.key == key), None)
    if path:
        _edit_condition(state, place, starting_on=path)


def _column_chooser(state: Dict, report: Report, locked: bool):
    button = ui.button('Add column', icon='add') \
        .props('flat no-caps dense aria-haspopup=menu').classes('rp-add')
    if locked:
        button.disable()
        return
    with button, ui.menu().classes('rp-menu rp-pick') \
            .props('max-height=480px'):
        with ui.element('div').classes('rp-pick-find'):
            find = ui.input(placeholder='Find a column') \
                .props('outlined dense clearable autofocus hide-bottom-space '
                       'aria-label="Find a column"').classes('w-full')
        listing = ui.element('div')

    def add_all(options):
        _change(state, replace(report, columns=_add_columns(
            report.columns, [o.value for o in options])))

    def heading(classes: str, text: str, colour: str, options):
        # "Add all" takes every field under the heading that can be filled
        # now, a block of readings with them. Counts and "everything
        # recorded" stay single picks: a count beside the fields it counts,
        # or every part's every reading beside them, is not what "all"
        # means.
        wanted_all = [o for o in options if o.enabled
                      and o.value not in report.columns
                      and not FIELDS[o.value].counts
                      and FIELDS[o.value].group != 'Everything recorded']
        with ui.element('div').classes(classes):
            if colour:
                ui.html(f'<span class="rp-dot" style="background:{colour}">'
                        f'</span>', tag='span')
            ui.html(escape(text), tag='span')
            if len(wanted_all) > 1:
                ui.button(f'Add all {len(wanted_all)}',
                          on_click=lambda w=wanted_all: add_all(w)) \
                    .props('flat dense no-caps size=sm') \
                    .classes('rp-pick-all')

    def draw(wanted: str = ''):
        listing.clear()
        wanted = (wanted or '').strip().casefold()
        with listing:
            for group in rules.column_groups(report):
                colour = look.SOURCE_COLOURS.get(group.source, '#5f6b7a')
                fields = [o for o in group.fields
                          if not wanted or wanted in o.label.casefold()
                          or wanted in FIELDS[o.value].group.casefold()]
                if not fields:
                    continue
                if not group.enabled:
                    heading('rp-pick-group', group.title, colour, ())
                    ui.html(f'<div class="rp-menu-note">{escape(group.why)}'
                            f'</div>')
                    continue
                heading('rp-pick-group', group.title, colour, fields)
                # Within a source, the fields fall under the headings the
                # record itself has -- an inspection part's thread, seal and
                # wall readings, a day's sea and rig -- in the order they
                # first come.
                under: Dict[str, list] = {}
                for option in fields:
                    under.setdefault(FIELDS[option.value].group, []) \
                        .append(option)
                for sub, options in under.items():
                    if sub and len(under) > 1:
                        heading('rp-pick-sub', sub, '', options)
                    for option in options:
                        draw_item(option)

    def draw_item(option):
        taken = option.value in report.columns
        item = ui.menu_item(
            on_click=lambda o=option: _change(state, replace(
                report, columns=report.columns + (o.value,)))) \
            .classes('rp-pick-item')
        if taken or not option.enabled:
            item.props('disable')
        with item, ui.element('div').classes('rp-opt-row'):
            ui.html(escape(option.label), tag='span')
            if taken:
                ui.icon('check').classes('rp-tick')
            elif FIELDS[option.value].costly:
                ui.html('<span class="rp-slow">slower</span>',
                        tag='span')
            elif not option.enabled:
                ui.icon('block').classes('rp-tick') \
                    .tooltip(option.why)
        about = FIELDS[option.value].about
        if about:
            with item:
                ui.tooltip(about).props(
                    'max-width=320px anchor="center left" '
                    'self="center right" :offset="[8, 0]"')

    find.on_value_change(lambda e: draw(e.value))
    draw()


def _ghost_rows(report: Report):
    """Before a run: the shape of the file, with nothing read yet."""
    rows = ghost(report)
    merge = set(merged_keys(report))
    span = spans(rows)
    for at, row in enumerate(rows):
        with ui.element('tr'):
            gap_said = False
            for key in report.columns:
                found = FIELDS.get(key)
                title = found.title if found else key
                if key in merge and span[at] == 0:
                    continue
                value = row['cells'].get(key)
                props = f'rowspan={span[at]}' \
                    if key in merge and span[at] > 1 else ''
                if row['gap'] and value is None and not gap_said:
                    with ui.element('td').classes('gap').props(props):
                        ui.html(escape(row['gap']), tag='span')
                    gap_said = True
                    continue
                number = found is not None and found.kind == NUMBER
                with ui.element('td').classes('ghost').props(props):
                    if value == '':
                        ui.html(f'<span class="rp-bar'
                                f'{" short" if number else ""}" style="width:'
                                f'{_bar_width(title)}px"></span>', tag='span')
                    elif value:
                        ui.html(escape(value), tag='span')
            ui.element('td').classes('end')


def _bar_width(title: str) -> int:
    return max(24, min(90, len(title) * 5))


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


# -------------------------------------------------------------------- run

def _draw_run(state: Dict):
    spot = state.get('run')
    stop = state.get('blockers')
    if not _alive(spot) or not _alive(stop):
        return
    spot.clear()
    stop.clear()
    report = state['chosen']
    if report is None or state['view'] != 'edit':
        return
    blockers = rules.run_blockers(report, len(state['sites']))
    busy = bool(state['job'])
    with spot:
        slow = reporting.needs_detail(report, FIELDS)
        with ui.element('span').classes(
                f'rp-cost{" slow" if slow and state["sites"] else ""}'):
            if state['sites']:
                ui.icon('bolt' if slow else 'sync_alt')
                said = gather.estimate(report, FIELDS,
                                       rigs=len(state['sites']))
                # One line in the bar; the whole of it on hover.
                _attrs(ui.html(escape(said), tag='span'), title=said)
            else:
                ui.html('Add a rig to run this', tag='span')
        run = ui.button('Run report', icon='play_arrow',
                        on_click=lambda: _run(state)) \
            .props('unelevated no-caps dense').classes('rp-small-btn rp-run')
        if blockers or busy:
            run.disable()
    blockers = [words for words in blockers
                if not words.startswith('Choose at least one rig')]
    if not blockers:
        return
    fixable = bool(rules.column_problems(report)
                   or rules.condition_problems(report)
                   or any(rules.link_problem(report, link)
                          for link in report.links)
                   or rules.split_problem(report))
    with stop, ui.element('div').classes('rp-block') \
            .props('role=status aria-label="What stops this running"'):
        for words in blockers:
            quiet = words.startswith(('Choose at least', 'Add at least'))
            with ui.element('span').classes(
                    f'rp-block-item{" quiet" if quiet else ""}'):
                ui.icon('info_outline' if quiet else 'error_outline')
                ui.html(escape(words), tag='span')
        if fixable and not _locked(state):
            ui.button('Remove what cannot be filled',
                      on_click=lambda: _change(state,
                                               rules.tidied(report))) \
                .props('flat no-caps dense').classes('rp-tidy')


def _resite(state: Dict, chosen: List[str]):
    """
    A rig added or taken away. The run bar follows, and the one line under
    the spreadsheet that names the sheets the file will have; the rest of
    the spreadsheet does not depend on the rigs, and redrawing it -- every
    row of a run's preview -- for each chip was the slow part of the page.
    """
    state['sites'] = list(chosen)
    _redraw(state, 'run')
    line = state.get('sheets_line')
    if _alive(line) and state['chosen'] is not None:
        line.set_content(_sheets_line(state))


def _rig_names(state: Dict) -> List[str]:
    roster = sites.options()
    return [roster.get(site, site) for site in state['sites']]


# ---------------------------------------------------------------- changes

def _change(state: Dict, made: Report):
    """Swap the report for a changed one, keep it, and redraw."""
    old = state['chosen']
    if old is None or made == old:
        return
    if saved.is_built_in(old.name):
        ui.notify('Built-in reports stay as they ship. Make a copy to '
                  'change it.', type='warning')
        return
    try:
        kept = saved.keep(made, replacing=old.name)
    except saved.NameTaken as exc:
        # Taken in the file since this page read the list: nothing changes.
        ui.notify(str(exc), type='warning')
        state['reports'] = saved.mine()
        _redraw(state, 'library', 'head')
        return
    except Exception as exc:
        logger.error(f'could not save report {made.name!r}: {exc}')
        state['note'] = ('bad', 'Not saved')
        ui.notify(_not_saved(exc, 'That change could not be saved'),
                  type='negative', multi_line=True)
        state['reports'] = [made if r is old else r
                            for r in state['reports']]
        state['chosen'] = made
    else:
        state['note'] = ('saved', 'Saved')
        # The list as the file has it now, with whatever anybody else has
        # saved since this page opened.
        state['reports'] = saved.mine()
        state['chosen'] = _same_report(state['reports'], kept) or kept
    # A rename asks the same thing, and keeps the run it had; any other
    # change and what the last run found is about something else.
    if _mine(state) and saved.definition(old) != \
            saved.definition(state['chosen']):
        state['made'] = None
        state['made_for'] = ''
        state['made_as'] = ''
        state['failed'] = ''
        state['cancelled'] = False
        state['stale'] = False
    state['editing'] = True
    _redraw(state)


# ---------------------------------------------------------------- running

class _Counted:
    """The client, counting the calls made through it, for the result."""

    def __init__(self, api):
        self._api = api
        self.calls = 0

    def __getattr__(self, name):
        found = getattr(self._api, name)
        if not callable(found):
            return found

        def counted(*args, **kwargs):
            self.calls += 1
            return found(*args, **kwargs)
        return counted


def _run(state: Dict):
    report = state['chosen']
    if report is None or state['job']:
        return
    blockers = rules.run_blockers(report, len(state['sites']))
    if blockers:
        ui.notify(blockers[0], type='warning')
        return
    site_ids = list(state['sites'])
    rig_names = _rig_names(state)
    running = saved.for_running(report, datetime.now().year)
    auth = session.get_auth()

    job = job_manager.create_job(report.name, owner=state['owner'], kind=KIND)
    # Which report, and what it asked, as well as its name: the builder
    # stays open while it runs, and the report may be renamed or changed
    # before it ends.
    job.payload.update({'report': report.name, 'sites': site_ids,
                        'id': saved.identity(report),
                        'definition': saved.definition(report)})

    def work(current, *_):
        api = _Counted(MeritAPIClient(auth))

        def told(what, at, total):
            current.progress.update(at, max(total, 1), what)

        def stop():
            return current.status == JobStatus.CANCELLED

        rows = gather.run(api, running, site_ids, FIELDS, told=told,
                          stop=stop)
        told('Writing the spreadsheet', 1, 1)
        return answered(running, rows, rig_names, current.id,
                        reads=lambda: api.calls)

    state['job'] = job.id
    state['made'] = None
    state['made_for'] = saved.identity(report)
    state['made_as'] = ''
    state['failed'] = ''
    state['cancelled'] = False
    state['stale'] = False
    state['seen'] = None
    _redraw(state, 'status', 'run', 'builder', 'sheet')
    asyncio.create_task(_submit(job, work))


async def _submit(job, work):
    try:
        await job_manager.submit_job(job, work)
    except Exception as exc:
        logger.error(f'report {job.name!r} could not start: {exc}')
        job.status = JobStatus.FAILED
        job.error = str(exc)


def _cancel(state: Dict):
    if state['job']:
        job_manager.cancel_job(state['job'])
    _tick(state)


def answered(report: Report, rows: Sequence[reporting.Row],
             rig_names: Sequence[str], job_id: str,
             reads: Callable[[], int] = lambda: 0) -> Dict:
    """
    What a finished run keeps: the workbook, written to the server's
    outputs, and of the rows only what the page shows.

    The workbook goes to the root of outputs/, which the housekeeping sweep
    clears past its retention -- set to outlive the job that points at it.
    Kept in the job instead, with every row beside it, a twenty thousand
    row run held tens of megabytes for a day, and each run again another.
    """
    made = reporting.cells(report, rows, FIELDS)
    heads = reporting.titles(report, FIELDS, rows)
    merge = merged_titles(report, rows)
    rig_title = head_of(report, rows, 'Rig')
    numbers = blocks_of(rows, [link.source for link in report.links
                               if link.per_part])
    per_rig: Dict[str, int] = {}
    first: List[Dict] = []
    by_rig: Dict[str, List[Dict]] = {}
    for at, cells in enumerate(made):
        rig = rig_of(cells, rig_title) if rig_title else ''
        per_rig[rig] = per_rig.get(rig, 0) + 1
        shown = {'block': numbers[at], 'cells': cells}
        if len(first) < PREVIEW:
            first.append(shown)
        theirs = by_rig.setdefault(rig, [])
        if len(theirs) < PREVIEW_PER_RIG:
            theirs.append(shown)
    blob = sheet.write(report.name, heads,
                       [{**cells, sheet.BLOCK: numbers[at]}
                        for at, cells in enumerate(made)],
                       rig_column=rig_title, repeated=merge,
                       flag_on=head_of(report, rows, 'Joint Number'))
    path = Path(settings.OUTPUTS_DIR) / f'report-{job_id}.xlsx'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(blob)
    return {
        'name': sheet.filename(report.name), 'path': str(path),
        'rows': len(made), 'heads': heads, 'merge': merge,
        'spread': reporting.spread_labels(report, rows, FIELDS),
        'first': first, 'by_rig': by_rig if len(per_rig) > 1 else {},
        'per_rig': per_rig, 'rig_title': rig_title,
        'rigs': [r for r in per_rig if r and r != sheet.NO_RIG]
        or list(rig_names),
        'reads': reads(), 'gaps': gaps_in(report, rows),
        'at': datetime.now(),
    }


def _finished(state: Dict, job):
    """
    What a run that has ended leaves on the page -- its rows, or why there
    are none -- for the report it was of, found by which report that is,
    so a rename while it ran is followed.

    Its rows are shown only if they answer that report as it stands. The
    builder stays open while a run goes, and an edit made then had the
    answer to the report as it was shown as the answer to it as it is.
    """
    payload = job.payload
    report = _report_of(state, payload)
    state['made_for'] = payload.get('id') or \
        (saved.identity(report) if report is not None else '')
    state['made'] = None
    state['made_as'] = ''
    state['failed'] = ''
    state['cancelled'] = False
    state['stale'] = False
    if job.status == JobStatus.COMPLETED and isinstance(job.result, dict):
        asked = payload.get('definition', '')
        now = saved.definition(report) if report is not None else asked
        if asked and asked != now:
            state['stale'] = True
            return
        state['made'] = job.result
        state['made_as'] = now
        state['editing'] = False
        state['tab'] = ''
    elif job.status == JobStatus.CANCELLED:
        state['cancelled'] = True
    else:
        state['failed'] = _plainly(job.error)


def _tick(state: Dict):
    """Follow the run in hand, and redraw only what it changed."""
    if not state['job']:
        return
    job = job_manager.get_job(state['job'])
    if job is None:
        state['job'] = None
        _redraw(state, 'status', 'run')
        return
    mark = (job.status, job.progress.current, job.progress.total,
            job.progress.message)
    if mark == state['seen']:
        return
    state['seen'] = mark
    if job.status in (JobStatus.QUEUED, JobStatus.RUNNING):
        _draw_status(state)
        return

    state['job'] = None
    _finished(state, job)
    _redraw(state, 'status', 'builder', 'sheet', 'run')


def _plainly(error: Optional[str]) -> str:
    """A failure as something to tell a person, not a traceback."""
    text = (error or '').strip()
    if not text:
        return 'Merit stopped answering part way through.'
    if len(text) > 240:
        text = text[:240] + '…'
    return text if text.endswith('.') else text + '.'


# ------------------------------------------------------------------- bits

def _attrs(element, **said: str):
    """
    Attributes that carry words -- a report's name, a condition's values,
    a field's description -- set as values on the element, never written
    into a props string. `aria_label` is the attribute aria-label.

    NiceGUI parses a props string, backslashes and quotes included: a
    report whose name held a backslash and an N made the parse raise, and
    the list of reports could not be drawn for anybody on the deployment;
    a name ending in a backslash came apart into attributes of its own. A
    value set here is never parsed, and the browser escapes it itself.
    """
    for name, value in said.items():
        element.props[name.replace('_', '-')] = str(value)
    element.update()
    return element


def _alive(element) -> bool:
    if element is None:
        return False
    try:
        return element.client is not None
    except RuntimeError:
        return False
