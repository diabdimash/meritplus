"""
Disposition Report: choose what to include, generate, read what came back.

The page is a settings sheet and a results column. Two decisions shape it.

**The form is a sheet, not a stack.** Every control had its own floating label
and its own full width box, so eight settings filled a column taller than the
screen and each one looked like the most important thing on the page. Labels now
sit in their own column and the controls are as small as they can be and still
be hit, so the whole definition of a report is readable at a glance.

**The results column earns its width.** A finished report used to be a filename
and a download button, which is why it looked oversized. It now carries what the
document contains: how many joints came back at each condition grade, how the
inspections split by type, what Merit holds as each riser's status. That is the
first thing anyone asks of a disposition report, and it was being computed and
then discarded.

Two report formats share the form. Transocean filters risers by joint condition
and can embed inspection photographs; HMH lists every riser and uses the
condition only to decide which notes appear. Controls that apply to one format
only are shown for that format rather than shown and quietly ignored.
"""

import asyncio
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from nicegui import ui

from core import session, sites
from core.job_manager import job_manager, JobStatus
from core.logger import logger
from domain import catalog
from features.disposition.cvd import DispositionModule
from features.disposition.hmh import HMHDispositionModule
from features.disposition.request import ReportRequest
from ui.layout import app_shell, panel, require_sign_in, status

#: This tool's accent, matching its card and sidebar entry.
ACCENT = '#2c5f8a'

#: Format names as they appear on the toggle. CVD is a rig code (Deepwater
#: Corcovado) rather than a format name, so this one is named for the customer
#: whose layout it is.
HMH, TRANSOCEAN = 'HMH', 'Transocean'

#: Inspection types, as this app writes them. Merit spells them MAJOR, ANNUAL
#: and ADHOC, and the report modules match on the same three words.
TYPES = ('Ad hoc', 'Annual', 'Major')


def _build_modules():
    """
    Bind the report modules to the calling browser's Merit session.

    Each holds a MeritAPIClient built from an AuthManager, so they are
    per session; as globals they belonged to whoever signed in last.
    """
    user = session.current()
    user.disposition_module = DispositionModule(user.auth)
    user.hmh_module = HMHDispositionModule(user.auth)
    logger.info(f"Report modules bound to session {user.id[:8]}")


def create_disposition_page():
    """Compose the page."""
    if not require_sign_in():
        return

    app_shell('Disposition Report',
              'Generate riser disposition reports from Merit inspections')

    # Signing in happens on /login, so the page binds its own dependencies on
    # arrival rather than waiting for a callback that fires on another screen.
    user = session.current()
    if not user.disposition_module or not user.hmh_module:
        _build_modules()

    with ui.row().classes('w-full gap-5 items-start no-wrap'):
        # The form is a fixed column: it holds a known set of controls and
        # gains nothing from being wider. The results grow instead, because
        # what they hold varies with the report.
        with ui.column().classes('gap-4').style('width: 452px; flex-shrink: 0;'):
            form = _report_form()
        with ui.column().classes('gap-4') \
                .style('flex: 1; min-width: 400px; max-width: 820px;'):
            results = _results_panel(user.id)

    form['generate'].on('click', lambda: _generate(form, results))

    # Redraw when something has actually changed, rather than on a schedule.
    # The previous version polled only while a job was RUNNING, so the moment
    # one finished the polling stopped and the completed report, its figures
    # and its download button never appeared until the page was reloaded.
    ui.timer(1.0, lambda: _refresh(results))
    _render_results(results)


# ---------------------------------------------------------------- the form

def _report_form() -> dict:
    """Every control the report needs, returned by name."""
    controls = {}

    with panel('New report'):
        with ui.column().classes('w-full gap-0'):
            with _group():
                controls.update(_format_row())
                controls.update(_sites_row())
                controls.update(_period_row())
            with _group():
                controls.update(_types_row())
                controls.update(_confirmed_row())
            with _group():
                controls.update(_condition_rows(controls['format']))
                controls.update(_options_row(controls['format']))

    controls['status'] = ui.element('div').classes('status status-neutral')
    controls['generate'] = ui.button('Generate report', icon='play_arrow') \
        .props('unelevated no-caps').classes('w-full') \
        .style(f'background: {ACCENT}; height: 38px;')
    return controls


