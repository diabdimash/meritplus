"""
The guided tour of the disposition page, step by step; see ui/tour.py.

The form is all there on arrival. What a report found only exists once one
has been generated, so those steps say so when they are taken on an empty
page; the tour is the same either way. Two of the form's parts belong to one
format each and are hidden under the other, and say that instead.
"""

from ui.tour import Step

AFTER_GENERATE = 'Appears after "Generate report" has been pressed.'
AFTER_FINISH = 'Appears once a report has finished.'

STEPS = (
    Step(
        title='Disposition reports from Merit inspections',
        body='Reads the inspections on the rigs you choose, over the dates you '
             'choose, and writes them into an Excel workbook in one of two '
             'customer layouts. The finished report is listed under the form '
             'with its headline figures, and downloads to your computer.\n\n'
             'It only reads Merit. Nothing here changes an inspection or a '
             'riser.',
        points=('Which report: HMH or Transocean',
                'Which inspections: rigs, dates and types',
                'How much detail: which grades bring notes, joints and '
                'photographs',
                'Generate report, then download it from the list below',
                'The numbered circles fill in as each part is answered'),
    ),
    Step(
        section='Which report',
        title='Choose the layout',
        target='.choice-row',
        body='Two cards, one per customer layout. Click a card to choose it; '
             'HMH is chosen when the page opens. The options further down '
             'change with the choice, because each layout uses some and '
             'ignores others.',
        points=('HMH: every riser is listed, one row each, on a sheet per '
                'inspection type (Adhoc, Annual and Major, always all three, '
                'empty if none)',
                'HMH rows: rig, condition, joint, serial number, buoyancy, '
                'the notes, and an x under Accept, Monitor or Remove',
                'HMH condition: Good for a worst grade of 1 or 2, Moderate '
                'for 3, Significant for 4 (Accept and Monitor), Severe for 5 '
                '(Remove)',
                'A worst grade of 0 reads "Access not permitted", and a joint '
                'with no grades at all reads "Not graded". Neither is Good',
                'Transocean: an overview sheet of every inspection the '
                'dates, types and switches let through, then a sheet of its '
                'own for each joint at or worse than the joint grade, both in '
                'joint number order'),
    ),
    Step(
        section='Which inspections',
        title='Choose the rigs',
        target='[data-tour="disp-sites"]',
        body='The Rigs box. Type to find a rig and pick it from the list; '
             'pick as many as the report should cover. Each shows as a chip, '
             'and its × takes it off again.',
        points=('The ↻ button beside the box reloads the rig list from Merit, '
                'for a rig added since you signed in',
                'The workbook is named after the first two rigs, with "and N '
                'more" when there are others',
                'At least one rig is needed before a report will start'),
    ),
    Step(
        section='Which inspections',
        title='Over which dates',
        target='[data-tour="disp-period"]',
        body='Only inspections dated from the first day to the last are '
             'used. Type the dates as year-month-day, or click the calendar '
             'in either box.',
        points=('This year: 1 January to today, which is what the page '
                'starts with',
                '12 months and 3 months: that many calendar months back from '
                'today',
                'The last day counts in full, to the end of the day',
                'A last day before the first is refused'),
    ),
    Step(
        section='Which inspections',
        title='Which inspection types',
        target='[data-tour="disp-types"]',
        body='Ad hoc, Annual and Major. Click a type to switch it on or off; '
             'all three are on to start with. Only the lit types are counted.',
        points=('At least one has to be on',
                'An inspection whose type is none of the three is treated as '
                'Ad hoc'),
    ),
    Step(
        section='How much detail',
        title='Which damage brings notes',
        target='[data-tour="disp-notes"]',
        body='"Show notes for damage graded N and worse". Pick a grade from 1 '
             'to 5; higher is worse, so 3 means grades 3, 4 and 5. Merit\'s '
             'own words for the chosen grade are written underneath. It '
             'starts at 1, which brings every note.',
        points=('HMH: decides which notes appear beside each riser. Every '
                'riser is listed whatever is picked here',
                'Transocean: decides which parts are written up on each '
                'joint\'s sheet, and whose photographs go in when they are '
                'included'),
    ),
    Step(
        section='How much detail',
        title='Which joints get a sheet',
        target='[data-tour="disp-joints"]',
        elsewhere='Shown when the Transocean report is chosen. HMH lists every '
               'riser, so it has no joint grade.',
        body='"Include joints graded N and worse", Transocean only. A joint '
             'gets a sheet of its own when its riser status in Merit is at '
             'this grade or worse.',
        points=('The overview sheet still lists every inspection the other '
                'choices let through, whatever is picked here',
                'A riser with no status in Merit gets no sheet of its own'),
    ),
    Step(
        section='How much detail',
        title='What to leave out',
        target='[data-tour="disp-switches"]',
        body='Switches that narrow what reaches the workbook. Which ones '
             'show depends on the layout chosen at the top.',
        points=('Only the latest inspection of each riser (HMH only, off to '
                'start): one row per riser, its newest inspection in the '
                'dates',
                'Include inspection photographs (Transocean only, off to '
                'start): downloads the photographs of the parts that meet '
                'the notes grade and puts them on each joint\'s sheet. '
                'Slower, and a much bigger file',
                'Only inspections Merit has confirmed (both, on to start): '
                'untick it to include drafts and pending ones as well'),
    ),
    Step(
        section='Generate',
        title='Generate the report',
        target='[data-tour="disp-generate"]',
        body='Starts the report in the background and lists it underneath '
             'straight away. You can keep using the page, change the form and '
             'start another while it runs.',
        points=('The line beside the button says "Report started", or what '
                'is wrong: no rig, dates that cannot be read or are the wrong '
                'way round, or no inspection type',
                'A long report can take minutes; its progress shows in the '
                'list'),
    ),
    Step(
        section='Reports',
        title='Your reports',
        target='[data-tour="disp-reports"]',
        body='Every report you have generated in this session, running ones '
             'first, then waiting, finished and failed, newest first within '
             'each. It updates by itself; the ↻ button redraws it at once.',
        points=('Blue arrows: running. Clock: waiting for a free slot',
                'Green tick: finished. Red cross: failed',
                'Reports from another browser or another person are not '
                'shown here'),
    ),
    Step(
        section='Reports',
        title='One report',
        target='[data-tour="disp-report"]',
        absent=AFTER_GENERATE,
        body='The workbook\'s file name on top, and under it where the report '
             'has got to.',
        points=('While it runs: the step it is on, such as "Fetched 40/120", '
                'and a bar',
                'Finished: the date and time it was made and the file\'s size',
                'Failed: the reason in red, such as "No inspections found '
                'for the selected rigs" or "No inspections match type/status '
                'filters"'),
    ),
    Step(
        section='Reports',
        title='What went into it',
        target='[data-tour="disp-figures"]',
        absent=AFTER_FINISH,
        body='The headline numbers, counted from what was actually written '
             'into the workbook. A number that would be zero is left out.',
        points=('Inspections, Risers and Sites in the report',
                'Assessments: every part grade recorded, which says how much '
                'inspecting was done rather than how bad it is',
                'Period: the span of the inspection dates included',
                'Filtered out: inspections Merit holds for those rigs that '
                'did not make it into the report'),
    ),
    Step(
        section='Reports',
        title='How bad the batch is',
        target='.stat-grid',
        absent='Appears under the newest finished report.',
        body='Each bar shows a share first and a count second: hover a '
             'segment for Merit\'s full wording and its count. Only the newest '
             'finished report opens out like this.',
        points=('Worst grade per joint: the worst grade found anywhere on a '
                'joint, which is what decides it',
                'Every sub component graded: every part grade recorded',
                'Inspection type: how the inspections split between Major, '
                'Annual and Ad hoc',
                'Riser status in Merit, as Merit holds it',
                'Grade 0, in grey, is Access not permitted: nobody could '
                'look, so it is never good news'),
    ),
    Step(
        section='Reports',
        title='Download the workbook',
        target='[data-tour="disp-download"]',
        absent=AFTER_FINISH,
        body='Sends the Excel file to your browser, which saves it wherever '
             'downloads go.',
        points=('Reports are kept on the server for a while, not for ever. '
                'If it says "That report is no longer on disk", generate it '
                'again',),
    ),
    Step(
        title='That\'s the page',
        body='Choose a layout and a rig, check the dates, and press "Generate '
             'report". The "Take the tour" button by the page title brings '
             'this back whenever you want it.',
    ),
)
