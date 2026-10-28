"""
Report Builder: pick a report, pick the rigs, get a spreadsheet.

A library and a workbench. The reports somebody keeps on the left, the one
in hand on the right -- most visits are "run the monthly list" rather than
"design something", and a page opening on a blank builder makes the common
case do the rare case's work.

The workbench, top to bottom:

  What the report is   a line per choice, each joined to the one above:
                       One row per [riser] / with [the latest] [assessment]
                       / where [Status is Confirmed] / split into [each
                       line]. The highlighted words are the controls.
  The spreadsheet      the columns as the header row of the file, each
                       tagged with the record it comes from. Before a run a
                       ghost of the file's shape; after one, the real rows,
                       a tab per sheet.
  Run on               the rigs, what it will ask Merit for, and the run,
                       with anything stopping it listed underneath.

Every choice depends on the ones above it, and the page never decides that
itself: features/reports/rules.py says what each step allows and why not,
and this draws an option that does not fit greyed with that reason beside
it. Nothing is hidden for not fitting -- somebody looking for "split into
each line" should find it, and be told it needs an assessment attached.
A change that strands something already chosen marks it in red and lists
it under Run, rather than deleting what somebody built.

What this page does not do is decide anything about reports. The shape of
one is domain/reporting.py, the fields domain/report_fields.py, what is
allowed rules.py, the reading gather.py and the workbook sheet.py.
"""

import asyncio
from dataclasses import replace
from datetime import date, datetime
from html import escape
from typing import Callable, Dict, List, Optional, Sequence

from nicegui import ui

from core import session, sites
from core.api_client import MeritAPIClient
from core.job_manager import JobStatus, job_manager
from core.logger import logger
from domain import reporting
from domain.report_fields import FIELDS, LINE_ORDER, SOURCE_TITLES
from domain.reporting import (CHOICE, DATE, FLAG, NUMBER, Attach, Expand,
                              Narrow, Report)
from features.reports import gather, look, rules, saved, sheet, wording
from features.reports.rules import ON_ATTACHED, ON_PARTS, ON_ROWS, Option
from ui import blocks, sitepicker
from ui.layout import app_shell, require_sign_in

KIND = 'report'

#: Rows of a finished run kept for the page. The file has them all; the
#: page shows enough to check the shape -- a joint's block of four lines,
#: a joint with nothing -- without becoming the spreadsheet.
PREVIEW_ROWS = 200
SHOWN_ROWS = 60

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
}

#: The columns that come with attaching something, so a link shows up in
#: the spreadsheet the moment it is made.
LINKED_COLUMNS = {
    'assessments': ('assessments.assessed_date', 'assessments.status_name'),
    'inspections': ('inspections.date', 'inspections.type'),
}

SPLIT_COLUMNS = {
    'anomalies': ('lines.part', 'lines.remaining_life'),
    'recorded_anomalies': ('lines.part', 'lines.severity'),
    'welds': ('welds.name', 'welds.life'),
}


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


def where_from(report: Report, key: str) -> str:
    """What a column will hold, said before there is anything in it."""
    found = FIELDS.get(key)
    if found is None:
        return ''
    if key == 'match.exists':
        return 'yes or no'
    if key == 'match.count':
        return 'a count'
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


def linked(report: Report, source: str) -> Report:
    """
    The report with `source` hung off its rows, or with nothing ('').

    Columns and conditions belonging to what was there before stay, and
    are flagged by rules if they no longer fit. Removing them unasked is
    how a careful set of twelve columns becomes four without anybody
    noticing which went.
    """
    if not source:
        return replace(report, attach=None)
    now = report.attach
    if now and now.source == source:
        return report
    made = Attach(source, on=gather.JOINS.get(source, 'riser_id'),
                  by=gather.NEWEST_BY.get(source, ''),
                  reduce=now.reduce if now else 'latest')
    return replace(report, attach=made,
                   columns=_add_columns(report.columns,
                                        LINKED_COLUMNS.get(source, ())))


def reduced(report: Report, how: str) -> Report:
    """The attached records reduced another way."""
    if not report.attach or report.attach.reduce == how:
        return report
    extra = {'exists': ('match.exists',), 'count': ('match.count',)}
    return replace(report, attach=replace(report.attach, reduce=how),
                   columns=_add_columns(report.columns, extra.get(how, ())))


def split(report: Report, over: str) -> Report:
    """The report with its rows split over `over`, or not split ('')."""
    if not over:
        return replace(report, expand=None)
    if report.expand and report.expand.over == over:
        return report
    if over == 'anomalies':
        made = Expand(over=over,
                      where=(Narrow('remaining_life', present=True),),
                      order=LINE_ORDER, order_on='part')
    elif over == 'recorded_anomalies':
        made = Expand(over=over, order=LINE_ORDER, order_on='part')
    else:
        made = Expand(over=over)
    return replace(report, expand=made,
                   columns=_add_columns(report.columns,
                                        SPLIT_COLUMNS.get(over, ())))


def conditions_in(report: Report, place: str) -> tuple:
    if place == ON_ROWS:
        return report.where
    if place == ON_ATTACHED:
        return report.attach.where if report.attach else ()
    return report.expand.where if report.expand else ()


def _with_conditions(report: Report, place: str, items: tuple) -> Report:
    if place == ON_ROWS:
        return replace(report, where=items)
    if place == ON_ATTACHED and report.attach:
        return replace(report, attach=replace(report.attach, where=items))
    if place == ON_PARTS and report.expand:
        return replace(report, expand=replace(report.expand, where=items))
    return report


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
    if reach == 'attached':
        return ON_ATTACHED
    if reach == 'part':
        return ON_PARTS
    return None


def _part_source(report: Report) -> str:
    if not report.expand or rules.split_problem(report):
        return ''
    return reporting.PART_SOURCE.get(report.expand.over, '')


def merged_titles(report: Report) -> List[str]:
    """
    The column titles that do not change down a split row's block, and are
    merged in the file and in the preview: everything not off the part.
    """
    part = _part_source(report)
    if not part:
        return []
    return [FIELDS[k].title for k in report.columns
            if k in FIELDS and FIELDS[k].source != part]


