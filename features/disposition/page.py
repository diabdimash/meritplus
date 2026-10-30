"""
Disposition Report: three questions, a button, and what came back.

The page had no reading order. Two columns competed for attention, eight
settings sat at equal weight with no indication which mattered, and the ones
that decided the most said the least: a row labelled "Joints" beside the digits
one to five means nothing unless you already know the tool.

So the form asks three questions, in the order anyone would ask them, and each
is written as a sentence rather than a labelled box:

1. **Which report.** Two cards, each saying what it does. You choose after
   reading rather than choosing and then reading a hint.
2. **Which inspections.** Sites, dates and types.
3. **How much detail.** "Show notes for damage graded 3 and worse" is one
   sentence with a picker in the middle of it. It replaces a labelled dropdown
   of six of Merit's long condition descriptions, which hid the only thing being
   chosen, and then a terse grade toggle, which hid the meaning. The switches
   that leave things out of the document sit together underneath it.

The two short halves sit side by side on a wide screen, so the card is wide and
shallow instead of narrow and tall, and the results sit underneath at the same
width instead of beside it in a rail that is empty most of the time. Nothing
competes: you read down, you press the button, the answer appears below it.
"""

import asyncio
import calendar
from datetime import datetime
from pathlib import Path

from nicegui import ui

from core import session, sites
from core.job_manager import job_manager, JobStatus
from core.logger import logger
from domain import catalog
from features.disposition import tour
from features.disposition.cvd import DispositionModule
from features.disposition.hmh import HMHDispositionModule
from features.disposition.request import ReportRequest
from ui.controls import (ChoiceCards, Segmented, group as _group,
                         hint as _hint, row as _row, section as _section,
                         step_html as _step_html)
from ui.layout import app_shell, panel, require_sign_in, status

#: What this page's jobs are tagged with, so its list is its own work and not
#: everything this person has run elsewhere in the app.
KIND = 'disposition'

#: This tool's accent. features/registry.py reads it from here for the
#: tool's card and sidebar entry, so the page and its card cannot disagree.
ACCENT = '#2c5f8a'

#: Format names as they appear on the cards. CVD is a rig code (Deepwater
#: Corcovado) rather than a format name, so this one is named for the customer
#: whose layout it is.
HMH, TRANSOCEAN = 'HMH', 'Transocean'

FORMATS = {
    HMH: 'Every riser is listed. The condition decides which notes appear '
         'beside each one.',
    TRANSOCEAN: 'Only risers at or worse than a joint grade. Inspection '
                'photographs can be embedded.',
}

#: Inspection types, as this app writes them. Merit spells them MAJOR, ANNUAL
#: and ADHOC, and the report modules match on the same three words.
TYPES = ('Ad hoc', 'Annual', 'Major')

#: Widest the page goes. Beyond this the controls stay their own size and the
#: card grows around them, which reads as stretched rather than roomy.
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
              'Generate riser disposition reports from Merit inspections',
              tour=tour.STEPS)

    # Signing in happens on /login, so the page binds its own dependencies on
    # arrival rather than waiting for a callback that fires on another screen.
    user = session.current()
    if not user.disposition_module or not user.hmh_module:
        _build_modules()

    with ui.column().classes('w-full gap-4 page-width'):
        form = _report_form()
        results = _results_panel(user.id)

    form['generate'].on('click', lambda: _generate(form, results))

    # Redraw when something has actually changed, rather than on a schedule.
    # An earlier version polled only while a job was RUNNING, so the moment one
    # finished the polling stopped and the completed report, its figures and
    # its download button never appeared until the page was reloaded.
    ui.timer(1.0, lambda: (_draw_steps(form), _refresh(results)))
    _render_results(results)


# ---------------------------------------------------------------- the form