@contextmanager
def _group():
    """A band of related rows, ruled off from the band before it."""
    with ui.element('div').classes('form-group w-full'):
        yield


@contextmanager
def _row(label: str):
    """One setting: its name on the left, its control and any hint on the right."""
    with ui.element('div').classes('form-row w-full') as row:
        ui.label(label).classes('form-label')
        with ui.column().classes('gap-1 w-full min-w-0'):
            yield row


def _hint(text: str = ''):
    return ui.label(text).classes('form-hint')


def _format_row() -> dict:
    with _row('Format'):
        fmt = ui.toggle([HMH, TRANSOCEAN], value=HMH) \
            .props('no-caps dense unelevated').style('align-self: flex-start;')
        note = _hint()

        def describe():
            note.text = (
                'Every riser listed; condition decides which notes appear.'
                if fmt.value == HMH else
                'Filtered by joint condition. Photographs can be embedded.'
            )
        describe()
        fmt.on('update:model-value', lambda: describe())
    return {'format': fmt}


def _sites_row() -> dict:
    with _row('Sites'):
        with ui.row().classes('w-full items-center gap-1 no-wrap'):
            select = ui.select(options=sites.options(), multiple=True,
                               with_input=True) \
                .props('outlined dense use-chips use-input hide-bottom-space') \
                .classes('flex-1 min-w-0')
            refresh = ui.button(icon='refresh').props('flat dense size=sm') \
                .tooltip('Reload the site list from Merit')
        refresh.on('click', lambda: sites.refresh_into(select, session.get_auth()))
    return {'sites': select}


def _period_row() -> dict:
    """
    The inspection date range, with the three spans anyone actually asks for.

    Typing two dates to mean "this year" is work the page can do.
    """
    with _row('Period'):
        with ui.row().classes('w-full items-center gap-2 no-wrap'):
            start = _date_input()
            ui.label('to').classes('form-hint')
            end = _date_input()
        with ui.row().classes('items-center gap-1 no-wrap'):
            for label, years in (('This year', 0), ('12 months', 1),
                                 ('5 years', 5)):
                ui.button(label,
                          on_click=lambda y=years: _set_period(start, end, y)) \
                    .props('flat dense no-caps size=sm') \
                    .style('color: var(--text-faint); padding: 0 6px;')

    _set_period(start, end, 0)
    return {'start': start, 'end': end}


def _set_period(start, end, years: int):
    """Fill the range. Zero years means the current year so far."""
    today = datetime.now()
    first = (today.replace(month=1, day=1) if years == 0
             else today.replace(year=today.year - years))
    start.value = first.strftime('%Y-%m-%d')
    end.value = today.strftime('%Y-%m-%d')


def _date_input():
    """A short text field with a calendar in its append slot."""
    field = ui.input().props('outlined dense hide-bottom-space') \
        .classes('flex-1 min-w-0')
    with field:
        with ui.menu().props('no-parent-event') as menu:
            ui.date().bind_value(field)
        with field.add_slot('append'):
            ui.icon('event').classes('cursor-pointer text-sm') \
                .style('color: var(--text-faint);').on('click', menu.open)
    return field


def _types_row() -> dict:
    """
    Inspection types as chips rather than checkboxes.

    Three checkboxes in a row read as three unrelated questions. A chip is
    either lit or it is not, and the set of lit ones is the answer.
    """
    with _row('Types'):
        with ui.row().classes('items-center gap-2 no-wrap'):
            chips = {
                name: ui.chip(name, selectable=True, selected=True)
                        .props('outline dense square')
                for name in TYPES
            }
    return {'types': chips}


def _confirmed_row() -> dict:
    with _row('Status'):
        confirmed = ui.switch('Confirmed only', value=True).props('dense') \
            .style('font-size: 0.82rem;')
        _hint('Drafts, pending and rejected inspections are left out.')
    return {'confirmed': confirmed}