def ghost(report: Report) -> List[Dict]:
    """
    The shape of the file before there is anything in it.

    A block of rows for one record -- four for a joint split by line, two
    for "every" inspection -- then the row for a record with nothing
    attached, which is the one a report like this is usually for. Each
    cell is '' for a placeholder bar, text where the shape alone says what
    goes there (the line names, Yes and No), or None for a blank.
    """
    part = _part_source(report)
    attach = report.attach
    bad = rules.column_problems(report)

    if part == 'lines':
        parts = LINE_ORDER[:4] if report.expand.over == 'anomalies' \
            else ('Main Tube', 'Kill Line')
    elif part == 'welds':
        parts = ('A', 'B', 'C')
    elif attach and attach.reduce == 'all' and not rules.link_problem(report):
        parts = (None, None)
    else:
        parts = (None,)

    def cell(key: str, part_name, matched: bool):
        found = FIELDS.get(key)
        if found is None or key in bad:
            return None
        if key == 'match.exists':
            return 'Yes' if matched else 'No'
        if key == 'match.count':
            return '2' if matched else '0'
        if not matched and found.source in (
                attach.source if attach else '', part):
            return None
        if part and found.source == part and found.path in ('part', 'name'):
            return part_name
        return ''

    out = []
    for name in parts:
        out.append({'block': 0, 'gap': '',
                    'cells': {k: cell(k, name, True) for k in report.columns}})
    if attach and not rules.link_problem(report) and report.keep_all:
        thing = wording.ATTACHED.get(attach.source, attach.source)
        row = wording.ONE_ROW.get(report.spine, report.spine)
        if attach.keeps_record:
            which = ' that matches' if attach.where else ''
            gap = (f'No {thing}{which}. The {row} stays, so the gap '
                   f'shows.')
        else:
            gap = ''
        out.append({'block': 1, 'gap': gap,
                    'cells': {k: cell(k, None, False)
                              for k in report.columns}})
    out.append({'block': 2, 'gap': '',
                'cells': {k: cell(k, parts[0], True)
                          for k in report.columns}})
    return out


def blocks_of(rows: Sequence[reporting.Row]) -> List[int]:
    """A block number per row: rows split from one record share one."""
    out = []
    seen = None
    block = -1
    for row in rows:
        mark = (id(row.spine), id(row.attached))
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


def gaps_in(report: Report, rows: Sequence[reporting.Row]) -> int:
    """How many rows' records had nothing attached."""
    if not report.attach:
        return 0
    return len({id(r.spine) for r in rows if not r.matched})


# -------------------------------------------------------------------- page

def create_reports_page():
    """Compose the page."""
    if not require_sign_in():
        return

    app_shell()
    ui.add_head_html('<style>' + blocks.CSS + sitepicker.CSS + look.CSS
                     + '</style>')
    ui.add_body_html(sitepicker.JS)

    state: Dict = {
        'reports': saved.mine(),
        'chosen': None,
        'view': 'edit',
        'find': '',
        'sites': [],
        'owner': session.current().id,
        'job': None,
        'made': None,         # what the last run produced, for `made_for`
        'made_for': '',
        'failed': '',
        'cancelled': False,
        'editing': False,
        'tab': '',
        'note': ('saved', 'Saved'),
        'seen': None,
    }
    state['chosen'] = state['reports'][0] if state['reports'] else None
    _restore(state)

    with ui.element('div').classes('rp-shell page-width'):
        state['library'] = ui.element('section').classes('rp-card') \
            .props('aria-label="Reports"')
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
                        empty_words='No rig chosen yet.')
                    state['picker'].draw()
                    state['run'] = ui.element('div') \
                        .classes('rp-runbar-row')
                state['blockers'] = ui.element('div')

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
    name = latest.payload.get('report', '')
    found = next((r for r in state['reports'] if r.name == name), None)
    if found is None:
        return
    state['chosen'] = found
    state['sites'] = list(latest.payload.get('sites', []))
    if latest.status in (JobStatus.QUEUED, JobStatus.RUNNING):
        state['job'] = latest.id
    elif latest.status == JobStatus.COMPLETED \
            and isinstance(latest.result, dict):
        _took(state, latest.result, name)
    elif latest.status == JobStatus.FAILED:
        state['failed'] = latest.error or 'The report failed.'
        state['made_for'] = name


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


def _result(state: Dict) -> Optional[Dict]:
    report = state['chosen']
    if report is None or state['made_for'] != report.name:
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
            .props('unelevated no-caps').classes('rp-new w-full')
        box = ui.input(placeholder='Find a report', value=state['find']) \
            .props('outlined dense clearable hide-bottom-space '
                   'aria-label="Find a report"').classes('w-full')
        with box.add_slot('prepend'):
            ui.icon('search').classes('text-base')
        box.on_value_change(lambda e: _find(state, e.value))
        state['shelves'] = ui.element('div') \
            .classes('flex flex-col gap-4 w-full')
        _draw_shelves(state)


def _draw_shelves(state: Dict):
    spot = state.get('shelves')
    if not _alive(spot):
        return
    spot.clear()
    found = shown(state['reports'], state['find'])
    theirs = [r for r in found if not saved.is_built_in(r.name)]
    built = [r for r in found if saved.is_built_in(r.name)]
    with spot:
        if not found:
            ui.html('<div class="rp-none">No report matches that.</div>')
        for title, items in (('Your reports', theirs), ('Built in', built)):
            if not items and title == 'Built in':
                continue
            with ui.element('div').classes('rp-shelf'):
                ui.html(f'<div class="rp-shelf-head"><span class="rp-shelf-'
                        f'name">{title}</span><span class="rp-shelf-count">'
                        f'{len(items)}</span></div>')
                if not items:
                    ui.html('<div class="rp-none">None yet. New report, or '
                            'copy a built-in one.</div>')
                for report in items:
                    _library_item(state, report)


def _library_item(state: Dict, report: Report):
    chosen = state['chosen']
    on = chosen is not None and chosen.name == report.name \
        and state['view'] == 'edit'
    item = ui.element('button').classes(f'rp-item{" on" if on else ""}') \
        .props(f'type=button{" aria-current=true" if on else ""}')
    item.on('click', lambda r=report: _choose(state, r))
    with item:
        ui.html(f'<span class="rp-item-name">{escape(report.name)}</span>'
                f'<span class="rp-item-says">'
                f'{escape(wording.sentence(report))}</span>', tag='span') \
            .classes('flex flex-col gap-0.5')


def _find(state: Dict, wanted: Optional[str]):
    state['find'] = wanted or ''
    _draw_shelves(state)


