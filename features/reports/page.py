"""
Report Builder: pick a report, pick the rigs, get a spreadsheet.

A shelf and a workbench. The reports somebody keeps on the left, the one in
hand on the right -- most visits are "run the monthly list" rather than
"design something", and a page opening on a blank builder makes the common
case do the rare case's work.

The workbench reads top to bottom the way a person thinks about a report:

  What it gives you   the report as a sentence, and the sentence is the
                      control. "One row per [riser], with [the latest]
                      [assessment] where [status is Confirmed], split into
                      [each line]" -- every highlighted word is a button
                      that changes that word.
  The spreadsheet     the columns as the header row of the file they will
                      become. Click a header to move or remove it; the +
                      at the end of the row adds one. Before a run each
                      column says where it comes from; after one, the
                      first rows of the real answer sit under it.
  Rigs                which rigs, what it will cost, and the run.

The first version printed the sentence and then repeated every choice as a
dropdown underneath it, and listed the columns beside a preview of those
same columns. Each choice was on screen twice. Here each is on screen once,
in the place it takes effect.

What this page does not do is decide anything about reports. The shape of
one is domain/reporting.py, the fields domain/report_fields.py, the reading
gather.py and the workbook sheet.py. This asks and draws.
"""

import asyncio
from dataclasses import replace
from datetime import date, datetime
from html import escape
from typing import Callable, Dict, List, Optional, Sequence

from nicegui import ui

from core import session, sites
from core.api_client import MeritAPIClient
from core.job_manager import job_manager, JobStatus
from core.logger import logger
from domain import reporting
from domain.report_fields import FIELDS, SPINES
from domain.reporting import Attach, Expand, Narrow, Report
from features.reports import gather, look, saved, sheet, wording
from ui import blocks, sitepicker
from ui.controls import hint
from ui.layout import app_shell, require_sign_in

KIND = 'report'
ACCENT = '#1f3a5f'

#: How many rows of a finished run sit under the headers. Enough to see
#: the shape -- a joint's block of four lines, a joint with nothing -- and
#: few enough that the page does not become the spreadsheet.
PREVIEW_ROWS = 12

#: The column groups the + menu shows, in the order it shows them.
GROUPS = (
    ('The riser', 'spine.'),
    ('What is attached', 'attached.'),
    ('Each line', 'part.'),
    ('About the match', 'match.'),
)

#: What each spine may have hung off it, in the sentence's own words.
ATTACHABLE = {
    'risers': {'assessments': 'assessment', 'inspections': 'inspection'},
}

REDUCES = {'latest': 'the latest', 'first': 'the first', 'all': 'every',
           'exists': 'whether there is any', 'count': 'how many'}

SPLITS = {'anomalies': 'each line',
          'recorded_anomalies': 'each line with an anomaly'}

#: What each collection joins on, and the date it is newest by.
JOINS = {'assessments': ('riser_id', 'assessed_date'),
         'inspections': ('riser.id', 'date')}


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


def can_split(report: Report) -> bool:
    """
    Whether splitting into lines means anything for this report.

    The lines are on an assessment, so there has to be one: as the spine,
    or hung off it. Offered on a riser with inspections attached, the split
    would find nothing to split and every row would stay one row.
    """
    if report.spine == 'assessments':
        return True
    return bool(report.attach and report.attach.source == 'assessments')


def where_from(report: Report, key: str) -> str:
    """
    What a column will hold, said before there is anything in it.

    The empty preview row reads "from the riser", "from the assessment",
    "per line" -- which is what tells somebody that adding Assessor gives
    one assessor a row and adding Remaining Life gives four.
    """
    found = FIELDS.get(key)
    if found is None:
        return ''
    if key == 'match.exists':
        return 'yes or no'
    if key == 'match.count':
        return 'a count'
    if found.of == 'spine':
        return f'from the {wording.ONE_ROW.get(report.spine, report.spine)}'
    if found.of == 'attached' and report.attach:
        return (f'from the '
                f'{wording.ATTACHED.get(report.attach.source, report.attach.source)}')
    if found.of == 'part' and report.expand:
        return f'per {wording.SPLIT.get(report.expand.over, "part")}'
    return ''