def _condition_rows(fmt) -> dict:
    """
    The two condition thresholds, as grades rather than sentences.

    A dropdown of six long sentences hid the only thing being chosen, which is a
    number from one to five. The grade is now picked directly and Merit's own
    wording for it is shown underneath, so the control stays compact without the
    page inventing vocabulary: it once offered "2 - Good+" for a grade Merit
    defines as slight damage, on a tool that decides whether a riser may run.
    """
    grades = {grade: str(grade) for grade in range(1, 6)}

    with _row('Joints') as joint_row:
        joint = ui.toggle(grades, value=1).props('no-caps dense unelevated') \
            .style('align-self: flex-start;')
        joint_note = _hint()

    with _row('Notes'):
        notes = ui.toggle(grades, value=1).props('no-caps dense unelevated') \
            .style('align-self: flex-start;')
        notes_note = _hint()

    def describe():
        joint_note.text = _grade_wording('Joints graded', joint.value)
        notes_note.text = _grade_wording('Notes from grade', notes.value)
    describe()
    joint.on('update:model-value', lambda: describe())
    notes.on('update:model-value', lambda: describe())

    def apply_format():
        # HMH lists every riser, so a joint threshold would be ignored.
        joint_row.visible = fmt.value != HMH
    apply_format()
    fmt.on('update:model-value', lambda: apply_format())

    return {'joint': joint, 'notes': notes}


def _grade_wording(prefix: str, grade) -> str:
    meaning = catalog.condition_summary(grade)
    return (f'{prefix} {grade} and above. {meaning}.' if meaning
            else f'{prefix} {grade} and above.')


def _options_row(fmt) -> dict:
    with _row('Options'):
        # Only HMH keeps the latest inspection per riser; only Transocean
        # embeds images. Both used to be offered for either format and silently
        # ignored by one.
        latest = ui.checkbox('Latest inspection per riser only', value=False) \
            .props('dense').style('font-size: 0.82rem;')
        images = ui.checkbox('Include inspection photographs', value=False) \
            .props('dense').style('font-size: 0.82rem;')

    def apply_format():
        is_hmh = fmt.value == HMH
        latest.visible = is_hmh
        images.visible = not is_hmh
    apply_format()
    fmt.on('update:model-value', lambda: apply_format())
    return {'latest': latest, 'images': images}


# ------------------------------------------------------------- the results

def _results_panel(owner: str) -> dict:
    """
    The reports column.

    Holds the owning session id rather than resolving it per redraw: the redraw
    runs on a timer, and a background redraw should not depend on request state.
    """
    with ui.element('div').classes('panel w-full'):
        with ui.row().classes('w-full items-center justify-between no-wrap') \
                .style('padding: 11px 18px; border-bottom: 1px solid var(--border);'):
            ui.label('Reports').classes('panel-header') \
                .style('padding: 0; border: none;')
            refresh = ui.button(icon='refresh').props('flat dense size=sm') \
                .tooltip('Refresh')
        body = ui.column().classes('w-full gap-0')

    handles = {'body': body, 'owner': owner, 'signature': None}
    refresh.on('click', lambda: _render_results(handles))
    return handles


def _jobs(results: dict) -> list:
    jobs = job_manager.get_jobs_for(results.get('owner'))
    order = {JobStatus.RUNNING: 0, JobStatus.QUEUED: 1,
             JobStatus.COMPLETED: 2, JobStatus.FAILED: 3}
    jobs.sort(key=lambda j: (order.get(j.status, 9), -j.created_at.timestamp()))
    return jobs


def _signature(jobs) -> tuple:
    """What the rendered list depends on. Redraw only when this changes."""
    return tuple((job.id, job.status, job.progress.current,
                  job.progress.message, bool(job.result)) for job in jobs)


def _refresh(results: dict):
    if _signature(_jobs(results)) != results.get('signature'):
        _render_results(results)


def _render_results(results: dict):
    body = results['body']
    jobs = _jobs(results)
    results['signature'] = _signature(jobs)
    body.clear()

    if not jobs:
        with body:
            with ui.row().classes('w-full items-center gap-2 no-wrap') \
                    .style('padding: 15px 18px;'):
                ui.icon('description').classes('text-base') \
                    .style('color: var(--text-faint);')
                ui.label('Reports you generate will appear here') \
                    .style('font-size: 0.82rem; color: var(--text-muted);')
        return

    opened = next((job.id for job in jobs
                   if job.status == JobStatus.COMPLETED), None)
    with body:
        for index, job in enumerate(jobs):
            _job_entry(job, first=index == 0, opened=job.id == opened)