def _choose(state: Dict, report: Report):
    state['chosen'] = report
    state['view'] = 'edit'
    state['editing'] = False
    state['tab'] = ''
    state['note'] = ('quiet', 'Built in · read-only') \
        if saved.is_built_in(report.name) else ('saved', 'Saved')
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
    with spot, ui.element('header').classes('rp-head'):
        with ui.element('div').classes('flex flex-col gap-1 min-w-0'):
            shelf = ('New report' if state['view'] == 'start'
                     else 'Built in' if _locked(state) else 'Your reports')
            ui.html(f'<nav aria-label="Breadcrumb" class="rp-crumb">'
                    f'<span>Report Builder</span><span aria-hidden="true">/'
                    f'</span><span>{shelf}</span></nav>')
            with ui.element('div').classes('rp-title-row'):
                if report is None:
                    ui.html('<span class="rp-dlg-title" style="font-size:24px'
                            '">New report</span>')
                    ui.html('<span class="rp-state quiet">Saved once you '
                            'choose what a row is</span>')
                    return
                title = ui.input(value=report.name) \
                    .props('borderless dense hide-bottom-space '
                           'aria-label="Report name"').classes('rp-title')
                if _locked(state):
                    title.props('readonly')
                else:
                    title.on('blur', lambda: _rename(state, title.value))
                    title.on('keydown.enter',
                             lambda: _rename(state, title.value))
                kind, words = ('quiet', 'Built in · read-only') \
                    if _locked(state) else state['note']
                icon = {'saved': 'check', 'quiet': 'lock',
                        'bad': 'error_outline'}[kind]
                with ui.element('span').classes(
                        f'rp-state{" quiet" if kind == "quiet" else ""}'
                        f'{" bad" if kind == "bad" else ""}'):
                    ui.icon(icon).classes('text-base')
                    ui.html(escape(words), tag='span')
        if report is None:
            return
        with ui.element('div').classes('flex gap-2'):
            ui.button('Duplicate', icon='content_copy',
                      on_click=lambda: _duplicate(state)) \
                .props('flat no-caps').classes('rp-head-btn')
            with ui.button(icon='more_horiz') \
                    .props('flat aria-label="More actions"') \
                    .classes('rp-head-btn'):
                with ui.menu():
                    _option_item(
                        Option('delete', 'Delete this report',
                               enabled=not _locked(state),
                               why='Built-in reports ship with the app and '
                                   'cannot be deleted.',
                               hint='Gone for everyone using this '
                                    'deployment'),
                        False, lambda _: _confirm_delete(state))


def _rename(state: Dict, wanted: str):
    report = state['chosen']
    wanted = (wanted or '').strip()
    if report is None or not wanted or wanted == report.name:
        return
    taken = {r.name for r in state['reports'] if r.name != report.name}
    if wanted in taken:
        ui.notify(f'There is already a report called {wanted}',
                  type='warning')
        _draw_head(state)
        return
    _change(state, replace(report, name=wanted))


def _duplicate(state: Dict):
    report = state['chosen']
    made = saved.copy_of(report, {r.name for r in state['reports']})
    _keep_new(state, made)


def _keep_new(state: Dict, made: Report):
    try:
        saved.keep(made)
    except Exception as exc:
        logger.error(f'could not save report: {exc}')
        ui.notify('That report could not be saved', type='negative')
        return
    state['reports'] = saved.mine()
    _choose(state, next(r for r in state['reports'] if r.name == made.name))


def _confirm_delete(state: Dict):
    report = state['chosen']
    with ui.dialog() as dialog, ui.card().classes('rp-dlg'):
        with ui.element('div').classes('rp-dlg-head'):
            ui.html(f'<div class="rp-dlg-title">Delete '
                    f'{escape(report.name)}?</div>')
        with ui.element('div').classes('rp-dlg-body'):
            ui.html('<div class="rp-quiet">The definition goes for everyone '
                    'on this deployment. Spreadsheets already downloaded '
                    'are not affected.</div>')
        with ui.element('div').classes('rp-dlg-foot'):
            ui.button('Cancel', on_click=dialog.close) \
                .props('flat no-caps')
            ui.button('Delete', on_click=lambda: (dialog.close(),
                                                  _delete(state))) \
                .props('unelevated no-caps color=negative')
    dialog.open()


def _delete(state: Dict):
    report = state['chosen']
    saved.drop(report.name)
    state['reports'] = saved.mine()
    _choose(state, state['reports'][0])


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
        ui.html('<div class="rp-start-kicker">Start here</div>'
                '<h2 id="start-q" class="rp-start-q">What should each row of '
                'the spreadsheet be?</h2><p class="rp-start-sub">Everything '
                'else hangs off this. You can link other records, filter '
                'them and split rows afterwards.</p>')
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
                            f'<span class="rp-spine-eg">For example: '
                            f'{escape(rules.EXAMPLES[option.value])}</span>',
                            tag='span').classes('flex flex-col gap-1.5 h-full')
        with ui.element('div').classes('rp-copies'):
            ui.html('<div class="rp-dlg-label">Or start from a copy of a '
                    'built-in report</div>')
            with ui.element('div').classes('rp-chip-row'):
                for report in saved.BUILT_IN:
                    ui.button(report.name, icon='content_copy',
                              on_click=lambda r=report: _keep_new(
                                  state, saved.copy_of(
                                      r, {x.name for x in state['reports']}))) \
                        .props('flat no-caps').classes('rp-copy')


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
        if _locked(state):
            with ui.element('div').classes('rp-lock').style(
                    'margin-bottom: 18px;'):
                ui.icon('lock').style('color: var(--accent);')
                ui.html('<span style="flex: 1 1 280px;">Built in, so it '
                        'stays as it ships. Make a copy to change it.</span>')
                ui.button('Make a copy', icon='content_copy',
                          on_click=lambda: _duplicate(state)) \
                    .props('unelevated no-caps')
        if _result(state) is not None and not state['editing']:
            _draw_fold(state, report)
            return
        with ui.element('section').classes('rp-card') \
                .props('aria-labelledby="what-h"'):
            with ui.element('div').classes('rp-card-head ruled'):
                ui.html('<h2 id="what-h" class="rp-h">What the report is</h2>')
                ui.html('<span class="rp-note">Each line reads into the '
                        'next. Greyed choices say why.</span>')
            with ui.element('div').classes('rp-clauses'):
                _clause_spine(state, report)
                _clause_conditions(state, report, ON_ROWS)
                _clause_link(state, report)
                if report.attach:
                    _clause_conditions(state, report, ON_ATTACHED)
                    _clause_keep_all(state, report)
                _clause_split(state, report)
                if report.expand:
                    _clause_conditions(state, report, ON_PARTS)