def workbook_sheets(rig_names: Sequence[str]) -> List[str]:
    """The tabs the file will have, the same rule as sheet.write."""
    if not rig_names:
        return ['Summary', 'one per rig', 'All Rigs']
    if len(rig_names) == 1:
        return ['Summary', rig_names[0]]
    return ['Summary', *rig_names, 'All Rigs']


def said(value) -> str:
    """A cell's value as the preview shows it."""
    if value is None or value == '':
        return ''
    if isinstance(value, bool):
        return 'Yes' if value else 'No'
    if isinstance(value, (datetime, date)):
        return value.strftime('%d-%b-%y')
    return str(value)


# -------------------------------------------------------------------- page

def create_reports_page():
    """Compose the page."""
    if not require_sign_in():
        return

    app_shell('Report Builder',
              'Any report from Merit, as a spreadsheet')
    ui.add_head_html('<style>' + blocks.CSS + sitepicker.CSS + look.CSS
                     + '</style>')
    ui.add_body_html(sitepicker.JS)

    state: Dict = {
        'reports': saved.mine(),
        'chosen': None,          # the report in hand
        'find': '',
        'sites': [],
        'busy': None,
        'made': None,            # what the last run produced
        'owner': session.current().id,
    }
    state['chosen'] = state['reports'][0] if state['reports'] else None

    with ui.element('div').classes('rp-shell page-width'):
        state['shelf'] = ui.element('div').classes('panel w-full')
        state['bench'] = ui.element('div').classes('w-full')

    _draw_shelf(state)
    _draw_bench(state)
    ui.timer(1.0, lambda: _tick(state))


# ----------------------------------------------------------------- the shelf

def _draw_shelf(state: Dict):
    shelf = state.get('shelf')
    if not _alive(shelf):
        return
    shelf.clear()
    with shelf:
        with ui.element('div').classes('ndt-panel-head'):
            ui.html('<span class="ndt-panel-name">Your reports</span>')
        with ui.element('div').classes('rp-shelf'):
            box = ui.input(label='Find a report', value=state['find']) \
                .props('outlined dense clearable hide-bottom-space') \
                .classes('w-full')
            box.on_value_change(lambda e: _find(state, e.value))
            state['cards'] = ui.element('div').classes('rp-cards')
            _draw_cards(state)
            ui.button('New report', icon='add',
                      on_click=lambda: _new(state)) \
                .props('flat no-caps align=left') \
                .classes('w-full').style(f'color: {ACCENT}; min-height: 44px;')


def _draw_cards(state: Dict):
    cards = state.get('cards')
    if not _alive(cards):
        return
    cards.clear()
    found = shown(state['reports'], state['find'])
    with cards:
        if not found:
            ui.html('<div class="rp-none">No report matches that.</div>')
        for report in found:
            _shelf_card(state, report)


def _shelf_card(state: Dict, report: Report):
    on = state['chosen'] is not None and state['chosen'].name == report.name
    tag = ('<span class="rp-card-tag">Built in</span>'
           if saved.is_built_in(report.name) else '')
    with ui.element('button').classes(f'rp-card{" on" if on else ""}') \
            .on('click', lambda r=report: _choose(state, r)):
        ui.html(f'<span class="rp-card-top"><span class="rp-card-name">'
                f'{escape(report.name)}</span>{tag}</span>'
                f'<span class="rp-card-note">'
                f'{escape(wording.summary(report).capitalize())}</span>',
                tag='span')


def _find(state: Dict, wanted: Optional[str]):
    state['find'] = wanted or ''
    _draw_cards(state)


def _choose(state: Dict, report: Report):
    state['chosen'] = report
    state['made'] = None
    _draw_shelf(state)
    _draw_bench(state)


