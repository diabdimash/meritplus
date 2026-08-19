"""
Disposition Report: choose what to include, generate, collect the workbook.

The page is a form and a results list. It was one 260 line function mixing
layout, wiring and job handling; it is now composed from small pieces that each
build one section and hand back the controls they own.

Two report formats share the form. CVD filters risers by joint condition and can
embed inspection photographs; HMH lists every riser and uses the condition only
to decide which notes appear. Controls that apply to one format only are shown
for that format rather than shown and quietly ignored.
"""

import asyncio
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
#: Corcovado) rather than a format name, so this one is named for the
#: customer whose layout it is.
HMH, TRANSOCEAN = 'HMH', 'Transocean'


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

    # The form is the work; the results are a short list that rarely holds more
    # than a couple of entries. So the form takes the room and the results get a
    # fixed column, rather than a narrow form beside a mostly empty panel.
    with ui.row().classes('w-full gap-5 items-start no-wrap'):
        # Capped: a column of single fields stretched to 1400px on a wide
        # monitor, which is not a form any more.
        with ui.column().classes('gap-5') \
                .style('flex: 1; min-width: 400px; max-width: 720px;'):
            form = _report_form()
        with ui.column().classes('gap-5') \
                .style('width: 440px; flex-shrink: 0;'):
            results = _results_panel()

    form['generate'].on('click', lambda: _generate(form, results))

    # Poll only while something is running. The old page refreshed every three
    # seconds forever, which redrew an idle list all day.
    ui.timer(2.0, lambda: _refresh_if_busy(results))
    _render_results(results)


# ---------------------------------------------------------------- the form

def _report_form() -> dict:
    """Every control the report needs, returned by name."""
    controls = {}

    with panel('Report'):
        with ui.column().classes('w-full gap-5'):
            controls.update(_format_field())
            controls.update(_site_field())
            controls.update(_date_fields())

    with panel('Filters'):
        with ui.column().classes('w-full gap-5'):
            controls.update(_inspection_filters())
            controls.update(_condition_filters(controls['format']))

    controls['status'] = ui.element('div').classes('status status-neutral')
    controls['generate'] = ui.button('Generate report', icon='play_arrow') \
        .props('unelevated no-caps').classes('w-full') \
        .style(f'background: {ACCENT}; height: 40px;')
    return controls


def _section(label: str):
    """A labelled group inside a panel."""
    ui.label(label).style(
        'font-size: 0.72rem; font-weight: 600; letter-spacing: 0.06em;'
        'text-transform: uppercase; color: var(--text-faint);')


def _format_field() -> dict:
    _section('Format')
    fmt = ui.toggle([HMH, TRANSOCEAN], value=HMH).props('spread no-caps').classes('w-full')
    hint = ui.label().style('font-size: 0.78rem; color: var(--text-muted);')

    def describe():
        hint.text = ('Lists every riser; the condition filter decides which notes appear.'
                     if fmt.value == HMH else
                     'Filters risers by joint condition and can embed inspection photographs.')
    describe()
    fmt.on('update:model-value', lambda: describe())
    return {'format': fmt}


def _site_field() -> dict:
    with ui.row().classes('w-full items-center justify-between no-wrap'):
        _section('Sites')
        refresh = ui.button(icon='refresh').props('flat dense size=sm') \
            .tooltip('Reload the site list from Merit')

    select = ui.select(label='Search and select sites',
                       options=sites.options(), multiple=True, with_input=True) \
        .props('outlined dense use-chips use-input').classes('w-full')

    refresh.on('click', lambda: sites.refresh_into(select, session.get_auth()))
    return {'sites': select}


def _date_fields() -> dict:
    _section('Inspection date range')
    with ui.row().classes('w-full gap-3 no-wrap'):
        start = _date_input('From', datetime.now().replace(month=1, day=1))
        end = _date_input('To', datetime.now())
    return {'start': start, 'end': end}


def _date_input(label: str, default: datetime):
    """A text field with a calendar in its append slot."""
    field = ui.input(label).props('outlined dense').classes('flex-1')
    field.value = default.strftime('%Y-%m-%d')
    with field:
        with ui.menu().props('no-parent-event') as menu:
            ui.date().bind_value(field)
        with field.add_slot('append'):
            ui.icon('event').classes('cursor-pointer').on('click', menu.open)
    return field


def _inspection_filters() -> dict:
    _section('Inspections to include')
    with ui.row().classes('w-full gap-4 flex-wrap'):
        adhoc = ui.checkbox('Ad hoc', value=True).props('dense')
        annual = ui.checkbox('Annual', value=True).props('dense')
        major = ui.checkbox('Major', value=True).props('dense')
    confirmed = ui.checkbox('Confirmed inspections only', value=True).props('dense')
    return {'adhoc': adhoc, 'annual': annual, 'major': major, 'confirmed': confirmed}