def _report_form() -> dict:
    """Every control the report needs, returned by name."""
    controls = {}
    steps = controls['steps'] = {}

    with panel('New report'):
        with ui.column().classes('w-full gap-0 form-card'):
            with _group():
                steps['format'] = _section('Which report', 1)
                controls['format'] = ChoiceCards(FORMATS)
                # For the tour, which switches to Transocean to show its
                # options and back to HMH after.
                for name, card in controls['format']._cards.items():
                    card.props(f'data-tour=disp-{name.lower()}')

            with _group():
                with ui.element('div').classes('setup-columns'):
                    with ui.column().classes('gap-0 min-w-0 w-full') \
                            .props('data-tour=disp-inspections'):
                        steps['inspections'] = _section(
                            'Which inspections', 2)
                        controls.update(_sites_row())
                        controls.update(_period_row())
                        controls.update(_types_row())
                    with ui.column().classes('gap-0 min-w-0 w-full'):
                        steps['detail'] = _section('How much detail', 3)
                        controls.update(_detail_rows(controls['format']))

            with _group():
                with ui.row().classes('w-full items-center justify-between '
                                      'gap-4 no-wrap') \
                        .props('data-tour=disp-generate'):
                    controls['status'] = ui.element('div') \
                        .classes('status status-neutral')
                    controls['generate'] = ui.button('Generate report',
                                                     icon='play_arrow') \
                        .props('unelevated no-caps') \
                        .style(f'background: {ACCENT}; height: 38px;'
                               'padding: 0 20px; flex-shrink: 0;')
    return controls


def _inspections_chosen(form: dict) -> bool:
    """
    A rig to report on, a range to report over, and a type to count.

    The range and the types arrive filled -- this year, and all three types
    on -- so in practice this band is waiting on the sites. It is still
    asked in full, because all three can be emptied and a report over no
    types is a report over nothing.
    """
    return bool(form['sites'].value
                and form['start'].value and form['end'].value
                and any(form['types'].is_on(name) for name in TYPES))


#: Each numbered band, with what counts as having answered it. One and three
#: are answered on arrival and say so: every choice in them has a default, so
#: there is no moment at which either is outstanding.
_STEPS = (
    ('format', 1, lambda form: True),
    ('inspections', 2, _inspections_chosen),
    ('detail', 3, lambda form: True),
)


def _draw_steps(form: dict):
    """Fill in each band's number once that band has been answered."""
    for key, number, answered in _STEPS:
        spot = form.get('steps', {}).get(key)
        if spot is not None:
            spot.content = _step_html(number, answered(form))


def _sites_row() -> dict:
    with _row('Rigs'):
        with ui.row().classes('w-full items-center gap-1 no-wrap'):
            select = ui.select(options=sites.options(), multiple=True,
                               with_input=True) \
                .props('outlined dense use-chips use-input hide-bottom-space') \
                .classes('flex-1 min-w-0')
            refresh = ui.button(icon='refresh').props('flat dense size=sm') \
                .tooltip('Reload the site list from Merit')
        refresh.on('click', lambda: _reload_sites(refresh, select))
    return {'sites': select}


async def _reload_sites(button, select):
    """
    Reload the site list without holding the server while Merit answers.

    The auth is taken here, on the loop, where the browser's session can be
    resolved; the fetch itself is a worker's. The button is held down while
    it runs, so an impatient second click does not ask Merit twice.
    """
    auth = session.get_auth()
    button.disable()
    try:
        await sites.refresh_into(select, auth)
    finally:
        button.enable()


def _period_row() -> dict:
    """
    The inspection date range, with the three spans anyone actually asks for.

    Typing two dates to mean "the last three months" is work the page can do.
    """
    with _row('Inspected'):
        with ui.row().classes('w-full items-center gap-2 no-wrap'):
            start = _date_input()
            ui.label('to').classes('form-hint')
            end = _date_input()
        with ui.row().classes('items-center gap-1 no-wrap'):
            for label, months in (('This year', 0), ('12 months', 12),
                                  ('3 months', 3)):
                ui.button(label,
                          on_click=lambda m=months: _set_period(start, end, m)) \
                    .props('flat dense no-caps size=sm') \
                    .style(f'color: {ACCENT}; padding: 0 6px;')

    _set_period(start, end, 0)
    return {'start': start, 'end': end}


def _set_period(start, end, months: int):
    """Fill the range, ending today. Zero months means the current year so far."""
    today = datetime.now()
    first = today.replace(month=1, day=1) if months == 0 else _months_before(today, months)
    start.value = first.strftime('%Y-%m-%d')
    end.value = today.strftime('%Y-%m-%d')


