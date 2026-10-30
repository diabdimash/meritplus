"""
The guided tour of the disposition page, step by step; see ui/tour.py.

The form is all there on arrival. Transocean's own options are hidden while
HMH is chosen, so their step clicks the Transocean card to show them and the
HMH card to put the page back; choosing a card only hides and shows rows, so
everything else on the form is kept.

What a report found only exists once one has run, so those steps carry an
example drawn in the reports list itself, where its reports will be: made-up
jobs, one in each state, laid out as the page's _job_entry lays them out,
with the finished one's figures and bars counted by the report's own
statistics and attached to it as the report attaches them.
"""

from collections import Counter
from datetime import datetime
from html import escape

from ui.tour import Step

AFTER_GENERATE = 'Appears after "Generate report" has been pressed.'

#: The reports list in the page, where the example is drawn in place of
#: "Reports you generate will appear here".
LIST = '[data-tour="disp-report-list"]'


def _statistics():
    """A finished report's tallies, as the report itself would count them."""
    from features.disposition.statistics import ReportStatistics
    stats = ReportStatistics()
    stats.inspections = 118
    stats.risers = {f'r{n}' for n in range(96)}
    stats.sites = {'Deepwater Aquila', 'Deepwater Orion'}
    stats.types = Counter({'Annual': 81, 'Major': 22, 'Ad hoc': 15})
    stats.joint_conditions = Counter({1: 41, 2: 38, 3: 22, 4: 9, 5: 2, 0: 6})
    stats.sub_conditions = Counter({1: 1630, 2: 702, 3: 211, 4: 48, 5: 7,
                                    0: 64})
    stats.riser_statuses = Counter({1: 52, 2: 39, 3: 18, 4: 7, 5: 2})
    stats.first, stats.last = datetime(2026, 1, 14), datetime(2026, 9, 30)
    return stats


def _jobs():
    """
    One report in each state, in the order the page's _jobs sorts them:
    running first, then finished newest first, then failed.
    """
    from core.job_manager import Job, JobStatus
    running = Job(id='tour-1', name='Transocean Disposition Report',
                  status=JobStatus.RUNNING)
    running.progress.update(43, 100, 'Fetched 40/120 inspections...')

    newest = Job(id='tour-2', name='HMH Disposition Report',
                 status=JobStatus.COMPLETED,
                 result='Deepwater_Aquila_Deepwater_Orion_HMH_Disposition.xlsx',
                 created_at=datetime(2026, 10, 30, 9, 14))
    # As hmh.py and cvd.py attach them when a report finishes.
    _statistics().publish(newest)
    newest.record('Filtered out', 23)

    older = Job(id='tour-3', name='Transocean Disposition Report',
                status=JobStatus.COMPLETED,
                result='Deepwater_Orion_Disposition.xlsx',
                created_at=datetime(2026, 10, 28, 16, 2))
    for label, value in (('Inspections', 41), ('Risers', 37), ('Rigs', 1),
                         ('Assessments', 902), ('Period', 'Jul to Sep 2026')):
        older.record(label, value)

    failed = Job(id='tour-4', name='HMH Disposition Report',
                 status=JobStatus.FAILED,
                 error='No inspections found for the selected rigs')
    return [running, newest, older, failed]


#: The made-up workbooks' sizes: the page reads them off disk.
_SIZES = {'tour-2': '412.6 KB', 'tour-3': '1.8 MB'}


# What NiceGUI draws for the elements _job_entry is built of.

def _styled(style):
    return f' style="{style}"' if style else ''


def _row(classes, inner, style=''):
    return (f'<div class="nicegui-row row {classes}"{_styled(style)}>'
            f'{inner}</div>')


def _column(classes, inner, style=''):
    return (f'<div class="nicegui-column {classes}"{_styled(style)}>'
            f'{inner}</div>')


def _label(text, style):
    return f'<div style="{style}">{escape(str(text))}</div>'