def _new(state: Dict):
    made = Report(name=_untaken(state, 'New report'), spine='risers',
                  columns=('spine.joint_number', 'spine.serial_number',
                           'spine.site_name'))
    state['reports'].append(made)
    state['find'] = ''
    _choose(state, made)


def _untaken(state: Dict, wanted: str) -> str:
    taken = {r.name for r in state['reports']}
    if wanted not in taken:
        return wanted
    for number in range(2, 200):
        if f'{wanted} {number}' not in taken:
            return f'{wanted} {number}'
    return wanted


# --------------------------------------------------------------- the bench

def _draw_bench(state: Dict):
    bench = state.get('bench')
    if not _alive(bench):
        return
    bench.clear()
    report = state['chosen']
    with bench:
        if report is None:
            _nothing_chosen()
            return
        _draw_sentence(state, report)
        _draw_sheet(state, report)
        _draw_run(state, report)


def _nothing_chosen():
    with ui.element('div').classes('panel w-full'):
        with ui.element('div').classes('rp-empty'):
            ui.html('<div class="rp-empty-head">No report chosen</div>'
                    '<p>Pick one on the left to run it, or start a new one. '
                    'A report is a definition you keep: the same one run next '
                    'month gives the same columns.</p>')


# ------------------------------------------------------------ the sentence

def _draw_sentence(state: Dict, report: Report):
    with ui.element('div').classes('panel w-full rp-gap'):
        with ui.element('div').classes('ndt-panel-head'):
            ui.html('<span class="ndt-panel-name">What it gives you</span>')
            ui.element('div').style('flex: 1;')
            name = ui.input(label='Name', value=report.name) \
                .props('outlined dense hide-bottom-space').classes('rp-name')
            name.on('blur', lambda: _rename(state, report, name.value))
            name.on('keydown.enter',
                    lambda: _rename(state, report, name.value))
            if not saved.is_built_in(report.name):
                ui.button(icon='delete_outline',
                          on_click=lambda: _forget(state, report)) \
                    .props('flat round dense aria-label="Forget this report"') \
                    .style('color: var(--text-muted);') \
                    .tooltip('Forget this report')

        with ui.element('div').classes('rp-body'):
            with ui.element('div').classes('rp-sentence'):
                _words('One row per ')
                _token(wording.ONE_ROW.get(report.spine, report.spine),
                       {k: wording.ONE_ROW.get(k, k) for k in SPINES},
                       lambda k: _respine(state, report, k),
                       'What one row is')

                offered = ATTACHABLE.get(report.spine, {})
                attach = report.attach
                if attach:
                    _words(', with ')
                    _token(REDUCES.get(attach.reduce, attach.reduce), REDUCES,
                           lambda k: _reattach(state, report, reduce=k),
                           'Which of them')
                    _token(wording.ATTACHED.get(attach.source, attach.source),
                           {**offered, '': 'nothing'},
                           lambda k: _reattach(state, report, source=k),
                           'What is attached')
                    if attach.where:
                        _words(' where ')
                        for at, rule in enumerate(attach.where):
                            _condition(state, report, at, rule)
                    _add('condition', lambda: _filter_dialog(state, report))
                elif offered:
                    _words(' ')
                    _add_menu('with something attached', offered,
                              lambda k: _reattach(state, report, source=k))

                if can_split(report):
                    if report.expand:
                        _words(', split into ')
                        _token(SPLITS.get(report.expand.over,
                                          report.expand.over),
                               {**SPLITS, '': 'one row each, not split'},
                               lambda k: _resplit(state, report, k),
                               'How each row splits')
                    else:
                        _words(' ')
                        _add_menu('split into lines', SPLITS,
                                  lambda k: _resplit(state, report, k))
                _words('.')
            ui.html('<p class="rp-help">Every highlighted word is a choice. '
                    'Change it and the spreadsheet below changes with '
                    'it.</p>')


def _words(text: str):
    ui.html(escape(text), tag='span').classes('rp-w')