def _draw_fold(state: Dict, report: Report):
    """After a run: what was asked, in one line, with the way back in."""
    with ui.element('section').classes('rp-card'):
        with ui.element('div').classes('rp-fold'):
            ui.html('<span class="rp-h">The report</span>') \
                .style('flex: 0 0 auto;')
            ui.html(f'<span>{escape(wording.sentence(report))}</span>') \
                .classes('rp-fold-says')
            if not _locked(state):
                ui.button('Edit', icon='edit',
                          on_click=lambda: _edit_again(state)) \
                    .props('flat no-caps').classes('rp-plain')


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
        end = ui.element('div')
    return what, end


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
        ui.html(f'<span class="rp-hint">{escape(current.hint if current else "")}'
                f'</span>')
        if report.spine == 'risers':
            ui.switch('Include scrapped and not-in-programme joints',
                      value=report.whole_fleet,
                      on_change=lambda e: _change(state, replace(
                          report, whole_fleet=bool(e.value)))) \
                .props('dense' + (' disable' if locked else '')) \
                .classes('rp-hint')


def _clause_link(state: Dict, report: Report):
    locked = _locked(state)
    attach = report.attach
    problem = rules.link_problem(report)
    what, end = _clause('with', bad=bool(problem))
    options = rules.link_options(report)
    with what:
        if attach:
            _token(wording.REDUCED.get(attach.reduce, attach.reduce),
                   rules.reduce_options(report), attach.reduce,
                   lambda v: _change(state, reduced(report, v)),
                   'Which of them', locked)
            _token(wording.ATTACHED.get(attach.source, attach.source),
                   options, attach.source,
                   lambda v: _change(state, linked(report, v)),
                   'Linked record', locked, bad=bool(problem))
            if problem:
                _why(problem)
            else:
                by = {'assessments': 'by assessed date',
                      'inspections': 'by inspection date'}.get(attach.source)
                if attach.reduce in ('latest', 'first') and by:
                    ui.html(f'<span class="rp-hint">{by}</span>')
        else:
            enabled = [o for o in options if o.enabled]
            _add_menu('Link a record', options, None,
                      lambda v: _change(state, linked(report, v)),
                      locked or not enabled)
            if not enabled:
                _why(options[0].why if options else
                     'Nothing can be linked to these rows.', quiet=True)
            else:
                ui.html('<span class="rp-hint">Optional. Each row can carry '
                        'one of its records, or a count of them.</span>')
    if attach and not locked:
        with end:
            _remove_button(f'Remove the linked '
                           f'{wording.ATTACHED.get(attach.source, "record")}',
                           lambda: _change(state, linked(report, '')))


def _clause_keep_all(state: Dict, report: Report):
    what, _ = _clause('and', sub=True)
    row = wording.ONE_ROW.get(report.spine, report.spine)
    thing = wording.ATTACHED.get(report.attach.source, 'record')
    with what:
        ui.switch(f'Keep {row}s with no {thing}', value=report.keep_all,
                  on_change=lambda e: _change(state, replace(
                      report, keep_all=bool(e.value)))) \
            .props('dense' + (' disable' if _locked(state) else ''))
        ui.html(f'<span class="rp-hint">'
                + ('On, so the gaps show.' if report.keep_all else
                   f'Off: a {row} with none is left out of the file.')
                + '</span>')


def _clause_split(state: Dict, report: Report):
    locked = _locked(state)
    problem = rules.split_problem(report)
    what, end = _clause('split into', bad=bool(problem))
    options = rules.split_options(report)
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
                ui.html(f'<span class="rp-hint">{escape(current.hint)}'
                        f'</span>')
        else:
            enabled = [o for o in options if o.enabled]
            _add_menu('Split rows', options, None,
                      lambda v: _change(state, split(report, v)),
                      locked or not enabled)
            if not options:
                ui.html('<span class="rp-hint">These rows have nothing to '
                        'split.</span>')
            elif not enabled:
                _why(options[0].why, quiet=True)
            else:
                ui.html('<span class="rp-hint">Optional. One row per line '
                        'or weld instead of one per record.</span>')
    if report.expand and not locked:
        with end:
            _remove_button('Stop splitting rows',
                           lambda: _change(state, split(report, '')))


def _clause_conditions(state: Dict, report: Report, place: str):
    locked = _locked(state)
    items = conditions_in(report, place)
    problems = rules.condition_problems(report)
    join = {ON_ROWS: 'where', ON_ATTACHED: 'where', ON_PARTS: 'keeping'}[place]
    bad = any((place, at) in problems for at in range(len(items)))
    what, _ = _clause(join, sub=place != ON_ROWS, bad=bad)
    choosable = [c for c in rules.condition_fields(report, place)
                 if c.option.enabled]
    with what:
        for at, rule in enumerate(items):
            _condition_chip(state, report, place, at, rule,
                            problems.get((place, at), ''), locked)
        add = ui.button('Condition', icon='add',
                        on_click=lambda: _edit_condition(state, place)) \
            .props('flat no-caps dense').classes('rp-add')
        if locked or not choosable:
            add.disable()
        if not items:
            row = wording.ONE_ROW.get(report.spine, report.spine)
            hint = {
                ON_ROWS: f'Optional. Only the {row}s that match.',
                ON_ATTACHED: (
                    f'Optional. Which '
                    f'{wording.ATTACHED.get(report.attach.source, "record")}s'
                    f' count, before choosing '
                    f'{wording.REDUCED.get(report.attach.reduce, "")}.')
                if report.attach else '',
                ON_PARTS: 'Optional. Which of them get a row.',
            }[place]
            ui.html(f'<span class="rp-hint">{escape(hint)}</span>')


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
    value = wording.value_of(rule)
    clause = wording.a_rule(rule, _source_for(report, place))
    group = ui.element('div').classes(
        f'rp-cond{" bad" if problem else ""}{" locked" if locked else ""}') \
        .props(f'role=group aria-label="Condition: {escape(clause)}"')
    with group:
        for text, kind in ((title, ''), (op, ' op'), (value, ' val')):
            if not text:
                continue
            part = ui.element('button').classes(f'rp-cond-part{kind}') \
                .props('type=button')
            if not locked:
                part.on('click', lambda: _edit_condition(state, place, at))
            with part:
                ui.html(escape(text), tag='span')
        if not locked:
            x = ui.element('button').classes('rp-cond-x') \
                .props(f'type=button aria-label="Remove condition: '
                       f'{escape(clause)}"')
            x.on('click', lambda: _change(state,
                                          without_rule(report, place, at)))
            with x:
                ui.html('&times;', tag='span')
        if problem:
            ui.tooltip(problem)
    if problem:
        _why(problem)