def _icon(name, classes, style=''):
    return (f'<i class="q-icon notranslate material-icons {classes}" '
            f'aria-hidden="true" role="presentation"{_styled(style)}>'
            f'{name}</i>')


def _download_button():
    """ui.button('Download', icon='download'), flat dense no-caps size=sm."""
    from features.disposition.page import ACCENT
    return ('<button class="q-btn q-btn-item non-selectable no-outline '
            'q-btn--flat q-btn--rectangle q-btn--actionable q-focusable '
            'q-hoverable q-btn--no-uppercase q-btn--dense" type="button" '
            f'tabindex="-1" style="font-size: 10px; color: {ACCENT};">'
            '<span class="q-focus-helper"></span>'
            '<span class="q-btn__content text-center col items-center '
            'q-anchor--skip justify-center row">'
            + _icon('download', 'on-left')
            + '<span class="block">Download</span></span></button>')


def _progress(value):
    """ui.linear_progress(size='4px'), rounded color=primary, mt-3."""
    return ('<div class="q-linear-progress text-primary rounded-borders mt-3" '
            'role="progressbar" aria-valuemin="0" aria-valuemax="1" '
            f'aria-valuenow="{value}" style="font-size: 4px; '
            '--q-linear-progress-speed: 2100ms;">'
            '<div class="q-linear-progress__track absolute-full '
            'q-linear-progress__track--with-transition '
            'q-linear-progress__track--light" '
            'style="transform: scale3d(1,1,1);"></div>'
            '<div class="q-linear-progress__model absolute-full '
            'q-linear-progress__model--with-transition '
            'q-linear-progress__model--determinate" '
            f'style="transform: scale3d({value},1,1);"></div></div>')


def _subtitle(job) -> str:
    from core.job_manager import JobStatus
    muted = 'font-size: 0.76rem; color: var(--text-muted);'
    if job.status in (JobStatus.RUNNING, JobStatus.QUEUED):
        return _label(job.progress.message or 'Waiting to start', muted)
    if job.status == JobStatus.FAILED:
        return _label(job.error or 'Generation failed',
                      'font-size: 0.76rem; color: var(--critical);')
    size = _SIZES.get(job.id, '')
    return _row('items-baseline gap-3 no-wrap',
                _label(job.created_at.strftime('%d %b %Y at %H:%M'), muted)
                + (_label(size, 'font-size: 0.76rem; color: var(--text-faint);')
                   if size else ''))


def _figures(job) -> str:
    from features.disposition.page import ACCENT
    if not job.summary:
        return ''
    return _row(
        'items-baseline gap-x-7 gap-y-1 flex-wrap',
        ''.join(_row('items-baseline gap-1.5 no-wrap',
                     _label(value, f'font-size: 0.95rem; font-weight: 620; '
                                   f'color: {ACCENT};'
                                   'font-variant-numeric: tabular-nums;')
                     + _label(label, 'font-size: 0.74rem; '
                                     'color: var(--text-muted);'))
                for label, value in job.summary.items()),
        'padding: 13px 0 0 31px;')


def _breakdown(name, bands) -> str:
    total = sum(band.count for band in bands)
    head = _row('w-full items-baseline justify-between no-wrap',
                _label(name, 'font-size: 0.71rem; font-weight: 600; '
                             'letter-spacing: 0.04em;'
                             'text-transform: uppercase; '
                             'color: var(--text-faint);')
                + _label(total, 'font-size: 0.72rem; '
                                'color: var(--text-faint);'
                                'font-variant-numeric: tabular-nums;'))
    bar = ''.join(f'<div style="width: {band.count / total * 100:.4f}%;'
                  f'background: {band.colour};"></div>' for band in bands)
    legend = ''.join(
        _row('items-center gap-1.5 no-wrap',
             f'<div class="stat-dot" style="background: {band.colour};">'
             '</div>'
             + _label(band.label, 'font-size: 0.74rem; '
                                  'color: var(--text-muted);')
             + _label(band.count, 'font-size: 0.74rem; font-weight: 620; '
                                  'color: var(--text);'
                                  'font-variant-numeric: tabular-nums;'))
        for band in bands)
    return _column('w-full gap-1.5',
                   head + f'<div class="stat-bar">{bar}</div>'
                   f'<div class="stat-legend">{legend}</div>')


