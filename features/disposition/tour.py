"""
The guided tour of the disposition page, step by step; see ui/tour.py.

The form is all there on arrival. Transocean's own options are hidden while
HMH is chosen, so their step clicks the Transocean card to show them and the
HMH card to put the page back; choosing a card only hides and shows rows, so
everything else on the form is kept.

What a report found only exists once one has run, so those steps carry an
example: the rows of the list as the page lays them out, and figures and
bars counted by the report's own statistics from made-up inspections.
"""

from collections import Counter
from datetime import datetime
from html import escape

from ui.tour import Step

AFTER_GENERATE = 'Appears after "Generate report" has been pressed.'

_MUTED = 'font-size: .76rem; color: var(--text-muted);'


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


def _figures(summary) -> str:
    from features.disposition.page import ACCENT
    return ('<div style="display: flex; flex-wrap: wrap; gap: 4px 28px; '
            'align-items: baseline;">' + ''.join(
                f'<span style="display: inline-flex; gap: 6px; '
                f'align-items: baseline;"><b style="font-size: .95rem; '
                f'font-weight: 620; color: {ACCENT};">{escape(str(v))}</b>'
                f'<span style="font-size: .74rem; color: var(--text-muted);">'
                f'{escape(label)}</span></span>'
                for label, v in summary.items()) + '</div>')


def _breakdown(name, bands) -> str:
    """One distribution, laid out as the page's _breakdown lays it out."""
    total = sum(b.count for b in bands)
    bar = ''.join(f'<div style="width: {b.count / total * 100:.4f}%; '
                  f'background: {b.colour};"></div>' for b in bands)
    legend = ''.join(
        f'<span style="display: inline-flex; gap: 6px; align-items: center;">'
        f'<span class="stat-dot" style="background: {b.colour};"></span>'
        f'<span style="font-size: .74rem; color: var(--text-muted);">'
        f'{escape(b.label)}</span><b style="font-size: .74rem; '
        f'font-weight: 620;">{b.count}</b></span>' for b in bands)
    return ('<div style="display: flex; flex-direction: column; gap: 6px;">'
            '<div style="display: flex; justify-content: space-between; '
            'font-size: .71rem; font-weight: 600; letter-spacing: .04em; '
            'text-transform: uppercase; color: var(--text-faint);">'
            f'<span>{escape(name)}</span><span>{total}</span></div>'
            f'<div class="stat-bar">{bar}</div>'
            f'<div class="stat-legend">{legend}</div></div>')


def _finished() -> str:
    """What a finished report shows: its figures, then its bars."""
    stats = _statistics()
    summary = dict(stats.headline())
    summary['Filtered out'] = 23
    grid = ''.join(_breakdown(name, bands)
                   for name, bands in stats.breakdowns().items())
    return (_figures(summary)
            + '<div class="stat-grid" style="grid-template-columns: '
              'repeat(2, minmax(0, 1fr)); gap: 16px 28px; '
              f'padding-top: 14px;">{grid}</div>')


def _entry(icon, colour, name, below, extra='', download=False) -> str:
    from features.disposition.page import ACCENT
    button = (f'<span style="display: inline-flex; gap: 4px; '
              f'align-items: center; font-size: .8rem; color: {ACCENT};">'
              f'<i class="material-icons" style="font-size: 1rem;">download'
              f'</i>Download</span>') if download else ''
    return ('<div style="padding: 11px 14px; border-top: 1px solid '
            'var(--border);">'
            '<div style="display: flex; gap: 12px; align-items: center;">'
            f'<i class="material-icons" style="font-size: 1.15rem; '
            f'color: {colour};">{icon}</i>'
            '<div style="flex: 1; min-width: 0;">'
            f'<div style="font-size: .85rem; font-weight: 540;">{name}</div>'
            f'{below}</div>{button}</div>{extra}</div>')


def _reports() -> str:
    """The list with one report of each kind in it."""
    from features.disposition.page import ACCENT
    running = _entry(
        'sync', ACCENT, 'Transocean Disposition Report',
        f'<div style="{_MUTED}">Fetched 40/120</div>',
        extra=('<div style="margin: 10px 0 0 31px; height: 4px; '
               'border-radius: 2px; background: var(--surface-sunken);">'
               f'<div style="width: 43%; height: 100%; border-radius: 2px; '
               f'background: {ACCENT};"></div></div>'))
    done = _entry(
        'check_circle', 'var(--positive)',
        'Deepwater_Aquila_Deepwater_Orion_HMH_Disposition.xlsx',
        f'<div style="{_MUTED}">30 Oct 2026 at 09:14 '
        '<span style="color: var(--text-faint); margin-left: 10px;">'
        '412.6 KB</span></div>',
        extra=('<div style="padding: 10px 0 0 31px;">'
               + _figures({'Inspections': 118, 'Risers': 96, 'Rigs': 2,
                           'Period': 'Jan to Sep 2026'}) + '</div>'),
        download=True)
    failed = _entry(
        'cancel', 'var(--critical)', 'HMH Disposition Report',
        '<div style="font-size: .76rem; color: var(--critical);">'
        'No inspections found for the selected rigs</div>')
    return ('<div class="panel" style="padding: 0;">'
            '<div class="panel-header" style="padding: 10px 14px;">Reports'
            f'</div>{running}{done}{failed}</div>')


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
        sample=_finished,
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
