"""
The guided tour of the Analytics Dashboard, step by step; see ui/tour.py.

Before the first read the card is drawn out in full and greyed, so the steps
for its main parts light where each part will be and say what fills it.
What only exists after a read, or after a click -- the export, Merit's
filters and figures, the table, a picked joint -- says so when the tour is
taken on an empty page.
"""

from ui.tour import Step

AFTER_READ = 'Appears after the first Read.'
AFTER_PICK = ('Appears once a joint is picked: click one in the rack, the '
              'table, the timeline or the work list.')

STEPS = (
    Step(
        title='What needs doing, and how the fleet stands',
        body='Every joint on the rigs you pick, read from Merit in one pass, '
             'and placed by what it is waiting on: an inspection, an '
             'assessment, a certificate, or nothing at all. Every view on the '
             'card narrows the others, and narrowing never asks Merit again.\n\n'
             'This page only reads. Nothing here writes to Merit or changes '
             'a record.',
        points=('Pick the rigs and press Read',
                'The strip: every job owed, and how many joints owe it',
                'Narrow by condition, by how far ahead "soon" reaches, by '
                'month or by Merit\'s own figures',
                'Look at the fleet as a rack, a table or a timeline',
                'Pick a joint to see its record, its lines and its '
                'inspections',
                'Export a workbook'),
    ),
    Step(
        section='Read',
        title='Pick the rigs',
        target='.ws-picker',
        body='Opens a list of every rig, searchable as you type. Tick the '
             'ones you want; "Select all" and "Clear" are at the foot, with '
             'how many are picked. The button says None, one rig\'s name, '
             '"3 of 52" or "All 52".',
        points=('After a read each rig in the list shows how many joints were '
                'read off it',
                'Unticking a rig that was read takes it off the card at '
                'once; ticking a new one needs a Read to fetch it',
                'Merit\'s own figures follow the rigs picked by themselves'),
    ),
    Step(
        section='Read',
        title='Read',
        target='.ws-head-right .ws-btn.go',
        body='Asks Merit for every joint and every inspection and assessment '
             'record on the picked rigs. A thin line runs across the top of '
             'the card while it waits. Afterwards the left of this row says '
             'how many rigs and joints were read.',
        points=('Anything that went wrong stays on the card until the next '
                'read, with "Try again" where trying again can help',
                '"Some of this read is missing" means Merit counted more than '
                'it handed over, so every count is too low. Read again '
                'before working from it',
                'Joint lengths and buoyancy are fetched in the background '
                'after the read and appear as they land'),
    ),
    Step(
        section='Read',
        title='Export a workbook',
        target='.ws-head-right .ws-btn.quiet',
        absent=AFTER_READ,
        body='Downloads an Excel workbook of what was read. It writes '
             'nothing to Merit.\n\n'
             'It holds every joint on every rig read in the last Read, not '
             'just what the strip, the condition chips or the timeline are '
             'showing; its first sheet says so.',
        points=('What this is: when it was written, the rigs and how many '
                'joints',
                'Joints: every joint with its certificate, next inspection, '
                'state, condition and how each stands',
                'Everything to do: every job owed, latest first',
                'Not moving: records that have stalled, only when there are '
                'any'),
    ),
    Step(
        section='Read',
        title='Merit\'s filters',
        target='.ws-link-row',
        absent=AFTER_READ,
        body='Opens the filters Merit\'s own dashboard sends. Left alone, '
             'this page asks Merit exactly what Merit asks itself. They '
             'change what Merit\'s six figures count, and the figures are '
             'asked for again by themselves; the rack, table and timeline '
             'are not narrowed by them.',
        points=('Condition 0 to 5. 0 is "Access not permitted": the part was '
                'not reached, which is not a good grade. Empty counts every '
                'condition',
                'Riser state: Merit\'s own set is everything bar Scrapped and '
                'Not in Program',
                'Inspection type: Major, Annual, Ad Hoc. Empty means every '
                'type',
                'Records submitted after, Certificates expiring before: empty '
                'means no limit',
                'Current assessments: off, as Merit sends it',
                'What has been moved off Merit\'s defaults is listed beside '
                'the button, with "reset" to go back'),
    ),
    Step(
        section='What is owed',
        title='The jobs owed',
        target='.ws-strip',
        body='After a read, one segment per kind of job, with how many joints '
             'owe it. Click a segment to keep only those joints everywhere '
             'on the card; click it again to show them all.',
        points=('Certificate expired or expiring',
                'Major, Annual, or plain Inspection due (past its date) or '
                'soon (within the horizon)',
                'Assessment due, and Unfinished record',
                '"Settled, nothing owed" for the rest',
                'A joint owing two jobs is counted under both, so the '
                'segments add up to more than the fleet',
                'A joint not fit to return is owed an inspection now, '
                'whatever its date says',
                'A segment at 0 cannot be clicked'),
    ),
    Step(
        section='Narrow',
        title='Condition, and what counts as soon',
        target='.ws-filter-left',
        body='The chips 1 to 5 are the joints\' overall condition, each with '
             'how many joints carry it. Click one to keep only that '
             'condition; click it again to clear. 1 is no damage and 5 is '
             'severe; hover a chip for its words.',
        points=('"Soon is within N days" sets how far ahead counts as due '
                'soon, 1 to 365, 60 to begin with',
                'Type a number and press Enter or click away; the strip and '
                'the summary move with it'),
    ),
    Step(
        section='Narrow',
        title='Toggles, order and views',
        target='.ws-filter-right',
        body='The right of the filter bar decides which joints show, in what '
             'order and how.',
        points=('Not fit to return: only joints that cannot go back to '
                'service',
                'reset, once something is narrowed: clears the strip, '
                'condition, month, Merit figure and "Not fit to return". '
                'Merit\'s filters are left as they are',
                'By joint number or By urgency, soonest due first',
                'Rack or Table',
                'Split by rig groups the table by rig, with a count of what '
                'each owes'),
    ),
    Step(
        section='Panels',
        title='Three panels, folded away',
        target='.ws-discs',
        body='Reference you need now and then, closed until you open it. '
             'Each button opens or closes its own panel.',
        points=('Inventory by condition: every joint read, counted by state '
                'and condition, the colour saying how bad and the shade how '
                'many. Clicking a cell marks it with a chip beside the '
                'buttons; its × clears it',
                'Merit\'s numbers: Merit\'s own six figures',
                'What the joints show: the key to the drawing'),
    ),
    Step(
        section='Panels',
        title='Merit\'s own numbers',
        target='.ws-numbers',
        absent='Appears after a read, once "Merit\'s numbers" is opened.',
        body='The six figures as Merit counts them, asked of Merit rather '
             'than worked out here, so they match what a customer sees in '
             'Merit. Click one to show the joints behind it in the table, '
             'and again to show the whole fleet.',
        points=('Assessments: New and draft, Pending, Due',
                'Inspections: Draft, Pending, Due',
                'Opening the panel starts fetching the joints behind each '
                'figure. One not fetched yet says "opening…" on the first '
                'click, and the next click shows its joints',
                'Draft and pending figures count records; the line says how '
                'many joints those sit on',
                'A chip above the fleet names the figure being shown; its × '
                'shows the whole fleet again',
                'A figure of 0 cannot be opened. If the rigs or filters have '
                'changed since, a line says these are the last read\'s '
                'figures'),
    ),
    Step(
        section='Panels',
        title='How to read a joint',
        target='.ws-key',
        absent='Appears after a read, once "What the joints show" is opened.',
        body='Every joint on the card is drawn as its flange, seen down the '
             'bore. The key draws one, names its lines and lists what every '
             'colour means.',
        points=('Ring colour: the stage the joint is at',
                'Middle number: its overall condition, ? where none is known',
                'Blue collar: it has buoyancy. Bare means a pup joint',
                'Dashed red ring: not fit to return to service',
                'The lines: Choke, Kill, Booster, Hydraulic 1 and 2',
                'Stages: Inspection due, Inspection under way, Assessment '
                'due, Assessment under way, Certificate due, Nothing due'),
    ),
    Step(
        section='Timeline',
        title='When each joint next needs something',
        target='.ws-when',
        body='One lane per rig and one column per month, eighteen months '
             'ahead, with an "overdue" column first. Each pip is a joint in '
             'the month its next inspection falls due, coloured by stage '
             'with its condition on it.',
        points=('Click a month heading to keep only that month; "overdue" '
                'keeps only the late ones. Click it again to clear',
                'A crowded month shows +N; click it to open the month out',
                'Hover a pip for the joint, its stage, condition and date; '
                'click it to pick the joint'),
    ),
    Step(
        section='Timeline',
        title='The fleet as at a date',
        target='.ws-asof',
        body='"Overdue" depends on the day you ask. This is that day: today '
             'to begin with. Drag the slider, from a year back to two years '
             'ahead, or use the jumps, and every joint on the card is placed '
             'again as it will stand then.',
        points=('Jumps: -1 yr, -1 qtr, Today, +1 qtr, +6 mo, +1 yr',
                'Moving it asks Merit for nothing; it works on what was read'),
    ),
    Step(
        section='The fleet',
        title='The fleet as a rack',
        target='.ws-fleet',
        body='After a read, one shelf per rig with every joint drawn as its '
             'flange, in joint-number or urgency order. Hover a joint for its '
             'number, stage and condition; click it to pick it. The heading '
             'says how many joints are shown and how many jobs they owe.',
        points=('Each shelf says how many joints it holds and how many owe '
                'something',
                'When the filters leave nothing, "Clear all filters" puts '
                'everything back'),
    ),
    Step(
        section='The fleet',
        title='The fleet as a table',
        target='.ws-table',
        absent='Appears after a read, with Table chosen in the filter bar.',
        body='Every joint on one line. Click a row to pick the joint.',
        points=('Joint, Rig, Condition, Waiting on, Next due, Type, Due in',
                'Due in counts days, "d over" when late, "not set" with no '
                'date',
                'Click a heading to sort by it, again to reverse, and a third '
                'time to go back'),
    ),
    Step(
        section='The rail',
        title='The fleet, as filtered',
        target='.ws-summary',
        body='With no joint picked the right-hand rail adds up whatever the '
             'filters leave: how many joints owe work, then a few counts '
             'under it.',
        points=('Overdue, and due within the "soon" horizon',
                'Condition N or worse: click the numeral to step it 1 to 5',
                'Not fit to return',
                'What needs doing: the next jobs by joint, most overdue '
                'first. Click one to pick that joint; "and N more" opens the '
                'whole list in the table, most urgent first'),
    ),
    Step(
        section='The rail',
        title='One joint in full',
        target='.ws-picked',
        absent=AFTER_PICK,
        body='The rail turns into the picked joint: its name, condition and '
             'rig, the stage it is at in words, and its facts. The × clears '
             'it and brings the summary back.',
        points=('Length, Buoyancy and State. Length and buoyancy are fetched '
                'from Merit when the joint is picked; a grey bar means still '
                'on its way',
                'Why it is not fit to return, where it is not',
                'Serial, Certificate, Next due, Last major, Last annual'),
    ),
    Step(
        section='The rail',
        title='The joint drawn large',
        target='.ws-shape',
        absent=AFTER_PICK,
        body='The flange with a reading on each line. The switch under it '
             'changes what the numbers are: the worse end, the box end, the '
             'pin end, or remaining life in years.',
        points=('Worst, Box, Pin: the condition of each line',
                'Life: years left on each line; lines never scanned are named '
                'underneath',
                'Click a line, or the middle, to open the record behind it: '
                'the newest inspection for a condition, the assessment for a '
                'remaining life, opened at that part'),
    ),
    Step(
        section='The rail',
        title='Inspections and assessments',
        target='.ws-records',
        absent=AFTER_PICK,
        body='Every inspection and assessment on the joint, newest first, '
             'with its type, who raised it, its state and date. Click one to '
             'open the record.',
        points=('The record opens photographs first, then its readings, with '
                'the inspector, who approved it, the date and the rig',
                '"Compare with previous" puts the joint\'s earlier inspection '
                'beside it; greyed where there is none',
                'An assessment shows the next inspection due, the major '
                'cycle, summary conditions and notes, and a link to the '
                'inspection it was decided on',
                'The coloured edge sets rejected records, and draft, pending '
                'or new ones, apart from the rest'),
    ),
    Step(
        title='That\'s the page',
        body='Pick the rigs and press Read to start. The "Take the tour" '
             'button by the page title brings this back whenever you want '
             'it.',
    ),
)