def _breakdowns(job) -> str:
    """As _job_breakdowns: the bands with something in them, two a row."""
    ready = [(name, [band for band in bands if band.count > 0])
             for name, bands in job.breakdowns.items()]
    ready = [(name, bands) for name, bands in ready if bands]
    if not ready:
        return ''
    return ('<div class="stat-grid" style="padding: 18px 0 2px 31px;">'
            + ''.join(_breakdown(name, bands) for name, bands in ready)
            + '</div>')


def _entry(job, first: bool, opened: bool) -> str:
    """One report, as the page's _job_entry draws it."""
    from core.job_manager import JobStatus
    from features.disposition import page
    icon, colour = {
        JobStatus.RUNNING: ('sync', page.ACCENT),
        JobStatus.QUEUED: ('schedule', 'var(--text-faint)'),
        JobStatus.COMPLETED: ('check_circle', 'var(--positive)'),
        JobStatus.FAILED: ('cancel', 'var(--critical)'),
    }[job.status]
    top = _row(
        'w-full items-center gap-3 no-wrap',
        _icon(icon, 'text-lg', f'color: {colour};')
        + _column('gap-0 min-w-0',
                  _label(page._job_name(job),
                         'font-size: 0.85rem; font-weight: 540; '
                         'overflow: hidden;text-overflow: ellipsis; '
                         'white-space: nowrap;')
                  + _subtitle(job), 'flex: 1;')
        + (_download_button() if job.status == JobStatus.COMPLETED
           and job.result else ''))
    below = ''
    if job.status == JobStatus.RUNNING:
        below = _progress(round(job.progress.percentage / 100, 4))
    if job.status == JobStatus.COMPLETED:
        below = _figures(job) + (_breakdowns(job) if opened else '')
    # No data-tour=disp-report on the entries: "Your reports" is about the
    # whole list, so with nothing of that name in the example all of it is
    # lit. On a page with reports the first real one is.
    divider = ('' if first else '<div style="width: 100%; border-top: 1px '
               'solid var(--border);"></div>')
    return divider + _column('w-full gap-0', top + below,
                             'padding: 13px 18px 16px;')


def _reports() -> str:
    """The list as the page draws it with these reports in it."""
    from core.job_manager import JobStatus
    jobs = _jobs()
    # Only the newest finished report opens out, as on the page.
    opened = next(job.id for job in jobs if job.status == JobStatus.COMPLETED)
    return ''.join(_entry(job, first=index == 0, opened=job.id == opened)
                   for index, job in enumerate(jobs))