def _source_for(report: Report, place: str) -> str:
    if place == ON_ROWS:
        return report.spine
    if place == ON_ATTACHED and report.attach:
        return report.attach.source
    return wording.part_source(report)


# ------------------------------------------------- shared bits of drawing

def _option_item(option: Option, on: bool, on_pick: Callable[[str], None]):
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
            if not option.enabled and option.why:
                ui.html(f'<div class="rp-opt-why"><span aria-hidden="true">'
                        f'&#9888;</span><span>{escape(option.why)}</span>'
                        f'</div>')


def _token(label: str, options: Sequence[Option], current: str,
           on_pick: Callable[[str], None], what: str, locked: bool,
           bad: bool = False):
    """A highlighted word that opens the choices for that word."""
    button = ui.button(label).props(
        f'flat no-caps dense icon-right=expand_more aria-haspopup=menu '
        f'aria-label="{escape(what)}: {escape(label)}. Change"') \
        .classes(f'rp-token{" bad" if bad else ""}')
    if locked:
        button.props(remove='icon-right')
        button.disable()
        return
    with button, ui.menu():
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
    with button, ui.menu():
        for option in options:
            _option_item(option, option.value == current, on_pick)


def _remove_button(label: str, on_click: Callable[[], None]):
    ui.button(icon='close', on_click=on_click) \
        .props(f'flat round dense aria-label="{escape(label)}"') \
        .classes('rp-x').tooltip(label)