def _token(shown_as: str, options: Dict[str, str],
           on_pick: Callable[[str], None], label: str):
    """A word in the sentence that opens the choices for that word."""
    with ui.button(shown_as).props(
            f'flat no-caps dense icon-right=expand_more '
            f'aria-label="{escape(label)}: {escape(shown_as)}. Change"') \
            .classes('rp-token'):
        with ui.menu().props('auto-close'):
            for key, words in options.items():
                ui.menu_item(words, on_click=lambda k=key: on_pick(k)) \
                    .style('min-height: 40px;')


def _add(text: str, on_click: Callable[[], None]):
    ui.button(text, icon='add', on_click=on_click) \
        .props('flat no-caps dense').classes('rp-add')


def _add_menu(text: str, options: Dict[str, str],
              on_pick: Callable[[str], None]):
    with ui.button(text, icon='add').props('flat no-caps dense') \
            .classes('rp-add'):
        with ui.menu().props('auto-close'):
            for key, words in options.items():
                ui.menu_item(words, on_click=lambda k=key: on_pick(k)) \
                    .style('min-height: 40px;')


def _condition(state: Dict, report: Report, at: int, rule: Narrow):
    with ui.element('span').classes('rp-cond'):
        ui.html(_bolded(wording.a_rule(rule)), tag='span')
        ui.button(icon='close',
                  on_click=lambda: _unfilter(state, report, at)) \
            .props(f'flat round dense size=sm '
                   f'aria-label="Remove condition: '
                   f'{escape(wording.a_rule(rule))}"') \
            .style('color: var(--text-muted);')


def _bolded(clause: str) -> str:
    """'the status is Confirmed' with the value picked out."""
    head, cut, tail = clause.rpartition(' is ')
    if not cut:
        return escape(clause)
    return f'{escape(head)} is <b>{escape(tail)}</b>'


# ---------------------------------------------------------- the spreadsheet

def _draw_sheet(state: Dict, report: Report):
    first = (state['made'] or {}).get('first')
    with ui.element('div').classes('panel w-full rp-gap'):
        with ui.element('div').classes('ndt-panel-head'):
            ui.html('<span class="ndt-panel-name">The spreadsheet</span>')
            ui.html(f'<span class="ndt-panel-note">{len(report.columns)} '
                    f'column{"" if len(report.columns) == 1 else "s"}'
                    f'</span>')
            ui.element('div').style('flex: 1;')
            ui.html('<span class="ndt-panel-note">Click a header to move or '
                    'remove it. + adds one.</span>')

        with ui.element('div').classes('rp-sheet-wrap'):
            with ui.element('table').classes('rp-sheet'):
                with ui.element('thead'):
                    with ui.element('tr'):
                        for key in report.columns:
                            _header(state, report, key)
                        with ui.element('th').classes('rp-th-add'):
                            _add_column(state, report)
                with ui.element('tbody'):
                    if not report.columns:
                        with ui.element('tr'):
                            with ui.element('td').classes('rp-ghost'):
                                ui.html('Add a column with + to start.',
                                        tag='span')
                            ui.element('td').classes('rp-empty-cell')
                    elif first:
                        _real_rows(report, first)
                    else:
                        _ghost_row(report)

        names = _rig_names(state)
        with ui.element('div').classes('rp-book'):
            ui.html('<span class="rp-book-label">The file holds</span>',
                    tag='span')
            for at, tab in enumerate(workbook_sheets(names)):
                ui.html(f'<span class="rp-book-tab{" first" if at == 0 else ""}'
                        f'">{escape(tab)}</span>', tag='span')