def _condition_filters(fmt) -> dict:
    """
    Condition thresholds, plus the controls each format alone supports.

    Wording comes from Merit's catalogue. The page used to label grade 2 as
    "Good+" where Merit defines it as slight damage, which is the wrong thing to
    tell someone deciding whether a riser may keep running.
    """
    grades = catalog.condition_threshold_options()

    _section('Condition')
    joint = ui.select(label='Minimum joint condition', options=grades, value=1) \
        .props('outlined dense').classes('w-full')
    notes = ui.select(label='Minimum condition for notes', options=grades, value=1) \
        .props('outlined dense').classes('w-full')

    # Only HMH keeps the latest inspection per riser; only CVD embeds images.
    # Both used to be offered for either format and silently ignored by one.
    latest = ui.checkbox('Latest inspection per riser only', value=False).props('dense')
    images = ui.checkbox('Include inspection photographs', value=False).props('dense')

    def apply_format():
        is_hmh = fmt.value == HMH
        joint.visible = not is_hmh
        latest.visible = is_hmh
        images.visible = not is_hmh

    apply_format()
    fmt.on('update:model-value', lambda: apply_format())
    return {'joint': joint, 'notes': notes, 'latest': latest, 'images': images}


# ------------------------------------------------------------- the results

def _results_panel() -> dict:
    with ui.element('div').classes('panel w-full'):
        with ui.row().classes('w-full items-center justify-between no-wrap') \
                .style('padding: 12px 18px; border-bottom: 1px solid var(--border);'):
            ui.label('Reports').classes('panel-header') \
                .style('padding: 0; border: none;')
            refresh = ui.button(icon='refresh').props('flat dense size=sm') \
                .tooltip('Refresh')
        body = ui.column().classes('w-full gap-0')

    handles = {'body': body}
    refresh.on('click', lambda: _render_results(handles))
    return handles


def _refresh_if_busy(results: dict):
    """Redraw only while a job of this session's is still running."""
    owner = session.current_id()
    if any(j.status in (JobStatus.QUEUED, JobStatus.RUNNING)
           for j in job_manager.get_jobs_for(owner)):
        _render_results(results)


def _render_results(results: dict):
    body = results['body']
    body.clear()

    try:
        jobs = job_manager.get_jobs_for(session.current_id())
    except session.NoRequestContext:
        jobs = []

    if not jobs:
        with body:
            with ui.row().classes('w-full items-center gap-2 no-wrap') \
                    .style('padding: 16px 18px;'):
                ui.icon('description').classes('text-base') \
                    .style('color: var(--text-faint);')
                ui.label('Reports you generate will appear here') \
                    .style('font-size: 0.82rem; color: var(--text-muted);')
        return

    order = {JobStatus.RUNNING: 0, JobStatus.QUEUED: 1,
             JobStatus.COMPLETED: 2, JobStatus.FAILED: 3}
    jobs.sort(key=lambda j: (order.get(j.status, 9), -j.created_at.timestamp()))

    with body:
        for index, job in enumerate(jobs):
            _job_row(job, first=index == 0)


def _job_row(job, first: bool):
    """One report: what it is, how it is doing, what it found, how to get it."""
    if not first:
        ui.element('div').style(
            'width: 100%; border-top: 1px solid var(--border);')
    with ui.row().classes('w-full items-center gap-3 no-wrap') \
            .style('padding: 14px 18px 10px;'):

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

            if job.status in (JobStatus.RUNNING, JobStatus.QUEUED):
                ui.label(job.progress.message or 'Waiting to start') \
                    .style('font-size: 0.76rem; color: var(--text-muted);')
            elif job.status == JobStatus.FAILED:
                ui.label(job.error or 'Generation failed') \
                    .style('font-size: 0.76rem; color: var(--critical);')
            else:
                ui.label(job.created_at.strftime('%d %b %Y at %H:%M')) \
                    .style('font-size: 0.76rem; color: var(--text-muted);')

        if job.status == JobStatus.RUNNING:
            ui.circular_progress(value=job.progress.percentage / 100, size='24px',
                                 show_value=False).props(f'color=primary')
        elif job.status == JobStatus.COMPLETED and job.result:
            ui.button('Download', icon='download',
                      on_click=lambda j=job: _download(j)) \
                .props('flat dense no-caps size=sm').style(f'color: {ACCENT};')

    if job.status == JobStatus.COMPLETED:
        _job_summary(job)


def _job_summary(job):
    """
    What the report actually returned.

    The modules counted all of this while working and wrote it only to the log,
    so finishing a report told you a file existed but nothing about what went
    into it.
    """
    stats = dict(job.summary)
    size = _file_size(job.result)
    if size:
        stats['File size'] = size
    if not stats:
        return

    with ui.element('div').style(
        # Two columns: max-content sizing collapsed to one, because a stat
        # like "96 Kept latest per riser" is wider than the minimum.
        'padding: 0 18px 14px 49px; display: grid; gap: 7px 18px;'
        'grid-template-columns: repeat(2, minmax(0, 1fr));'
    ):
        for label, value in stats.items():
            with ui.row().classes('items-baseline gap-2 no-wrap'):
                ui.label(str(value)).style(
                    f'font-size: 0.9rem; font-weight: 620; color: {ACCENT};'
                    'font-variant-numeric: tabular-nums;')
                ui.label(label).style(
                    'font-size: 0.75rem; color: var(--text-muted);')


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

    is_hmh = form['format'].value == HMH
    try:
        request = ReportRequest(
            site_ids=list(form['sites'].value),
            start_date=datetime.strptime(form['start'].value, '%Y-%m-%d'),
            end_date=datetime.strptime(form['end'].value, '%Y-%m-%d'),
            min_notes_condition=form['notes'].value,
            # HMH lists every riser, so it applies no joint threshold.
            min_joint_condition=None if is_hmh else form['joint'].value,
            include_adhoc=form['adhoc'].value,
            include_annual=form['annual'].value,
            include_major=form['major'].value,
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
