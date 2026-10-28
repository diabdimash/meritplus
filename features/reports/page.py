"""
Report Builder: pick a report, pick the rigs, get a spreadsheet.

Two columns. The reports somebody keeps on the left, the one in hand on the
right -- a shelf and a workbench. Most visits are "run the monthly list"
rather than "design something", and a page opening on a blank builder makes
the common case do the rare case's work.

The right-hand side leads with the report read back as a sentence:

    One row per riser, with the latest assessment where the status is
    Confirmed, split by line with a remaining life.

Shown instead as six labelled fields it is a database form, and the usual
end of a database form is somebody filling it in once, getting a wrong
answer, and never opening it again. The sentence is checkable by a person
who has never seen the builder, and it stays on screen while they change
it: every control sits inside the phrase it edits.

What this page does not do is decide anything about reports. The shape of
one is domain/reporting.py, the fields are domain/report_fields.py, the
reading is gather.py and the workbook is sheet.py. This asks and draws.
"""

import asyncio
from datetime import datetime
from typing import Dict, List, Optional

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
from ui.controls import hint, section
from ui.layout import app_shell, panel, require_sign_in

KIND = 'report'
ACCENT = '#2F4A7C'

#: The field groups the chooser shows, in the order it shows them. A flat
#: list of sixty is a list nobody reads to the end.
GROUPS = (
    ('The riser', 'spine.'),
    ('What is attached', 'attached.'),
    ('What it was split by', 'part.'),
    ('About the match', 'match.'),
)

#: What a spine may attach, said the way the dropdown says it.
ATTACHABLE = {
    'risers': {'': 'nothing', 'assessments': 'assessments',
               'inspections': 'inspections'},
    'assessments': {'': 'nothing'},
    'inspections': {'': 'nothing'},
    'operations': {'': 'nothing'},
}

REDUCES = {'latest': 'the latest', 'first': 'the first', 'all': 'every',
           'exists': 'whether there is any', 'count': 'how many'}

SPLITS = {'': 'not split', 'anomalies': 'each line',
          'recorded_anomalies': 'each line with an anomaly'}

#: What each collection joins on, and the date it is newest by.
JOINS = {'assessments': ('riser_id', 'assessed_date'),
         'inspections': ('riser.id', 'date')}