def _header(state: Dict, report: Report, key: str):
    found = FIELDS.get(key)
    title = found.title if found else key
    costly = ' costly' if found and found.costly else ''
    at = report.columns.index(key)
    last = len(report.columns) - 1
    with ui.element('th'):
        with ui.button(title).props(
                f'flat no-caps icon-right=expand_more '
                f'aria-label="Column options: {escape(title)}"') \
                .classes(f'rp-th{costly}'):
            if found and found.costly:
                ui.tooltip('One read from Merit per record')
            with ui.menu().props('auto-close'):
                left = ui.menu_item(
                    'Move left',
                    on_click=lambda: _move(state, report, key, -1))
                right = ui.menu_item(
                    'Move right',
                    on_click=lambda: _move(state, report, key, 1))
                if at == 0:
                    left.props('disable')
                if at == last:
                    right.props('disable')
                ui.separator()
                ui.menu_item('Remove column',
                             on_click=lambda: _uncolumn(state, report, key))


def _add_column(state: Dict, report: Report):
    offered = [(k, f) for k, f in _offered(report) if k not in report.columns]
    with ui.button(icon='add').props('flat aria-label="Add a column"') \
            .classes('rp-th-plus'):
        with ui.menu().props('max-height=440px'):
            if not offered:
                ui.html('<div class="rp-menu-none">Every column this report '
                        'can show is already in it.</div>')
            for heading, prefix in GROUPS:
                theirs = [(k, f) for k, f in offered if k.startswith(prefix)]
                if not theirs:
                    continue
                ui.html(f'<div class="rp-menu-group">{escape(heading)}</div>')
                for key, found in theirs:
                    with ui.menu_item(
                            on_click=lambda k=key: _column(state, report, k)) \
                            .classes('rp-menu-field'):
                        ui.html(escape(found.title), tag='span')
                        if found.costly:
                            ui.html('<span class="rp-menu-cost">1 read each'
                                    '</span>', tag='span')


def _ghost_row(report: Report):
    """Before a run: what each column will hold."""
    with ui.element('tr'):
        for key in report.columns:
            with ui.element('td').classes('rp-ghost'):
                ui.html(escape(where_from(report, key)), tag='span')
        ui.element('td').classes('rp-empty-cell')


def _real_rows(report: Report, rows: Sequence[Dict]):
    """After a run: the first rows of the real answer."""
    titles = reporting.titles(report, FIELDS)
    for row in rows:
        with ui.element('tr'):
            for title in titles:
                value = row.get(title)
                number = isinstance(value, (int, float)) \
                    and not isinstance(value, bool)
                with ui.element('td').classes('rp-num' if number else ''):
                    ui.html(escape(said(value)), tag='span')
            ui.element('td').classes('rp-empty-cell')


def _offered(report: Report):
    """
    Which fields this report can reach.

    A column off the attached record where nothing is attached would come
    out empty on every row, so it is not offered rather than offered and
    quietly blank. The same holds a level down for a split.
    """
    out = []
    attached_from = report.attach.source if report.attach else ''
    for key, found in FIELDS.items():
        if found.of == 'attached':
            if not report.attach:
                continue
            if found.source and found.source != attached_from:
                continue
        if found.of == 'part':
            if not report.expand:
                continue
            if found.source and found.source != _split_source(report):
                continue
        if found.of == 'spine' and not _fits_spine(key, report.spine):
            continue
        if key.startswith('match.') and not report.attach:
            continue
        out.append((key, found))
    return out


def _split_source(report: Report) -> str:
    """`anomalies` and `recorded_anomalies` are both lines."""
    over = report.expand.over if report.expand else ''
    return over.replace('recorded_', '')


def _fits_spine(key: str, spine: str) -> bool:
    riser_only = ('joint_number', 'serial_number', 'site_name', 'account',
                  'has_buoyancy', 'length', 'nominal_diameter', 'material',
                  'manufacturer', 'model', 'exterior_coating',
                  'interior_coating')
    name = key.split('.', 1)[1]
    if key.startswith('match.'):
        return True
    if spine == 'risers':
        return name in riser_only or name == 'status'
    return name not in riser_only


# ------------------------------------------------------------------ the run