def _job_entry(job, first: bool, opened: bool = True):
    """One report: what it is, how it is doing, what it found, how to get it."""
    if not first:
        ui.element('div').style('width: 100%; border-top: 1px solid var(--border);')

    with ui.column().classes('w-full gap-0').style('padding: 13px 18px 16px;'):
        with ui.row().classes('w-full items-center gap-3 no-wrap'):
            icon, colour = {
                JobStatus.RUNNING: ('sync', ACCENT),
                JobStatus.QUEUED: ('schedule', 'var(--text-faint)'),
                JobStatus.COMPLETED: ('check_circle', 'var(--positive)'),
                JobStatus.FAILED: ('cancel', 'var(--critical)'),
            }.get(job.status, ('help_outline', 'var(--text-faint)'))
            ui.icon(icon).classes('text-lg').style(f'color: {colour};')

            with ui.column().classes('gap-0 min-w-0').style('flex: 1;'):
                name = Path(job.result).name if job.result else job.name
                ui.label(name).style(
                    'font-size: 0.85rem; font-weight: 540; overflow: hidden;'
                    'text-overflow: ellipsis; white-space: nowrap;')
                _subtitle(job)

            if job.status == JobStatus.COMPLETED and job.result:
                ui.button('Download', icon='download',
                          on_click=lambda j=job: _download(j)) \
                    .props('flat dense no-caps size=sm').style(f'color: {ACCENT};')

        if job.status == JobStatus.RUNNING:
            ui.linear_progress(value=job.progress.percentage / 100,
                               show_value=False, size='4px') \
                .props('rounded color=primary').classes('mt-3')

        if job.status == JobStatus.COMPLETED:
            _job_figures(job)
            if opened:
                _job_breakdowns(job)


def _subtitle(job):
    """The line under a report's name: where it has got to, or when and how big."""
    muted = 'font-size: 0.76rem; color: var(--text-muted);'
    if job.status in (JobStatus.RUNNING, JobStatus.QUEUED):
        ui.label(job.progress.message or 'Waiting to start').style(muted)
        return
    if job.status == JobStatus.FAILED:
        ui.label(job.error or 'Generation failed').style(
            'font-size: 0.76rem; color: var(--critical);')
        return
    with ui.row().classes('items-baseline gap-3 no-wrap'):
        ui.label(job.created_at.strftime('%d %b %Y at %H:%M')).style(muted)
        size = _file_size(job.result)
        if size:
            ui.label(size).style('font-size: 0.76rem; color: var(--text-faint);')


def _job_figures(job):
    """The headline numbers, on one line."""
    if not job.summary:
        return
    with ui.row().classes('items-baseline gap-x-6 gap-y-1 flex-wrap') \
            .style('padding: 13px 0 0 31px;'):
        for label, value in job.summary.items():
            with ui.row().classes('items-baseline gap-1.5 no-wrap'):
                ui.label(str(value)).style(
                    f'font-size: 0.95rem; font-weight: 620; color: {ACCENT};'
                    'font-variant-numeric: tabular-nums;')
                ui.label(label).style(
                    'font-size: 0.74rem; color: var(--text-muted);')