def _months_before(moment: datetime, months: int) -> datetime:
    """
    The same day, `months` months earlier.

    Calendar months, not thirty day blocks, because "3 months" is read off a
    calendar. The day is clamped to the length of the month it lands in, so
    three months before 31 May is 28 February rather than an invalid date.
    """
    index = moment.month - 1 - months
    year = moment.year + index // 12
    month = index % 12 + 1
    day = min(moment.day, calendar.monthrange(year, month)[1])
    return moment.replace(year=year, month=month, day=day)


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
    Inspection types as one band of options rather than three checkboxes.

    Three checkboxes in a row read as three unrelated questions. A cell is
    either lit or it is not, and the set of lit ones is the answer.
    """
    with _row('Types'):
        types = Segmented({name: name for name in TYPES}, multiple=True)
    return {'types': types}


def _detail_rows(fmt: ChoiceCards) -> dict:
    """
    How much of each inspection reaches the document.

    Each threshold is a sentence with its picker inside it, and Merit's own
    wording for the chosen grade underneath. The page once offered "2 - Good+"
    for a grade Merit defines as slight damage, on a tool that decides whether a
    riser may keep running, so the vocabulary here is Merit's and never this
    app's. Higher grades are worse, hence "and worse" rather than "and above".
    """
    notes_row, notes, notes_meaning = _threshold_row(
        'Show notes for damage graded')
    notes_row.props('data-tour=disp-notes')
    joints_row, joint, joint_meaning = _threshold_row('Include joints graded')
    joints_row.props('data-tour=disp-joints')

    # Only HMH keeps the latest inspection per riser; only Transocean embeds
    # images. Both used to be offered for either format and silently ignored by
    # one of them.
    with ui.column().classes('gap-0 w-full').style('padding-top: 4px;') \
            .props('data-tour=disp-switches'):
        latest = ui.checkbox('Only the latest inspection of each riser',
                             value=False).props('dense') \
            .style('font-size: 0.82rem; margin-left: -6px;')
        images = ui.checkbox('Include inspection photographs', value=False) \
            .props('dense').style('font-size: 0.82rem; margin-left: -6px;')
        # Sits with the other two rather than beside the type picker: all three
        # are the same kind of switch, and one of them being elsewhere meant
        # looking in two places to see what a report would leave out.
        confirmed = ui.checkbox('Only inspections Merit has confirmed',
                                value=True).props('dense') \
            .style('font-size: 0.82rem; margin-left: -6px;')

    def describe():
        notes_meaning.text = catalog.condition_summary(notes.value)
        joint_meaning.text = catalog.condition_summary(joint.value)
    describe()
    notes.on_change(describe)
    joint.on_change(describe)

    def apply_format():
        is_hmh = fmt.value == HMH
        # HMH lists every riser, so a joint threshold would be ignored.
        joints_row.visible = not is_hmh
        latest.visible = is_hmh
        images.visible = not is_hmh
    apply_format()
    fmt.on_change(apply_format)

    return {'notes': notes, 'joint': joint, 'latest': latest,
            'images': images, 'confirmed': confirmed}


def _threshold_row(sentence: str):
    """
    A grade picker written into a sentence.

    Returns the row as well as the picker, so a format that ignores a threshold
    can hide the whole sentence rather than leave it dangling.
    """
    grades = {grade: str(grade) for grade in range(1, 6)}
    with ui.column().classes('gap-1 w-full').style('padding: 4px 0 10px;') as row:
        with ui.row().classes('items-center gap-2 flex-wrap'):
            ui.label(sentence).classes('form-sentence')
            picker = Segmented(grades)
            ui.label('and worse').classes('form-sentence')
        meaning = _hint()
    return row, picker, meaning


# ------------------------------------------------------------- the results

def _results_panel(owner: str) -> dict:
    """
    The reports list.

    Holds the owning session id rather than resolving it per redraw: the redraw
    runs on a timer, and a background redraw should not depend on request state.
    """
    with ui.element('div').classes('panel w-full') \
            .props('data-tour=disp-reports'):
        with ui.row().classes('w-full items-center justify-between no-wrap') \
                .style('padding: 11px 18px; border-bottom: 1px solid var(--border);'):
            ui.label('Reports').classes('panel-header') \
                .style('padding: 0; border: none;')
            refresh = ui.button(icon='refresh').props('flat dense size=sm') \
                .tooltip('Refresh')
        # Stretched, so the tour's example of a finished list, drawn in here
        # in place of the empty line, is the list's width as reports are.
        body = ui.column().classes('w-full gap-0') \
            .style('align-items: stretch;') \
            .props('data-tour=disp-report-list')

    handles = {'body': body, 'owner': owner, 'signature': None}
    refresh.on('click', lambda: _render_results(handles))
    return handles


def _jobs(results: dict) -> list:
    jobs = job_manager.get_jobs_for(results.get('owner'), kind=KIND)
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

    # Only the newest finished report opens out. Four distributions are the
    # right amount to read once and the wrong amount to read three times.
    opened = next((job.id for job in jobs
                   if job.status == JobStatus.COMPLETED), None)
    with body:
        for index, job in enumerate(jobs):
            _job_entry(job, first=index == 0, opened=job.id == opened)


def _job_name(job) -> str:
    """
    What to call a job in the list: its file, or failing that its name.

    A result that is not a path belongs to another page and should not be in
    this list at all. Asking it for a filename anyway stopped the whole page
    loading, so the name is only taken from a result that can carry one.
    """
    if isinstance(job.result, (str, Path)) and str(job.result).strip():
        return Path(job.result).name
    return job.name


def _job_entry(job, first: bool, opened: bool = True):
    """One report: what it is, how it is doing, what it found, how to get it."""
    if not first:
        ui.element('div').style('width: 100%; border-top: 1px solid var(--border);')

    with ui.column().classes('w-full gap-0').style('padding: 13px 18px 16px;') \
            .props('data-tour=disp-report'):
        with ui.row().classes('w-full items-center gap-3 no-wrap'):
            icon, colour = {
                JobStatus.RUNNING: ('sync', ACCENT),
                JobStatus.QUEUED: ('schedule', 'var(--text-faint)'),
                JobStatus.COMPLETED: ('check_circle', 'var(--positive)'),
                JobStatus.FAILED: ('cancel', 'var(--critical)'),
            }.get(job.status, ('help_outline', 'var(--text-faint)'))
            ui.icon(icon).classes('text-lg').style(f'color: {colour};')

            with ui.column().classes('gap-0 min-w-0').style('flex: 1;'):
                name = _job_name(job)
                ui.label(name).style(
                    'font-size: 0.85rem; font-weight: 540; overflow: hidden;'
                    'text-overflow: ellipsis; white-space: nowrap;')
                _subtitle(job)

            if job.status == JobStatus.COMPLETED and job.result:
                ui.button('Download', icon='download',
                          on_click=lambda j=job: _download(j)) \
                    .props('flat dense no-caps size=sm') \
                    .style(f'color: {ACCENT};')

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
    with ui.row().classes('items-baseline gap-x-7 gap-y-1 flex-wrap') \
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
    ready = [(name, [band for band in bands if getattr(band, 'count', 0) > 0])
             for name, bands in (job.breakdowns or {}).items()]
    ready = [(name, bands) for name, bands in ready if bands]
    if not ready:
        return

    with ui.element('div').classes('stat-grid').style('padding: 18px 0 2px 31px;'):
        for name, bands in ready:
            _breakdown(name, bands)


def _breakdown(name: str, bands):
    total = sum(band.count for band in bands)
    with ui.column().classes('w-full gap-1.5'):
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
                ).tooltip(f'{band.detail or band.label} ({band.count})')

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

    types = form['types']
    is_hmh = form['format'].value == HMH
    try:
        request = ReportRequest(
            site_ids=list(form['sites'].value),
            start_date=datetime.strptime(form['start'].value, '%Y-%m-%d'),
            end_date=datetime.strptime(form['end'].value, '%Y-%m-%d'),
            min_notes_condition=form['notes'].value,
            # HMH lists every riser, so it applies no joint threshold.
            min_joint_condition=None if is_hmh else form['joint'].value,
            include_adhoc=types.is_on('Ad hoc'),
            include_annual=types.is_on('Annual'),
            include_major=types.is_on('Major'),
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
        job = job_manager.create_job(f'{report.name} Disposition Report',
                                    owner=owner, kind=KIND)
        logger.info(
            f"Generating {report.name} report for "
            f"{request.start_date:%Y-%m-%d}..{request.end_date:%Y-%m-%d} "
            f"over {len(request.site_ids)} site(s)")
        _render_results(results)
        await job_manager.submit_job(job, report.run, request, output_stem)
    except Exception as exc:
        logger.error(f"Generation error: {exc}")