def _why(text: str, quiet: bool = False):
    css = 'rp-why-quiet' if quiet else 'rp-why'
    icon = 'info' if quiet else 'error_outline'
    with ui.element('span').classes(css):
        ui.icon(icon).classes('text-base')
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
    """
    report = state['chosen']
    fields = rules.condition_fields(report, place)
    if not fields:
        return
    rule = conditions_in(report, place)[at] \
        if at is not None and at < len(conditions_in(report, place)) else None
    wanted = rule.field if rule else starting_on
    first = next((c for c in fields if wanted and c.path == wanted), None) \
        or next((c for c in fields if c.option.enabled), fields[0])

    held: Dict = {'field': first, 'op': '', 'values': set(), 'text': '',
                  'low': None, 'high': None, 'year': rules.years()[0],
                  'days': 365, 'start': '', 'end': ''}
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

    where = {ON_ROWS: f'the {wording.ONE_ROW.get(report.spine, "row")}',
             ON_ATTACHED: f'the linked '
                          f'{wording.ATTACHED.get(report.attach.source, "") if report.attach else ""}',
             ON_PARTS: f'each {wording.SPLIT.get(report.expand.over, "part") if report.expand else ""}'}[place]

    with ui.dialog() as dialog, ui.card().classes('rp-dlg'):
        with ui.element('div').classes('rp-dlg-head'):
            ui.html(f'<div class="rp-dlg-title">Only where {escape(where)}'
                    f'</div>')
        body = ui.element('div').classes('rp-dlg-body')
        with ui.element('div').classes('rp-dlg-foot'):
            error = ui.html('', tag='span').classes('rp-dlg-err')
            ui.button('Cancel', on_click=dialog.close).props('flat no-caps')
            ui.button('Apply', on_click=lambda: _apply_condition(
                state, place, at, held, dialog, error)) \
                .props('unelevated no-caps').classes('rp-primary')

    def draw():
        body.clear()
        error.set_content('')
        chosen = held['field']
        with body:
            with ui.element('div'):
                ui.html('<div class="rp-dlg-label">Field</div>')
                with ui.button(chosen.field.title) \
                        .props('flat no-caps aria-haspopup=menu '
                               'icon-right=expand_more') \
                        .classes('rp-field'):
                    with ui.menu().props('max-height=420px'):
                        _field_menu(fields, report, chosen.path, pick_field)
            with ui.element('div'):
                ui.html('<div class="rp-dlg-label">Is</div>')
                operators = {o.value: o.label
                             for o in rules.operator_options(chosen.field)}
                if held['op'] not in operators:
                    held['op'] = next(iter(operators))
                ui.toggle(operators, value=held['op'],
                          on_change=lambda e: pick_op(e.value)) \
                    .props('no-caps unelevated toggle-color=primary '
                           'color=white text-color=dark spread') \
                    .classes('rp-ops flex-wrap')
            _condition_value(held, report, redraw=draw)

    def pick_field(path: str):
        held['field'] = next(c for c in fields if c.path == path)
        held['values'] = set()
        held['op'] = rules.operator_options(held['field'].field)[0].value
        draw()

    def pick_op(value: str):
        held['op'] = value
        draw()

    draw()
    dialog.open()


def _field_menu(fields, report: Report, current: str,
                on_pick: Callable[[str], None]):
    """
    The fields a condition can be on: the ones it can, then the ones it
    cannot under each reason, said once. Fifteen greyed fields each saying
    "only on the detail" is a wall; one heading saying it is not.
    """
    def title(one) -> str:
        if one.path.startswith('riser.') and report.spine != 'risers':
            return f'Riser: {one.option.label}'
        return one.option.label

    for one in fields:
        if one.option.enabled:
            _option_item(Option(one.path, title(one)), one.path == current,
                         on_pick)
    reasons: Dict[str, List] = {}
    for one in fields:
        if not one.option.enabled:
            reasons.setdefault(one.option.why, []).append(one)
    for why, theirs in reasons.items():
        ui.separator()
        ui.html(f'<div class="rp-pick-off" style="padding-top:10px;">'
                f'<b>{escape(why)}</b></div>')
        for one in theirs:
            _option_item(Option(one.path, title(one), False), False, on_pick)


def _condition_value(held: Dict, report: Report, redraw: Callable):
    field = held['field'].field
    op = held['op']
    if op in ('empty', 'present', 'yes', 'no', 'this_year'):
        if op == 'this_year':
            ui.html('<div class="rp-quiet">Moves on by itself each January, '
                    'so the report keeps meaning this year.</div>')
        return
    with ui.element('div'):
        if field.kind == CHOICE and op in ('is', 'is_not'):
            ui.html('<div class="rp-dlg-label">Any of</div>')
            values = rules.values_for(field, report)
            with ui.element('div').classes('rp-chips'):
                for option in values:
                    on = any(option.value.casefold() == str(v).casefold()
                             for v in held['values'])
                    chip = ui.element('button').classes(
                        f'rp-chip{" on" if on else ""}') \
                        .props(f'type=button aria-pressed={str(on).lower()}')
                    if not option.enabled:
                        chip.props('disabled')
                        with chip:
                            ui.tooltip(option.why)
                    else:
                        chip.on('click', lambda o=option: toggle(o.value))
                    with chip:
                        if on:
                            ui.icon('check').classes('text-sm')
                        ui.html(escape(option.label), tag='span')
            off = [o for o in values if not o.enabled]
            if off:
                ui.html(f'<div class="rp-quiet" style="margin-top:8px;">'
                        f'{escape(off[0].why)}</div>')
            ui.html('<div class="rp-quiet" style="margin-top:8px;">Merit\'s '
                    'own list. Tick more than one for any of them.</div>')
        elif op == 'last':
            ui.html('<div class="rp-dlg-label">How far back</div>')
            ui.select({days: label.capitalize() for days, label
                       in rules.SPANS}, value=held['days'],
                      on_change=lambda e: held.update(days=e.value)) \
                .props('outlined dense').classes('w-64')
            ui.html('<div class="rp-quiet" style="margin-top:8px;">Counted '
                    'back from the moment the report runs.</div>')
        elif op == 'year':
            ui.html('<div class="rp-dlg-label">Year</div>')
            ui.select(rules.years(), value=held['year'],
                      on_change=lambda e: held.update(year=e.value)) \
                .props('outlined dense').classes('w-40')
        elif field.kind == DATE:
            with ui.element('div').classes('rp-chip-row'):
                if op in ('between', 'after'):
                    ui.input('From' if op == 'between' else 'On or after',
                             value=held['start'],
                             on_change=lambda e: held.update(start=e.value)) \
                        .props('outlined dense type=date stack-label')
                if op == 'between':
                    ui.html('<span class="rp-quiet">and</span>')
                if op in ('between', 'before'):
                    ui.input('To' if op == 'between' else 'On or before',
                             value=held['end'],
                             on_change=lambda e: held.update(end=e.value)) \
                        .props('outlined dense type=date stack-label')
        elif field.kind == NUMBER:
            with ui.element('div').classes('rp-chip-row'):
                if op in ('at_least', 'between'):
                    ui.number('At least' if op == 'at_least' else 'From',
                              value=held['low'],
                              on_change=lambda e: held.update(low=e.value)) \
                        .props('outlined dense').classes('w-40')
                if op == 'between':
                    ui.html('<span class="rp-quiet">and</span>')
                if op in ('at_most', 'between'):
                    ui.number('At most' if op == 'at_most' else 'To',
                              value=held['high'],
                              on_change=lambda e: held.update(high=e.value)) \
                        .props('outlined dense').classes('w-40')
        else:
            ui.input('Text', value=held['text'],
                     on_change=lambda e: held.update(text=e.value or '')) \
                .props('outlined dense').classes('w-full')
            ui.html('<div class="rp-quiet" style="margin-top:8px;">Matched '
                    'whatever its capitals.</div>')

    def toggle(value: str):
        same = {v for v in held['values']
                if str(v).casefold() == value.casefold()}
        if same:
            held['values'] -= same
        else:
            held['values'].add(value)
        redraw()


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
        elif state['made_for'] == report.name and state['failed']:
            _status_failed(state)
        elif state['made_for'] == report.name and state['cancelled']:
            _status_card('empty', 'block', 'Stopped',
                         'Nothing was downloaded. The definition is as you '
                         'left it.', [('Run again', 'play_arrow', True,
                                       lambda: _run(state))])
        elif _result(state) is not None:
            _status_done(state, _result(state))


def _status_card(kind: str, icon: str, big: str, small: str, buttons,
                 extra: Optional[Callable] = None):
    with ui.element('section').classes(f'rp-card rp-status {kind}') \
            .props('aria-live=polite'):
        with ui.element('div').classes('rp-status-icon'):
            if kind == 'busy':
                ui.spinner(size='22px').style('color: var(--accent);')
            else:
                ui.icon(icon).classes('text-2xl')
        with ui.element('div').classes('rp-status-text'):
            ui.html(f'<div class="rp-status-big">{escape(big)}</div>'
                    f'<div class="rp-status-small">{escape(small)}</div>')
            if extra:
                extra()
        for label, icon_name, primary, on_click in buttons:
            ui.button(label, icon=icon_name, on_click=on_click) \
                .props('flat no-caps') \
                .classes('rp-primary' if primary else 'rp-plain')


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
                               show_value=False, size='6px') \
                .classes('rp-progress').style('margin-top: 10px;')

    _status_card('busy', '', f'{what}{" · " + count if count else ""}',
                 f'{rigs}. You can leave this page; the file waits here.',
                 [('Cancel', 'close', False, lambda: _cancel(state))],
                 extra=bar)


def _status_failed(state: Dict):
    _status_card('fail', 'error_outline', "The report didn't finish",
                 f'{state["failed"]} Nothing was downloaded.',
                 [('Try again', 'refresh', True, lambda: _run(state))])


def _status_done(state: Dict, made: Dict):
    rigs = made.get('rigs') or []
    on = rigs[0] if len(rigs) == 1 else f'{len(rigs)} rigs'
    at = made.get('at')
    when = f'Run today at {at:%H:%M}' if isinstance(at, datetime) \
        and at.date() == date.today() else \
        (f'Run {at:%d %b at %H:%M}' if isinstance(at, datetime) else 'Run')
    reads = made.get('reads', 0)
    bits = [when, f'{reads} read{"" if reads == 1 else "s"} from Merit']
    gaps = made.get('gaps', 0)
    report = state['chosen']
    if gaps and report.attach:
        row = wording.ONE_ROW.get(report.spine, report.spine)
        thing = wording.ATTACHED.get(report.attach.source, 'record')
        which = ' matching' if report.attach.where else ''
        bits.append(f'{gaps} {row}{"" if gaps == 1 else "s"} with no'
                    f'{which} {thing}')
    if not made['rows']:
        conditions = [wording.rules(report.where, report.spine)] \
            if report.where else []
        if report.attach and report.attach.where and not report.keep_all:
            conditions.append(wording.rules(report.attach.where,
                                            report.attach.source))
        why = (f'Nothing there matches: {"; ".join(conditions)}. Try '
               f'another rig, or loosen a condition.' if conditions else
               'Merit holds nothing of this kind on these rigs.')
        _status_card('empty', 'search_off', f'No rows on {on}', why,
                     [('Edit conditions', 'tune', False,
                       lambda: _edit_again(state))])
        return
    many = made['rows']
    _status_card('ok', 'task_alt', f'{many:,} row{"" if many == 1 else "s"}'
                 f' from {on}', ' · '.join(bits),
                 [('Run again', 'refresh', False, lambda: _run(state)),
                  ('Download .xlsx', 'download', True,
                   lambda: ui.download(made['blob'], made['name']))])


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
            ui.html(f'<div class="flex items-baseline gap-2.5"><h2 id='
                    f'"sheet-h" class="rp-h">Spreadsheet</h2><span class='
                    f'"rp-note">{many} column{"" if many == 1 else "s"}'
                    + (f' · <span style="color: var(--critical);">'
                       f'{len(problems)} cannot be filled</span>'
                       if problems else '') + '</span></div>')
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
                shown_now = len(_tab_rows(state, made))
                total = made['per_rig'].get(state['tab'], made['rows']) \
                    if state['tab'] in made['per_rig'] else made['rows']
                if shown_now < total:
                    ui.html(f'<span>The first {shown_now:,} of {total:,} '
                            f'rows. The file has every one.</span>')
                else:
                    ui.html(f'<span>All {total:,} rows shown. Same as the '
                            f'downloaded file.</span>')
            has_rig = any(FIELDS.get(k) is not None
                          and FIELDS[k].title == 'Rig'
                          for k in report.columns)
            tabs = workbook_sheets(_rig_names(state), has_rig, report.name)
            ui.html('<span class="rp-sheets"><span class="material-icons" '
                    'aria-hidden="true" style="font-size:16px">grid_on</span>'
                    f'Sheets: {escape(", ".join(tabs))}</span>')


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
    rows = made['first']
    tab = state['tab']
    if tab not in ('', 'All Rigs', 'Summary') and made.get('rig_title'):
        rows = [r for r in rows
                if str(r['cells'].get(made['rig_title']) or '') == tab]
    return rows[:SHOWN_ROWS]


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
            with ui.element('thead'), ui.element('tr'):
                for key in report.columns:
                    _header(state, report, key, problems.get(key, ''),
                            locked)
                with ui.element('th').classes('rp-th-add') \
                        .props('scope=col'):
                    _column_chooser(state, report, locked)
            with ui.element('tbody'):
                if not report.columns:
                    with ui.element('tr'):
                        with ui.element('td').classes('gap'):
                            ui.html('No columns yet. Add one to start.',
                                    tag='span')
                        ui.element('td').classes('end')
                elif made is not None and made['rows']:
                    _real_rows(report, made, _tab_rows(state, made))
                else:
                    _ghost_rows(report)


def _header(state: Dict, report: Report, key: str, problem: str,
            locked: bool):
    found = FIELDS.get(key)
    title = found.title if found else key
    source = found.source if found else ''
    colour = look.SOURCE_COLOURS.get(source, '#5f6b7a')
    at = report.columns.index(key)
    with ui.element('th').classes('bad' if problem else '') \
            .props('scope=col'):
        with ui.element('div').classes('rp-th'):
            with ui.element('span').classes('rp-th-text'):
                ui.html(f'<span class="rp-th-title">{escape(title)}</span>'
                        f'<span class="rp-th-from"><span class="rp-dot" '
                        f'style="background:{colour}"></span>'
                        f'{escape(SOURCE_TITLES.get(source, "Unknown"))}'
                        + ('<span class="rp-th-slow">· Slower</span>'
                           if found and found.costly else '')
                        + '</span>'
                        + (f'<span class="rp-th-bad">{escape(problem)}</span>'
                           if problem else ''), tag='span') \
                    .classes('flex flex-col gap-0.5')
            if locked:
                return
            with ui.button(icon='more_horiz').props(
                    f'flat round dense aria-label="Column options: '
                    f'{escape(title)}"').classes('rp-th-menu'):
                with ui.menu():
                    _option_item(Option('left', 'Move left',
                                        enabled=at > 0,
                                        why='Already the first column.'),
                                 False, lambda _: _change(state, replace(
                                     report, columns=moved(report.columns,
                                                           key, -1))))
                    _option_item(Option('right', 'Move right',
                                        enabled=at < len(report.columns) - 1,
                                        why='Already the last column.'),
                                 False, lambda _: _change(state, replace(
                                     report, columns=moved(report.columns,
                                                           key, 1))))
                    place = place_of_column(report, key)
                    filterable = place is not None and any(
                        c.field.key == key and c.option.enabled
                        for c in rules.condition_fields(report, place))
                    _option_item(
                        Option('filter', 'Only rows where…',
                               enabled=filterable,
                               why=('Read from the detail, after the rows are '
                                    'chosen, so it cannot choose them.'
                                    if found and found.costly
                                    else 'Not something a condition can '
                                         'be on.'),
                               hint='Add a condition on this column'),
                        False, lambda _: _condition_on(state, key))
                    ui.separator()
                    _option_item(Option('remove', 'Remove column'), False,
                                 lambda _: _change(state, replace(
                                     report, columns=tuple(
                                         k for k in report.columns
                                         if k != key))))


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
        .props('flat no-caps aria-haspopup=menu').classes('rp-add-col')
    if locked:
        button.disable()
        return
    with button, ui.menu().classes('rp-pick').props('max-height=520px'):
        with ui.element('div').classes('rp-pick-find'):
            find = ui.input(placeholder='Find a column') \
                .props('outlined dense clearable autofocus '
                       'aria-label="Find a column"').classes('w-full')
        listing = ui.element('div')
        ui.html('<div class="rp-pick-foot">Slower columns read Merit once '
                'per assessment: fine for one rig, a few minutes for a big '
                'fleet.</div>')

    def draw(wanted: str = ''):
        listing.clear()
        wanted = (wanted or '').strip().casefold()
        with listing:
            for group in rules.column_groups(report):
                colour = look.SOURCE_COLOURS.get(group.source, '#5f6b7a')
                fields = [o for o in group.fields
                          if not wanted or wanted in o.label.casefold()]
                if not fields:
                    continue
                ui.html(f'<div class="rp-pick-group"><span class="rp-dot" '
                        f'style="background:{colour}"></span>'
                        f'{escape(group.title)}</div>')
                if not group.enabled:
                    names = ', '.join(o.label for o in fields[:6])
                    more = len(fields) - 6
                    ui.html(f'<div class="rp-pick-off"><b>{escape(group.why)}'
                            f'</b><br>{escape(names)}'
                            f'{f" and {more} more" if more > 0 else ""}'
                            f'</div>')
                    continue
                for option in fields:
                    taken = option.value in report.columns
                    item = ui.menu_item(
                        on_click=lambda o=option: _change(state, replace(
                            report, columns=report.columns + (o.value,)))) \
                        .classes('rp-pick-item')
                    if taken or not option.enabled:
                        item.props('disable')
                    with item:
                        with ui.element('div').classes('rp-opt-row'):
                            ui.html(escape(option.label), tag='span')
                            if taken:
                                ui.icon('check').classes('rp-tick')
                            elif FIELDS[option.value].costly:
                                ui.html('<span class="rp-slow">Slower</span>',
                                        tag='span')
                        if not option.enabled and not taken:
                            ui.html(f'<div class="rp-opt-why">'
                                    f'{escape(option.why)}</div>')

    find.on_value_change(lambda e: draw(e.value))
    draw()


def _ghost_rows(report: Report):
    """Before a run: the shape of the file, with nothing read yet."""
    rows = ghost(report)
    merge = set(merged_titles(report))
    span = spans(rows)
    for at, row in enumerate(rows):
        with ui.element('tr'):
            gap_said = False
            for key in report.columns:
                found = FIELDS.get(key)
                title = found.title if found else key
                if title in merge and span[at] == 0:
                    continue
                value = row['cells'].get(key)
                props = f'rowspan={span[at]}' \
                    if title in merge and span[at] > 1 else ''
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
    return max(30, min(110, len(title) * 6))


def _real_rows(report: Report, made: Dict, rows: Sequence[Dict]):
    """After a run: the first rows of the real answer, merged as the file is."""
    merge = set(made.get('merge') or ())
    span = spans(rows)
    titles = made['heads']
    for at, row in enumerate(rows):
        with ui.element('tr'):
            for title in titles:
                if title in merge and span[at] == 0:
                    continue
                value = row['cells'].get(title)
                number = isinstance(value, (int, float)) \
                    and not isinstance(value, bool)
                css = 'num' if number else ''
                props = f'rowspan={span[at]}' \
                    if title in merge and span[at] > 1 else ''
                with ui.element('td').classes(css).props(props):
                    ui.html(escape(said(value)), tag='span')
            ui.element('td').classes('end')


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
        with ui.element('span').classes(f'rp-cost{" slow" if slow else ""}'):
            ui.icon('bolt' if slow else 'sync_alt').classes('text-base')
            if state['sites']:
                ui.html(escape(gather.estimate(report, FIELDS,
                                               rigs=len(state['sites']))),
                        tag='span')
            else:
                ui.html('Choose a rig to see what this asks Merit for',
                        tag='span')
        run = ui.button('Run report', icon='play_arrow',
                        on_click=lambda: _run(state)) \
            .props('unelevated no-caps').classes('rp-run')
        if blockers or busy:
            run.disable()
    if not blockers:
        return
    fixable = bool(rules.column_problems(report)
                   or rules.condition_problems(report)
                   or rules.link_problem(report)
                   or rules.split_problem(report))
    with stop, ui.element('div').classes('rp-block') \
            .props('role=status aria-label="What stops this running"'):
        for words in blockers:
            quiet = words.startswith(('Choose at least', 'Add at least'))
            with ui.element('span').classes(
                    f'rp-block-item{" quiet" if quiet else ""}'):
                ui.icon('info' if quiet else 'error_outline') \
                    .classes('text-base')
                ui.html(escape(words), tag='span')
        if fixable and not _locked(state):
            ui.button('Remove what cannot be filled', icon='cleaning_services',
                      on_click=lambda: _change(state,
                                               rules.tidied(report))) \
                .props('flat no-caps').classes('rp-tidy')


def _resite(state: Dict, chosen: List[str]):
    state['sites'] = list(chosen)
    _redraw(state, 'run', 'sheet')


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
        saved.keep(made, replacing=old.name)
        state['note'] = ('saved', 'Saved')
    except Exception as exc:
        logger.error(f'could not save report {made.name!r}: {exc}')
        state['note'] = ('bad', 'Not saved')
        ui.notify('That change could not be saved', type='negative')
    state['reports'] = [made if r.name == old.name else r
                        for r in state['reports']]
    state['chosen'] = made
    if state['made_for'] in (old.name, made.name):
        state['made'] = None
        state['made_for'] = ''
        state['failed'] = ''
        state['cancelled'] = False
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
    job.payload.update({'report': report.name, 'sites': site_ids})

    def work(current, *_):
        api = _Counted(MeritAPIClient(auth))

        def told(what, at, total):
            current.progress.update(at, max(total, 1), what)

        def stop():
            return current.status == JobStatus.CANCELLED

        rows = gather.run(api, running, site_ids, FIELDS, told=told,
                          stop=stop)
        told('Writing the spreadsheet', 1, 1)
        made = reporting.cells(running, rows, FIELDS)
        heads = reporting.titles(running, FIELDS)
        merge = merged_titles(running)
        rig_title = 'Rig' if 'Rig' in heads else ''
        per_rig: Dict[str, int] = {}
        for row in made:
            rig = str(row.get(rig_title) or '') if rig_title else ''
            per_rig[rig] = per_rig.get(rig, 0) + 1
        blob = sheet.write(running.name, heads, made, repeated=merge,
                           flag_on='Joint Number' if 'Joint Number' in heads
                           else '')
        numbers = blocks_of(rows)
        return {
            'name': sheet.filename(running.name), 'blob': blob,
            'rows': len(made), 'heads': heads, 'merge': merge,
            'first': [{'block': numbers[at], 'cells': cells}
                      for at, cells in enumerate(made[:PREVIEW_ROWS])],
            'per_rig': per_rig, 'rig_title': rig_title,
            'rigs': [r for r in per_rig if r] or rig_names,
            'reads': api.calls, 'gaps': gaps_in(running, rows),
            'at': datetime.now(),
        }

    state['job'] = job.id
    state['made'] = None
    state['made_for'] = report.name
    state['failed'] = ''
    state['cancelled'] = False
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


def _took(state: Dict, result: Dict, name: str):
    state['made'] = result
    state['made_for'] = name
    state['editing'] = False
    state['tab'] = ''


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
    name = job.payload.get('report', '')
    if job.status == JobStatus.COMPLETED and isinstance(job.result, dict):
        _took(state, job.result, name)
    elif job.status == JobStatus.CANCELLED:
        state['cancelled'] = True
        state['made_for'] = name
    else:
        state['failed'] = _plainly(job.error)
        state['made_for'] = name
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

def _alive(element) -> bool:
    if element is None:
        return False
    try:
        return element.client is not None
    except RuntimeError:
        return False