def create_reports_page():
    """Compose the page."""
    if not require_sign_in():
        return

    app_shell('Report Builder',
              'Any report, as a spreadsheet, from what Merit holds')
    ui.add_head_html('<style>' + blocks.CSS + sitepicker.CSS + look.CSS
                     + '</style>')
    ui.add_body_html(sitepicker.JS)

    state: Dict = {
        'reports': saved.mine(),
        'chosen': None,          # the report in hand
        'sites': [],
        'busy': None,
        'made': None,            # (filename, bytes, rows)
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
            ui.html('<span class="ndt-panel-name">Reports</span>')
        with ui.element('div').classes('rp-shelf'):
            for report in state['reports']:
                _shelf_card(state, report)
            ui.button('New report', icon='add',
                      on_click=lambda: _new(state)) \
                .props('flat dense no-caps align=left') \
                .classes('w-full').style(f'color: {ACCENT}; margin-top: 4px;')


def _shelf_card(state: Dict, report: Report):
    on = state['chosen'] is not None and state['chosen'].name == report.name
    with ui.element('button').classes(f'rp-card{" on" if on else ""}') \
            .on('click', lambda r=report: _choose(state, r)):
        with ui.row().classes('items-center gap-0 no-wrap w-full'):
            ui.html(f'<span class="rp-card-name">{_safe(report.name)}</span>')
            if saved.is_built_in(report.name):
                ui.html('<span class="rp-card-tag">built in</span>')
        ui.html(f'<span class="rp-card-note">{_safe(wording.summary(report))}'
                f'</span>')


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
        _draw_definition(state, report)
        _draw_columns(state, report)
        _draw_run(state, report)


def _nothing_chosen():
    with ui.element('div').classes('panel w-full'):
        with ui.element('div').classes('rp-empty'):
            ui.html('<div class="rp-empty-head">No report chosen</div>'
                    '<p>Pick one on the left to run it, or start a new one. '
                    'A report is a definition you keep: the same one run next '
                    'month gives the same columns.</p>')


def _draw_definition(state: Dict, report: Report):
    with ui.element('div').classes('panel w-full') \
            .style('margin-bottom: 14px;'):
        with ui.element('div').classes('ndt-panel-head'):
            ui.html('<span class="ndt-panel-name">What it asks for</span>')
            ui.element('div').style('flex: 1;')
            if not saved.is_built_in(report.name):
                ui.button(icon='delete_outline',
                          on_click=lambda: _forget(state, report)) \
                    .props('flat dense size=sm') \
                    .style('color: var(--text-faint);') \
                    .tooltip('Forget this report')

        with ui.element('div').classes('ig-body').style('padding: 12px 16px;'):
            ui.html(f'<div class="rp-says">{_said(report)}</div>')
            _phrase_name(state, report)
            _phrase_spine(state, report)
            _phrase_attach(state, report)
            _phrase_split(state, report)


def _said(report: Report) -> str:
    """The sentence, with the chosen words picked out."""
    words = _safe(wording.sentence(report))
    for strong in sorted(_strongs(report), key=len, reverse=True):
        safe = _safe(strong)
        if safe and safe in words:
            words = words.replace(safe, f'<b>{safe}</b>', 1)
    return words


def _strongs(report: Report) -> List[str]:
    out = [wording.ONE_ROW.get(report.spine, report.spine)]
    if report.attach:
        out.append(wording.REDUCED.get(report.attach.reduce, ''))
        out.append(wording.ATTACHED.get(report.attach.source, ''))
        out += [str(r.equals) for r in report.attach.where
                if r.equals is not None]
    if report.expand:
        out.append(wording.SPLIT.get(report.expand.over, ''))
    return [one for one in out if one]


def _phrase_name(state: Dict, report: Report):
    with ui.element('div').classes('rp-phrase'):
        ui.label('Called')
        box = ui.input(value=report.name).props(
            'outlined dense hide-bottom-space').classes('rp-phrase-wide')
        box.on('blur', lambda: _rename(state, report, box.value))


def _phrase_spine(state: Dict, report: Report):
    with ui.element('div').classes('rp-phrase'):
        ui.label('One row per')
        pick = ui.select(options={k: wording.ONE_ROW.get(k, k)
                                  for k in SPINES},
                         value=report.spine) \
            .props('outlined dense hide-bottom-space options-dense') \
            .classes('rp-phrase-drop')
        pick.on_value_change(lambda e: _respine(state, report, e.value))


def _phrase_attach(state: Dict, report: Report):
    offered = ATTACHABLE.get(report.spine, {'': 'nothing'})
    if len(offered) <= 1:
        return
    attach = report.attach
    with ui.element('div').classes('rp-phrase'):
        ui.label('With')
        how = ui.select(options=REDUCES,
                        value=attach.reduce if attach else 'latest') \
            .props('outlined dense hide-bottom-space options-dense') \
            .classes('rp-phrase-drop')
        what = ui.select(options=offered, value=attach.source if attach else '') \
            .props('outlined dense hide-bottom-space options-dense') \
            .classes('rp-phrase-drop')
        how.on_value_change(
            lambda e: _reattach(state, report, reduce=e.value))
        what.on_value_change(
            lambda e: _reattach(state, report, source=e.value))

    if attach:
        _phrase_filters(state, report)


def _phrase_filters(state: Dict, report: Report):
    attach = report.attach
    for at, rule in enumerate(attach.where):
        with ui.element('div').classes('rp-phrase'):
            ui.label('    where')
            ui.html(f'<span><b>{_safe(wording.a_rule(rule))}</b></span>')
            ui.element('div').style('flex: 1;')
            ui.button(icon='close',
                      on_click=lambda i=at: _unfilter(state, report, i)) \
                .props('flat dense size=xs') \
                .style('color: var(--text-faint);')
    with ui.element('div').classes('rp-phrase'):
        ui.label('    ')
        ui.button('Add a condition', icon='add',
                  on_click=lambda: _filter_dialog(state, report)) \
            .props('flat dense no-caps size=sm').style(f'color: {ACCENT};')


def _phrase_split(state: Dict, report: Report):
    if report.spine not in ('risers', 'assessments'):
        return
    with ui.element('div').classes('rp-phrase'):
        ui.label('Split into')
        pick = ui.select(options=SPLITS,
                         value=report.expand.over if report.expand else '') \
            .props('outlined dense hide-bottom-space options-dense') \
            .classes('rp-phrase-wide')
        pick.on_value_change(lambda e: _resplit(state, report, e.value))
        if report.expand:
            ui.html('<span class="rp-aside">one row per line, with the '
                    'joint repeated down the block</span>')


# ------------------------------------------------------------- the columns

def _draw_columns(state: Dict, report: Report):
    with ui.element('div').classes('panel w-full') \
            .style('margin-bottom: 14px;'):
        with ui.element('div').classes('ndt-panel-head'):
            ui.html('<span class="ndt-panel-name">Columns</span>')
            ui.html(f'<span class="ndt-panel-note">'
                    f'{len(report.columns)} chosen</span>')
        with ui.element('div').style('padding: 10px 16px 14px;'):
            _chosen_columns(state, report)
            _column_chooser(state, report)


def _chosen_columns(state: Dict, report: Report):
    if not report.columns:
        ui.html('<div class="rp-col-none">Nothing chosen yet. A report with '
                'no columns makes an empty spreadsheet.</div>')
        return
    with ui.element('div').classes('rp-cols'):
        for key in report.columns:
            found = FIELDS.get(key)
            title = found.title if found else key
            costly = ' costly' if found and found.costly else ''
            with ui.element('div').classes(f'rp-col{costly}'):
                ui.label(title)
                ui.html('<span class="rp-col-x">&times;</span>') \
                    .on('click', lambda k=key: _uncolumn(state, report, k))


def _column_chooser(state: Dict, report: Report):
    offered = _offered(report)
    for heading, prefix in GROUPS:
        theirs = [(k, f) for k, f in offered if k.startswith(prefix)]
        if not theirs:
            continue
        ui.html(f'<div class="rp-pick-group">{heading}</div>')
        with ui.element('div').classes('rp-pick'):
            for key, found in theirs:
                taken = key in report.columns
                with ui.element('button') \
                        .classes(f'rp-pick-one{" taken" if taken else ""}') \
                        .on('click', lambda k=key: _column(state, report, k)):
                    ui.label(found.title)
                    if found.costly:
                        ui.html('<span class="rp-pick-cost">a read per '
                                'record</span>')


def _offered(report: Report):
    """
    Which fields this report can reach.

    A column off the attached record where nothing is attached would come
    out empty on every row, so it is not offered rather than offered and
    quietly blank.
    """
    out = []
    attached_from = report.attach.source if report.attach else ''
    for key, found in FIELDS.items():
        if found.of == 'attached':
            if not report.attach:
                continue
            # A well's columns on a report attaching inspections would be
            # chosen, come out empty on every row, and read as Merit
            # holding nothing rather than the report asking wrongly.
            if found.source and found.source != attached_from:
                continue
        if found.of == 'part':
            if not report.expand:
                continue
            # Same again a level down: a daily report's readings on a
            # report split by line are columns that cannot fill.
            if found.source and found.source != _split_source(report):
                continue
        if found.of == 'spine' and not _fits_spine(key, report.spine):
            continue
        out.append((key, found))
    return out


def _split_source(report: Report) -> str:
    """
    Which collection a split row comes from.

    `anomalies` and `recorded_anomalies` are both lines, differing only in
    which of them are kept, so they offer the same columns.
    """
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
        with ui.element('div').classes('ig-body'):
            state['picker'] = sitepicker.Picker(
                roster=sites.options(), chosen=list(state['sites']),
                on_change=lambda chosen: _resite(state, chosen),
                add_label='Add a rig',
                empty_words='No rig chosen. Nothing can be read.')
            state['picker'].draw()

        with ui.element('div').style('padding: 4px 16px 14px;'):
            _cost_line(state, report)
            if state['busy']:
                _busy_line(state['busy'])
            elif state['made']:
                _done_line(state)
            else:
                ui.button('Run the report', icon='play_arrow',
                          on_click=lambda: _run(state, report)) \
                    .props('unelevated no-caps') \
                    .style(f'background: {ACCENT}; height: 38px; '
                           f'padding: 0 20px;') \
                    .set_enabled(bool(state['sites'] and report.columns))


def _cost_line(state: Dict, report: Report):
    costly = reporting.costs(report, FIELDS)
    said = gather.estimate(report, FIELDS, rigs=len(state['sites']) or 1)
    with ui.element('div').classes(f'rp-cost{" heavy" if costly else ""}'):
        ui.icon('bolt' if costly else 'schedule').classes('text-sm')
        ui.label(said if state['sites'] else 'Choose a rig to see what this '
                                             'will ask Merit for')


def _busy_line(what: str):
    with ui.row().classes('items-center gap-3 no-wrap'):
        ui.spinner(size='sm').style(f'color: {ACCENT};')
        ui.label(what).style('font-size: .83rem; color: var(--text-muted);')


def _done_line(state: Dict):
    name, blob, many = state['made']
    with ui.element('div').classes('rp-done'):
        ui.icon('task_alt').style('color: var(--positive);')
        with ui.column().classes('gap-0'):
            ui.html(f'<span class="rp-done-what">{many} row'
                    f'{"" if many == 1 else "s"}</span>')
            ui.html(f'<span class="rp-done-note">{_safe(name)}</span>')
        ui.element('div').style('flex: 1;')
        ui.button('Download', icon='download',
                  on_click=lambda: ui.download(blob, name)) \
            .props('unelevated no-caps') \
            .style(f'background: {ACCENT};')
        ui.button('Run again', icon='refresh',
                  on_click=lambda: _again(state)) \
            .props('flat dense no-caps').style(f'color: {ACCENT};')


# --------------------------------------------------------------- the edits

def _rename(state: Dict, report: Report, wanted: str):
    wanted = (wanted or '').strip()
    if not wanted or wanted == report.name:
        return
    _replace(state, report, Report(wanted, report.spine, report.columns,
                                   report.attach, report.expand,
                                   report.where, report.keep_all),
             forget=report.name)


def _respine(state: Dict, report: Report, spine: str):
    if spine == report.spine:
        return
    # The attached collection and the columns belong to the old spine, so
    # they go. Keeping them would leave columns that silently never fill.
    _replace(state, report,
             Report(report.name, spine,
                    tuple(k for k in report.columns if k.startswith('match.')),
                    None, None, (), report.keep_all))


def _reattach(state: Dict, report: Report, source: Optional[str] = None,
              reduce: Optional[str] = None):
    now = report.attach
    source = now.source if source is None else source
    reduce = (now.reduce if now else 'latest') if reduce is None else reduce
    if not source:
        _replace(state, report,
                 Report(report.name, report.spine,
                        tuple(k for k in report.columns
                              if not k.startswith(('attached.', 'part.'))),
                        None, None, report.where, report.keep_all))
        return
    on, by = JOINS.get(source, ('riser_id', ''))
    where = now.where if now and now.source == source else ()
    columns = report.columns if now and now.source == source else tuple(
        k for k in report.columns if not k.startswith(('attached.', 'part.')))
    _replace(state, report,
             Report(report.name, report.spine, columns,
                    Attach(source, on=on, where=where, reduce=reduce, by=by),
                    report.expand if now and now.source == source else None,
                    report.where, report.keep_all))


def _resplit(state: Dict, report: Report, over: str):
    if not over:
        _replace(state, report,
                 Report(report.name, report.spine,
                        tuple(k for k in report.columns
                              if not k.startswith('part.')),
                        report.attach, None, report.where, report.keep_all))
        return
    _replace(state, report,
             Report(report.name, report.spine, report.columns, report.attach,
                    Expand(over=over,
                           where=(Narrow('remaining_life', present=True),),
                           order=saved.MAJOR_LINES, order_on='part'),
                    report.where, report.keep_all))


def _column(state: Dict, report: Report, key: str):
    if key in report.columns:
        return
    _replace(state, report,
             Report(report.name, report.spine, report.columns + (key,),
                    report.attach, report.expand, report.where,
                    report.keep_all))


def _uncolumn(state: Dict, report: Report, key: str):
    _replace(state, report,
             Report(report.name, report.spine,
                    tuple(k for k in report.columns if k != key),
                    report.attach, report.expand, report.where,
                    report.keep_all))


def _unfilter(state: Dict, report: Report, at: int):
    attach = report.attach
    kept = tuple(r for i, r in enumerate(attach.where) if i != at)
    _replace(state, report,
             Report(report.name, report.spine, report.columns,
                    Attach(attach.source, attach.on, attach.to, kept,
                           attach.reduce, attach.by),
                    report.expand, report.where, report.keep_all))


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
               if v.of == 'attached'}
    with ui.dialog() as dialog, ui.card().style('min-width: 420px;'):
        ui.label('Only where').classes('ndt-dlg-title')
        field = ui.select(options=offered, value=next(iter(offered), '')) \
            .props('outlined dense options-dense').classes('w-full')
        kind = ui.select(options={'equals': 'is', 'year': 'is in the year',
                                  'this_year': 'is this year',
                                  'present': 'has a value'},
                         value='equals') \
            .props('outlined dense options-dense').classes('w-full')
        value = ui.input(label='Value').props('outlined dense').classes('w-full')
        hint('A text value is matched whatever its case, because Merit '
             'writes Major in one place and major in another.')
        with ui.row().classes('w-full justify-end gap-2'):
            ui.button('Cancel', on_click=dialog.close) \
                .props('flat dense no-caps')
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
             Report(report.name, report.spine, report.columns,
                    Attach(attach.source, attach.on, attach.to,
                           attach.where + (rule,), attach.reduce, attach.by),
                    report.expand, report.where, report.keep_all))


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
        return sheet.filename(running.name), blob, len(made)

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
    elif latest and isinstance(latest.result, tuple):
        state['made'] = latest.result
    _draw_bench(state)


# ------------------------------------------------------------------ bits

def _alive(element) -> bool:
    return element is not None and getattr(element, 'client', None) is not None


def _safe(text) -> str:
    from html import escape
    return escape(str(text or ''))
