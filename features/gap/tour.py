"""
The guided tour of the gap page, step by step; see ui/tour.py.

Most of the right-hand column only exists after a read, so those steps say
so when they are taken on an empty page: the tour is the same either way.
"""

from ui.tour import Step

AFTER_READ = 'Appears after "Read and compare" has finished.'

STEPS = (
    Step(
        title='What changed on a rig since last time',
        body='Merit shows inspections one at a time. This page puts each '
             'joint\'s newest two inspections side by side and says what '
             'moved, worst first, so "what is worse on this rig than it was?" '
             'takes a minute instead of a morning.\n\n'
             'It only reads. Nothing here writes to Merit or deletes anything.',
        points=('Choose the rigs',
                'Read and compare',
                'Look through the joints and untick any you don\'t want',
                'Export what moved to Excel'),
    ),
    Step(
        section='Which rig',
        title='Choose the rigs',
        target='[data-tour="gap-rigs"]',
        body='Type in the box to find a rig and tick it in the list. Each '
             'chosen rig shows as a chip above; its × takes it off '
             'again.',
        points=('Several rigs can be compared in one go',
                'Changing the rigs clears what was read, so the results '
                'always match the rigs named here'),
    ),
    Step(
        section='Which rig',
        title='Which inspections count',
        target='[data-tour="gap-confirmed"]',
        body='Ticked, only confirmed inspections are compared. Untick it to '
             'include drafts and pending ones too, when the newest '
             'inspection on a rig hasn\'t been confirmed yet.',
        points=('Rejected inspections are never used either way',),
    ),
    Step(
        section='Read',
        title='Read and compare',
        target='[data-tour="gap-read"]',
        body='Reads every inspection on the chosen rigs once, groups them by '
             'joint and compares the newest two of each, part by part. The '
             'count moves as the joints land.',
        points=('Stop ends it part-way and keeps what was compared',
                'Start over clears the results'),
    ),
    Step(
        section='Results',
        title='What came back',
        target='.ig-stats',
        absent=AFTER_READ,
        body='Four numbers for the whole read. Hover any of them for exactly '
             'what it counts.',
        points=('Joints compared: joints with two qualifying inspections',
                'With something worse: at least one part graded higher. '
                'Higher is worse, 1 is no damage and 5 is severe',
                'Parts not reached: graded before, grade 0 now. Nobody '
                'looked at the part, so this is never good news',
                'Not compared: joints with only one inspection, listed at '
                'the foot of the export'),
    ),
    Step(
        section='Results',
        title='Joint by joint, worst first',
        target='.ig-row',
        absent=AFTER_READ,
        body='One row per joint. Click a row to open it and see every part '
             'that was compared, then and now.',
        points=('Joint and serial number on the left',
                'The two inspection dates, and the days between them',
                'Which kinds of inspection were compared. Different kinds '
                'are flagged, because a harder look can make a part seem '
                'better',
                'Badges: how many parts got worse, weren\'t reached, dropped '
                'out or got better'),
    ),
    Step(
        section='Results',
        title='Open the inspections themselves',
        target='.ig-span',
        absent=AFTER_READ,
        body='Each date opens that inspection\'s full record, photographs '
             'included. The ⇆ between them opens both side by side.',
    ),
    Step(
        section='Results',
        title='Leave joints out',
        target='.ig-rhead .ig-tick',
        absent=AFTER_READ,
        body='Every joint starts ticked. Untick a row to leave it out of the '
             'export; the tick in the heading leaves them all out or puts '
             'them all back.',
        points=('"Put back" appears once something is left out, and returns '
                'every joint',),
    ),
    Step(
        section='Results',
        title='Find a joint',
        target='[data-ig-look]',
        absent=AFTER_READ,
        body='Type a joint or serial number to narrow the list. It only '
             'filters what is shown; ticks and the export are unchanged.',
    ),
    Step(
        section='Export',
        title='Export to Excel',
        target='[data-ig-export]',
        absent=AFTER_READ,
        body='Writes every ticked joint to one sheet: what moved on each, '
             'with the joints that had nothing to compare listed at the foot '
             'so the report never reads as covering the whole rig when it '
             'doesn\'t.',
    ),
    Step(
        title='That\'s the page',
        body='Choose a rig and press "Read and compare" to start. The '
             '"Take the tour" button by the page title brings this back '
             'whenever you want it.',
    ),
)
