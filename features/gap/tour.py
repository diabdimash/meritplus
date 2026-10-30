"""
The guided tour of the gap page, step by step; see ui/tour.py.

The results only exist after a read, so their steps carry an example drawn
by the page's own row and figure code from three made-up joints: what the
card shows is what a read will show.
"""

from datetime import datetime

from ui.tour import Step

AFTER_READ = 'Appears after "Read and compare" has finished.'


def _joints():
    from domain import comparison as compare
    then, now = datetime(2025, 2, 11), datetime(2026, 2, 3)

    def joint(n, serial, shifts, kind='Annual'):
        return compare.Gap(
            riser_id=f'tour-{n}', joint=f'DAQ-{n:03d}', serial=serial,
            site='Deepwater Aquila',
            latest=compare.Seen(f'b{n}', when=now, kind=kind),
            previous=compare.Seen(f'a{n}', when=then, kind='Annual'),
            shifts=shifts)

    worse = compare.Shift('Box-End', 'Seal Area', 2, 4, compare.WORSE,
                          notes='Pitting on seal face, 3 mm')
    blocked = compare.Shift('Pin-End', 'Thread', 2, 0, compare.BLOCKED)
    same = compare.Shift('Main Tube', 'Coating', 2, 2, compare.SAME)
    better = compare.Shift('Box-End', 'Coating', 3, 2, compare.BETTER)
    return [joint(14, '1105360-014', [worse, blocked, same]),
            joint(7, '1105360-007', [better, same], kind='Major'),
            joint(22, '1105360-022', [same])]


def _results() -> str:
    """
    The right-hand column as a read leaves it: the figures panel and the
    joints panel, laid out as `_figures` and `_rows` draw them, with each
    row from the page's own `_row`.
    """
    from features.gap import page
    rows = ''.join(page._row(g, False) for g in _joints())
    # The first one opened, as a click on it would open it.
    rows = rows.replace('class="ig-row"', 'class="ig-row open"', 1)
    figures = ''.join(
        f'<div class="ig-stat"><div class="v">{v}</div>'
        f'<div class="l">{label}</div></div>'
        for v, label in ((41, 'Joints compared'), (6, 'With something worse'),
                         (3, 'Parts not reached'), (2, 'Not compared')))
    return (
        '<div class="panel w-full"><div class="ndt-panel-head">'
        '<span class="ndt-panel-name">What came back</span>'
        '<div class="ndt-panel-note">confirmed inspections only</div></div>'
        f'<div class="ig-stats">{figures}</div></div>'
        '<div class="panel w-full"><div class="ndt-panel-head">'
        '<span class="ndt-panel-name">Joint by joint</span>'
        '<span class="ndt-panel-note">a date opens that inspection &middot; '
        '&#8646; opens both &middot; the row opens what moved</span>'
        '<div class="ndt-panel-acts">'
        '<input class="ndt-look" placeholder="Find a joint" tabindex="-1">'
        '<div class="ig-head-acts"><button type="button" class="ig-act go" '
        'data-ig-export tabindex="-1">Export to Excel</button></div></div>'
        '</div>'
        '<div class="ig-rhead"><button type="button" class="ig-tick" '
        'tabindex="-1"><span class="ndt-tick on"></span></button>'
        '<div>Joint</div><div>Then and now</div><div>Inspections</div>'
        '<div>What moved</div><div>Worst of it</div><div></div></div>'
        f'<div class="ig-scroll">{rows}</div></div>')


RESULTS = '[data-tour="gap-results"]'


STEPS = (
    Step(
        title='What got worse on a rig since last time',
        body='Each joint\'s newest two inspections, compared part by part, '
             'with the joints where something moved listed first. Use it to '
             'find what needs attention before a campaign or to report on '
             'one.\n\n'
             'It only reads Merit.',
        points=('Choose the rigs',
                'Read and compare',
                'Check the joints, and leave out any you don\'t want',
                'Export to Excel'),
    ),
    Step(
        section='Which rig',
        title='Choose the rigs',
        target='[data-tour="gap-rigs"]',
        body='Type to find a rig and tick it; several can be compared at '
             'once. Changing the rigs clears the results, so they always '
             'belong to the rigs named here.',
    ),
    Step(
        section='Which rig',
        title='Which inspections count',
        target='[data-tour="gap-confirmed"]',
        body='Ticked, only confirmed inspections are paired. Untick it when '
             'the newest inspection on a rig is still a draft or pending, or '
             'those joints will be compared against an older pair. Rejected '
             'inspections are never used.',
    ),
    Step(
        section='Read',
        title='Read and compare',
        target='[data-tour="gap-read"]',
        body='Reads every inspection on the rigs once, then each joint\'s '
             'newest two in full. Stop keeps what has been compared so far.',
    ),
    Step(
        section='Results',
        title='What came back',
        target='.ig-stats',
        absent=AFTER_READ,
        sample=_results,
        sample_at=RESULTS,
        body='The read in four numbers. Two need care:',
        points=('Parts not reached: graded before, 0 now. Nobody could look '
                'at the part, so this is never an improvement',
                'Not compared: joints with only one qualifying inspection. '
                'They are listed at the foot of the export so the report '
                'does not read as covering the whole rig'),
    ),
    Step(
        section='Results',
        title='Joint by joint, worst first',
        target='.ig-row',
        absent=AFTER_READ,
        sample=_results,
        sample_at=RESULTS,
        body='Click a row to open it: every part compared, with its grade '
             'then and now and what the inspector wrote each time. Grades '
             'run 1 (no damage) to 5 (severe).',
        points=('A date opens that inspection\'s full record, photographs '
                'included; ⇆ opens both side by side',
                'Inspections in amber are different kinds, such as Annual '
                'then Major. A harder look can make a part seem better',
                '"Find a joint" narrows the list by joint or serial'),
    ),
    Step(
        section='Results',
        title='Leave joints out',
        target='.ig-rhead .ig-tick',
        absent=AFTER_READ,
        sample=_results,
        sample_at=RESULTS,
        body='Every joint starts ticked and goes in the export. Untick one '
             'to leave it out; the tick in the heading does all of them, and '
             '"Put back" returns any left out.',
    ),
    Step(
        section='Export',
        title='Export to Excel',
        target='[data-ig-export]',
        absent=AFTER_READ,
        sample=_results,
        sample_at=RESULTS,
        body='One sheet of the ticked joints and what moved on each, with '
             'the joints that had nothing to compare listed at the foot.',
    ),
    Step(
        title='That\'s the page',
        body='Choose a rig and press "Read and compare" to start.',
    ),
)