def _job_breakdowns(job):
    """
    Each distribution as a proportion first and a count second.

    A column of numbers makes the reader do the arithmetic. The bar answers
    "how bad is this batch" before any of the numbers are read, which is the
    question a disposition report exists to answer.
    """
    for name, bands in (job.breakdowns or {}).items():
        bands = [band for band in bands if getattr(band, 'count', 0) > 0]
        if not bands:
            continue
        total = sum(band.count for band in bands)

        with ui.column().classes('w-full gap-1.5').style('padding: 15px 0 0 31px;'):
            with ui.row().classes('w-full items-baseline justify-between no-wrap'):
                ui.label(name).style(
                    'font-size: 0.71rem; font-weight: 600; letter-spacing: 0.04em;'
                    'text-transform: uppercase; color: var(--text-faint);')
                ui.label(str(total)).style(
                    'font-size: 0.72rem; color: var(--text-faint);'
                    'font-variant-numeric: tabular-nums;')

            with ui.element('div').classes('stat-bar'):
                for band in bands:
                    ui.element('div').style(
                        f'width: {band.count / total * 100:.4f}%;'
                        f'background: {band.colour};'
                    ).tooltip(f'{band.label}: {band.count}')

            with ui.element('div').classes('stat-legend'):
                for band in bands:
                    with ui.row().classes('items-center gap-1.5 no-wrap'):
                        ui.element('div').classes('stat-dot') \
                            .style(f'background: {band.colour};')
                        ui.label(band.label).style(
                            'font-size: 0.74rem; color: var(--text-muted);')
                        ui.label(str(band.count)).style(
                            'font-size: 0.74rem; font-weight: 620; color: var(--text);'
                            'font-variant-numeric: tabular-nums;')


def _file_size(path) -> str:
    """Readable size of the generated workbook, if it is still on disk."""
    try:
        size = float(Path(path).stat().st_size)
    except (OSError, TypeError):
        return ''
    if size < 1024:
        return f'{size:.0f} bytes'
    for unit in ('KB', 'MB', 'GB'):
        size /= 1024
        if size < 1024 or unit == 'GB':
            return f'{size:.1f} {unit}'
    return ''


def _download(job):
    """
    Send the workbook to the browser.

    It used to be moved into the *server's* Downloads folder and revealed in
    the server's file manager, which is invisible to anyone using the app from
    another machine.
    """
    path = Path(job.result)
    if not path.exists():
        ui.notify('That report is no longer on disk', type='negative')
        return
    ui.download.file(path, path.name)


# ------------------------------------------------------------- generating

def _generate(form: dict, results: dict):
    """Validate the form, then start a job."""
    user = session.current()
    if not user.disposition_module or not user.hmh_module:
        _build_modules()
        user = session.current()

    if not form['sites'].value:
        status(form['status'], 'Select at least one site', 'caution')
        return

    chosen = {name: bool(chip.selected) for name, chip in form['types'].items()}
    is_hmh = form['format'].value == HMH
    try:
        request = ReportRequest(
            site_ids=list(form['sites'].value),
            start_date=datetime.strptime(form['start'].value, '%Y-%m-%d'),
            end_date=datetime.strptime(form['end'].value, '%Y-%m-%d'),
            min_notes_condition=form['notes'].value,
            # HMH lists every riser, so it applies no joint threshold.
            min_joint_condition=None if is_hmh else form['joint'].value,
            include_adhoc=chosen['Ad hoc'],
            include_annual=chosen['Annual'],
            include_major=chosen['Major'],
            confirmed_only=form['confirmed'].value,
            latest_only=form['latest'].value if is_hmh else False,
            include_images=False if is_hmh else form['images'].value,
        )
    except ValueError as exc:
        status(form['status'], str(exc), 'caution')
        return
    except Exception:
        status(form['status'], 'Enter a valid date range', 'caution')
        return

    report = user.hmh_module if is_hmh else user.disposition_module
    status(form['status'], 'Report started', 'positive')

    asyncio.create_task(_run(
        request=request,
        report=report,
        # Needs the roster, readable only from this request context.
        output_stem=request.output_stem(sites.roster(), report.label),
        owner=user.id,
        results=results,
    ))


async def _run(request, report, output_stem, owner, results):
    """
    Generate in the background.

    Everything is resolved by the caller, which still has a request context:
    this task is detached and the work runs on a thread pool, so neither the
    session nor the roster can be looked up here.
    """
    try:
        job = job_manager.create_job(f'{report.name} Disposition Report', owner=owner)
        logger.info(
            f"Generating {report.name} report for "
            f"{request.start_date:%Y-%m-%d}..{request.end_date:%Y-%m-%d} "
            f"over {len(request.site_ids)} site(s)")
        _render_results(results)
        await job_manager.submit_job(job, report.run, request, output_stem)
    except Exception as exc:
        logger.error(f"Generation error: {exc}")