def _draw_run(state: Dict, report: Report):
    with ui.element('div').classes('panel w-full'):
        with ui.element('div').classes('ndt-panel-head'):
            ui.html('<span class="ndt-panel-name">Rigs</span>')
            ui.html(f'<span class="ndt-panel-note">'
                    f'{len(state["sites"])} chosen</span>')
        with ui.element('div').classes('rp-rigs'):
            state['picker'] = sitepicker.Picker(
                roster=sites.options(), chosen=list(state['sites']),
                on_change=lambda chosen: _resite(state, chosen),
                add_label='Add a rig',
                empty_words='No rig chosen. Nothing can be read.')
            state['picker'].draw()

        with ui.element('div').classes('rp-run'):
            if state['busy']:
                _busy_line(state['busy'])
            elif state['made']:
                _done_line(state)
            else:
                _cost_line(state, report)
                ui.button('Run report', icon='play_arrow',
                          on_click=lambda: _run(state, report)) \
                    .props('unelevated no-caps') \
                    .style(f'background: {ACCENT}; min-height: 44px; '
                           f'padding: 0 22px; border-radius: 10px;') \
                    .set_enabled(bool(state['sites'] and report.columns))


def _cost_line(state: Dict, report: Report):
    costly = reporting.costs(report, FIELDS)
    with ui.element('div').classes(f'rp-cost{" heavy" if costly else ""}'):
        ui.icon('bolt' if costly else 'schedule').classes('text-sm')
        if state['sites']:
            ui.label(gather.estimate(report, FIELDS, rigs=len(state['sites'])))
        else:
            ui.label('Choose a rig to see what this will ask Merit for')


def _busy_line(what: str):
    with ui.row().classes('items-center gap-3 no-wrap'):
        ui.spinner(size='sm').style(f'color: {ACCENT};')
        ui.label(what).style('font-size: .84rem; color: var(--text-muted);')


def _done_line(state: Dict):
    made = state['made']
    many = made['rows']
    with ui.element('div').classes('rp-done'):
        ui.icon('task_alt').style('color: var(--positive);')
        with ui.column().classes('gap-0'):
            ui.html(f'<span class="rp-done-what">{many} row'
                    f'{"" if many == 1 else "s"}</span>')
            ui.html(f'<span class="rp-done-note">{escape(made["name"])}'
                    f'</span>')
        ui.element('div').style('flex: 1;')
        ui.button('Download', icon='download',
                  on_click=lambda: ui.download(made['blob'], made['name'])) \
            .props('unelevated no-caps') \
            .style(f'background: {ACCENT}; min-height: 44px;')
        ui.button('Run again', icon='refresh',
                  on_click=lambda: _again(state)) \
            .props('flat no-caps').style(f'color: {ACCENT}; min-height: 44px;')


def _rig_names(state: Dict) -> List[str]:
    roster = sites.options()
    return [roster.get(site, site) for site in state['sites']]


# --------------------------------------------------------------- the edits

def _rename(state: Dict, report: Report, wanted: str):
    wanted = (wanted or '').strip()
    if not wanted or wanted == report.name:
        return
    _replace(state, report, replace(report, name=wanted), forget=report.name)


def _respine(state: Dict, report: Report, spine: str):
    if spine == report.spine:
        return
    # The attached collection, the split and the columns belong to the old
    # spine, so they go. Keeping them would leave columns that never fill.
    _replace(state, report,
             replace(report, spine=spine, attach=None, expand=None, where=(),
                     columns=tuple(k for k in report.columns
                                   if k.startswith('match.'))))


def _reattach(state: Dict, report: Report, source: Optional[str] = None,
              reduce: Optional[str] = None):
    now = report.attach
    source = (now.source if now else '') if source is None else source
    reduce = (now.reduce if now else 'latest') if reduce is None else reduce
    unattached = tuple(k for k in report.columns
                       if not k.startswith(('attached.', 'part.', 'match.')))
    if not source:
        _replace(state, report,
                 replace(report, attach=None, expand=None, columns=unattached))
        return
    on, by = JOINS.get(source, ('riser_id', ''))
    same = now is not None and now.source == source
    _replace(state, report,
             replace(report,
                     attach=Attach(source, on=on,
                                   where=now.where if same else (),
                                   reduce=reduce, by=by),
                     expand=report.expand if same else None,
                     columns=report.columns if same else unattached))