STEPS = (
    Step(
        title='Disposition reports from Merit inspections',
        body='Reads the inspections on the rigs you choose, over the dates '
             'you choose, and writes them into an Excel workbook in one of '
             'two customer layouts, ready to download.\n\n'
             'It only reads Merit. Nothing here changes an inspection or a '
             'riser.',
        points=('Which report: HMH or Transocean',
                'Which inspections: rigs, dates and types',
                'How much detail: which grades bring notes, and what to '
                'leave out',
                'Generate, then download it from the list below'),
    ),
    Step(
        section='Which report',
        title='HMH or Transocean',
        target='.choice-row',
        body='Click a card to choose the layout; HMH is chosen when the page '
             'opens. Some options further down belong to one layout only and '
             'appear when it is chosen.',
        points=('HMH lists every riser, one row each, on a sheet per '
                'inspection type (Ad hoc, Annual, Major, always all three)',
                'HMH condition comes from the worst grade: 1 or 2 Good and 3 '
                'Moderate are marked Accept, 4 Significant Accept and '
                'Monitor, 5 Severe Remove',
                'A worst grade of 0 reads "Access not permitted" and a joint '
                'with no grades "Not graded". Neither is Good',
                'Transocean: an overview sheet of every inspection let '
                'through, then a sheet for each joint at or worse than the '
                'joint grade'),
    ),
    Step(
        section='Which inspections',
        title='Rigs, dates and types',
        target='[data-tour="disp-inspections"]',
        body='Only inspections on these rigs, dated in this span and of the '
             'lit types, go into the report.',
        points=('Pick as many rigs as the report should cover. ↻ reloads the '
                'list for a rig added since you signed in',
                'The workbook is named after the first two rigs, with "and N '
                'more" for the rest',
                'The dates start at this year so far; the last day counts in '
                'full',
                'An inspection of none of the three types counts as Ad hoc'),
    ),
    Step(
        section='How much detail',
        title='Which damage brings notes',
        target='[data-tour="disp-notes"]',
        body='Pick a grade from 1 to 5; higher is worse, so 3 means 3, 4 and '
             '5. Merit\'s wording for the grade is written underneath. 1 '
             'brings every note.',
        points=('HMH: which notes appear beside each riser. Every riser is '
                'listed whatever is picked',
                'Transocean: which parts are written up on each joint\'s '
                'sheet, and whose photographs go in'),
    ),
    Step(
        section='How much detail',
        title='What to leave out',
        target='[data-tour="disp-switches"]',
        body='These narrow what reaches the workbook.',
        points=('Only the latest inspection of each riser (HMH): one row per '
                'riser, its newest inspection in the dates',
                'Only inspections Merit has confirmed (both layouts, on to '
                'start): untick it to include drafts and pending ones'),
    ),
    Step(
        section='How much detail',
        title='Transocean\'s own options',
        target='[data-tour="disp-joints"]',
        show='[data-tour="disp-transocean"]',
        hide='[data-tour="disp-hmh"]',
        elsewhere='Shown when the Transocean report is chosen.',
        body='Shown here with Transocean chosen; the tour puts HMH back '
             'after. The rest of the form is kept when you switch.',
        points=('Include joints graded N and worse: a joint gets a sheet of '
                'its own when its riser status in Merit is at that grade or '
                'worse. A riser with no status gets none',
                'Include inspection photographs, below: puts the photographs '
                'of parts at or worse than the notes grade on each joint\'s '
                'sheet. Slower, and a much bigger file'),
    ),
    Step(
        section='Generate',
        title='Generate the report',
        target='[data-tour="disp-generate"]',
        body='Starts the report in the background and lists it below. You '
             'can change the form and start another while it runs. The line '
             'beside the button says "Report started", or what is missing.',
    ),
    Step(
        section='Reports',
        title='Your reports',
        target='[data-tour="disp-report"]',
        absent=AFTER_GENERATE,
        sample=_reports,
        sample_at=LIST,
        body='Every report started in this browser, running ones first. A '
             'running report shows how far it has got; a failed one says '
             'why in red.',
        points=('Download saves the workbook to your computer',
                'Reports are kept on the server for a while. If one is "no '
                'longer on disk", generate it again'),
    ),
    Step(
        section='Reports',
        title='What went into it',
        target='.stat-grid',
        absent='Appears under the newest finished report.',
        sample=_reports,
        sample_at=LIST,
        body='Counted from what was written into the workbook. Hover a bar '
             'segment for Merit\'s full wording.',
        points=('Filtered out: inspections Merit holds for those rigs that '
                'the dates, types and switches kept out',
                'Worst grade per joint is what decides a joint. Every sub '
                'component graded says how much was inspected, not how bad',
                'Grade 0, in grey, is Access not permitted: nobody could '
                'look, so it is never good news'),
    ),
    Step(
        title='That\'s the page',
        body='Choose a layout and a rig, check the dates, and press '
             '"Generate report".',
    ),
)
