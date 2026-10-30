"""
The guided tour of the databook uploader, step by step; see ui/tour.py.

The three bands, the table, the filing panel and the runs list are all drawn
on arrival. The table's rows only exist once files have been dropped in, so
those steps say so when they are taken on an empty page.
"""

from ui.tour import Step

AFTER_DROP = 'Appears once data books have been dropped in above.'

STEPS = (
    Step(
        title='File data books against their joints',
        body='Takes a rig\'s data books as PDFs, works out which joint each '
             'one is about, shows you what it decided and why, and then files '
             'the ones you tick in Merit against those joints.\n\n'
             'This page writes to Merit. Nothing is sent until you press '
             '"File in Merit" and say who is filing.',
        points=('Choose the rig',
                'Drop in the PDFs, or a zip of them',
                'Check the joint each file was matched to, and correct any',
                'File the ticked ones in Merit',
                'The numbered circles fill in as each part is done'),
    ),
    Step(
        section='Which rig',
        title='Choose the rig',
        target='[data-tour="db-rig"]',
        body='Type to find the rig and pick it. The page then reads every '
             'joint on that rig from Merit, and those joints are the only '
             'answers a file can be matched to.',
        points=('The line underneath says how many joints were found, or why '
                'the rig could not be read',
                'One rig at a time. Choosing another reads its joints and '
                'matches the files already listed again',
                'Until a rig is chosen, files are listed but not matched'),
    ),
    Step(
        section='The data books',
        title='Drop the files in',
        target='.drop-zone',
        body='Drag PDFs onto the box, or click it to browse. They are taken '
             'as soon as they arrive; there is no separate upload button.',
        points=('Named however they came: the name does not have to follow '
                'any pattern',
                'A zip is opened and every PDF in it is taken, so a whole rig '
                'can be dropped at once. Its folders are ignored',
                'Files from a zip are listed by their path inside it, so two '
                'folders each holding "Data Book.pdf" stay two rows',
                'A zip with no PDFs in it is said so, and adds nothing',
                'Every new file starts ticked'),
    ),
    Step(
        section='The data books',
        title='Which kind of data book',
        target='[data-tour="db-type"]',
        body='What Merit is told these are. Merit keeps the three kinds apart '
             'and counts them separately, so pick the one that is true.',
        points=('Riser Data Book: the ordinary kind, and what the page starts '
                'with',
                'Re-Manufacture Data Book',
                'Bolt / Insert Data Book',
                'Applies to every file in a filing run, and is remembered for '
                'next time'),
    ),
    Step(
        section='The data books',
        title='Look inside the file',
        target='[data-tour="db-inside"]',
        body='On to start. When a file\'s name names no joint on the rig, '
             'its first five pages are read for one instead, so a file called '
             'Scan_0042 can still be identified from its cover.',
        points=('Slower, and the only thing that works on a set not named '
                'after its joints',
                'Turned off, only the file names are looked at',
                'Changing it affects the next match; press "Match again" to '
                'apply it to files already listed'),
    ),
    Step(
        section='Check',
        title='The data books list',
        target='[data-tour="db-table"]',
        body='One row per file, with what it was matched to. The count in the '
             'heading says how many files there are, how many are ticked when '
             'not all of them are, and how many have no joint yet.',
    ),
    Step(
        section='Check',
        title='Each file, and why',
        target='.sheet-row',
        absent=AFTER_DROP,
        body='Read across a row to check the match before anything is filed.',
        points=('File: the name it arrived with. "another file matched this '
                'joint too" warns that two files claim one joint',
                'How it was matched: the serial or joint number found and '
                'where, such as "the filename" or "page 2"',
                'In amber, "names more than one joint": nothing is guessed, '
                'so choose the right one yourself',
                '"no joint on this rig is named in the file": choose it '
                'yourself or remove the file',
                'Status: Ready, a dash when there is no joint, a spinner '
                'while filing, Filed, or Merit\'s reason for refusing it',
                'The × at the end takes the file off this list. It never '
                'touches Merit'),
    ),
    Step(
        section='Check',
        title='Correct a joint',
        target='.sheet-row .sheet-cell',
        absent='Appears once a rig is chosen and data books have been '
               'dropped in.',
        body='The Joint box on each row. Every joint on the rig is offered, '
             'as joint number and serial; type to narrow it. A match can be '
             'wrong as well as missing, so any row can be changed.',
        points=('A joint you choose is shown as matched by "what you chose"',
                'Before a rig is chosen the box reads "choose a rig first"'),
    ),
    Step(
        section='Check',
        title='Tick what to file',
        target='.sheet-head',
        absent=AFTER_DROP,
        body='Only ticked rows are filed. The tick in the heading ticks every '
             'row or none; untick a row to hold it back.',
        points=('A ticked row with no joint is not filed',
                'A row already filed is not filed again'),
    ),
    Step(
        section='Check and file',
        title='Messages, Match again and Clear',
        target='[data-tour="db-actions"]',
        body='The line at the top says what just happened: files added, how '
             'many were matched, or what went wrong. A spinner shows while '
             'matching or filing runs.',
        points=('Match again: looks for every file\'s joint afresh, reading '
                'inside when that is on. Joints you chose by hand are worked '
                'out again too',
                'Clear: takes every file off the list. Nothing in Merit is '
                'touched'),
    ),
    Step(
        section='Check and file',
        title='File in Merit',
        target='[data-tour="db-file"]',
        body='Files every ticked row that has a joint and is not yet filed; '
             'the button says how many. It stays grey until there is one.',
        points=('Refused while two files claim the same joint: remove one, '
                'or change its joint, first',
                'Each file goes on its joint in Merit as a library document '
                'of the kind chosen above, numbered with its file name '
                'less the .pdf',
                'A data book is filed with no expiry date and is not marked '
                'as the certificate in force',
                'Filing writes to Merit; this page has no way to take a filed '
                'data book back off',
                'A refused file stays ticked and is tried again the next '
                'time you press it'),
    ),
    Step(
        section='Check and file',
        title='Say who is filing',
        body='Pressing "File in Merit" opens a short box before anything is '
             'sent. It shows which kind the files go in as, and asks for '
             'the name Merit records as having issued them.',
        points=('The name is remembered, so it is filled in next time',
                'It has to be filled in; filing does not start without it',
                'Cancel or × closes it with nothing sent',
                '"File N in Merit" in the box starts the run'),
    ),
    Step(
        section='Runs',
        title='What was filed',
        target='[data-tour="db-runs"]',
        body='Each filing run you have started in this session, with how it '
             'went.',
        points=('Its name says how many data books were sent',
                'Underneath: the file being sent while it runs, then "N '
                'filed", with "M refused" when Merit turned any down, or the '
                'reason a run failed',
                'Green tick: done. Red cross: failed. Arrows: still running. '
                'Clock: waiting to start'),
    ),
    Step(
        title='That\'s the page',
        body='Choose a rig, drop in its data books, check every row, then '
             'press "File in Merit". The "Take the tour" button by the page '
             'title brings this back whenever you want it.',
    ),
)