def _resplit(state: Dict, report: Report, over: str):
    if not over:
        _replace(state, report,
                 replace(report, expand=None,
                         columns=tuple(k for k in report.columns
                                       if not k.startswith('part.'))))
        return
    _replace(state, report,
             replace(report,
                     expand=Expand(over=over,
                                   where=(Narrow('remaining_life',
                                                 present=True),),
                                   order=saved.MAJOR_LINES,
                                   order_on='part')))


def _column(state: Dict, report: Report, key: str):
    if key in report.columns:
        return
    _replace(state, report, replace(report, columns=report.columns + (key,)))


def _uncolumn(state: Dict, report: Report, key: str):
    _replace(state, report,
             replace(report,
                     columns=tuple(k for k in report.columns if k != key)))


def _move(state: Dict, report: Report, key: str, step: int):
    _replace(state, report,
             replace(report, columns=moved(report.columns, key, step)))


def _unfilter(state: Dict, report: Report, at: int):
    attach = report.attach
    kept = tuple(r for i, r in enumerate(attach.where) if i != at)
    _replace(state, report, replace(report, attach=replace(attach, where=kept)))


def _replace(state: Dict, old: Report, made: Report, forget: str = ''):
    """Swap a report for a changed one, keep it, and redraw."""
    state['reports'] = [made if r.name == old.name else r
                        for r in state['reports']]
    state['chosen'] = made
    state['made'] = None
    try:
        if forget and forget != made.name:
            saved.drop(forget)
        saved.keep(made)
    except Exception as exc:
        logger.error(f'could not save report: {exc}')
        ui.notify('That change could not be saved', type='negative')
    _draw_shelf(state)
    _draw_bench(state)


def _forget(state: Dict, report: Report):
    saved.drop(report.name)
    state['reports'] = saved.mine()
    state['chosen'] = state['reports'][0] if state['reports'] else None
    state['made'] = None
    _draw_shelf(state)
    _draw_bench(state)


def _resite(state: Dict, chosen: List[str]):
    state['sites'] = list(chosen)
    state['made'] = None
    _draw_bench(state)


def _again(state: Dict):
    state['made'] = None
    _draw_bench(state)


# -------------------------------------------------------------- the filters

def _filter_dialog(state: Dict, report: Report):
    """One condition, asked in the words the sentence will read it back in."""
    previous = state.pop('_filter_dialog', None)
    if previous is not None:
        try:
            previous.delete()
        except Exception:
            pass

    source = report.attach.source
    offered = {k.split('.', 1)[1]: v.title for k, v in FIELDS.items()
               if v.of == 'attached' and v.source in ('', source)}
    with ui.dialog() as dialog, ui.card().style('min-width: 420px;'):
        ui.label('Only where').classes('ndt-dlg-title')
        field = ui.select(options=offered, value=next(iter(offered), ''),
                          label='This') \
            .props('outlined dense options-dense').classes('w-full')
        kind = ui.select(options={'equals': 'is', 'year': 'is in the year',
                                  'this_year': 'is this year',
                                  'present': 'has a value'},
                         value='equals', label='Is') \
            .props('outlined dense options-dense').classes('w-full')
        value = ui.input(label='Value').props('outlined dense').classes('w-full')
        hint('A text value is matched whatever its case, because Merit '
             'writes Major in one place and major in another.')
        with ui.row().classes('w-full justify-end gap-2'):
            ui.button('Cancel', on_click=dialog.close) \
                .props('flat no-caps')
            ui.button('Add', on_click=lambda: _add_filter(
                state, report, dialog, field.value, kind.value, value.value)) \
                .props('unelevated no-caps').style(f'background: {ACCENT};')
    state['_filter_dialog'] = dialog
    dialog.open()


def _add_filter(state: Dict, report: Report, dialog, field: str, kind: str,
                raw: str):
    try:
        if kind == 'equals':
            rule = Narrow(field, equals=(raw or '').strip())
        elif kind == 'year':
            rule = Narrow(field, year=int(raw))
        elif kind == 'this_year':
            rule = Narrow(field, year=saved.THIS_YEAR)
        else:
            rule = Narrow(field, present=True)
    except (TypeError, ValueError):
        ui.notify('That year does not read as a number', type='warning')
        return
    dialog.close()
    attach = report.attach
    _replace(state, report,
             replace(report, attach=replace(attach,
                                            where=attach.where + (rule,))))


# ------------------------------------------------------------- running it

def _run(state: Dict, report: Report):
    if not state['sites']:
        ui.notify('Choose a rig first', type='warning')
        return
    if not report.columns:
        ui.notify('Choose at least one column', type='warning')
        return
    state['busy'] = 'Reading from Merit'
    state['made'] = None
    _draw_bench(state)
    asyncio.create_task(_go(state, report, session.get_auth(),
                            list(state['sites'])))


async def _go(state: Dict, report: Report, auth, site_ids: List[str]):
    job = job_manager.create_job(f'{report.name}', owner=state['owner'],
                                 kind=KIND)
    running = saved.for_running(report, datetime.now().year)

    def work(current_job, *_):
        api = MeritAPIClient(auth)

        def told(what, at, total):
            current_job.progress.update(at, max(total, 1), what)
            state['busy'] = (f'{what} ({at} of {total})' if total > 1
                             else what)

        spine, attached = gather.read(api, running, site_ids, told=told)
        rows = reporting.build(running, spine, attached)
        gather.deepen(api, running, rows, FIELDS, told=told)
        made = reporting.cells(running, rows, FIELDS)
        heads = reporting.titles(running, FIELDS)
        blob = sheet.write(
            running.name, heads, made,
            repeated=_repeated(running, heads),
            flag_on=_flag_on(running, heads))
        return {'name': sheet.filename(running.name), 'blob': blob,
                'rows': len(made), 'first': made[:PREVIEW_ROWS]}

    try:
        await job_manager.submit_job(job, work)
    except Exception as exc:
        logger.error(f'report {report.name!r} failed: {exc}')
        state['busy'] = None
        ui.notify(f'That report failed: {exc}', type='negative')
        _draw_bench(state)


def _repeated(report: Report, heads: List[str]) -> tuple:
    """
    Which columns do not change down a block, so they can be merged.

    Only where the report splits a row: with nothing to split there are no
    blocks, and merging a column that happens to repeat would run two
    separate entries together.
    """
    if not report.expand:
        return ()
    return tuple(h for h in ('Joint Number', 'Assessed Date',
                             'Inspection Date') if h in heads)


def _flag_on(report: Report, heads: List[str]) -> str:
    return 'Joint Number' if 'Joint Number' in heads else ''


# ------------------------------------------------------------- the follower

def _tick(state: Dict):
    jobs = job_manager.get_jobs_for(state['owner'], kind=KIND)
    mark = (state.get('busy'),
            tuple((j.id, j.status, j.progress.current) for j in jobs))
    if mark == state.get('_seen'):
        return
    state['_seen'] = mark

    running = [j for j in jobs
               if j.status in (JobStatus.QUEUED, JobStatus.RUNNING)]
    if running:
        _draw_bench(state)
        return
    if not state['busy']:
        return

    state['busy'] = None
    latest = jobs[0] if jobs else None
    if latest and latest.status == JobStatus.FAILED:
        ui.notify(latest.error or 'That report failed', type='negative')
    elif latest and isinstance(latest.result, dict):
        state['made'] = latest.result
    _draw_bench(state)


# ------------------------------------------------------------------ bits

def _alive(element) -> bool:
    return element is not None and getattr(element, 'client', None) is not None
