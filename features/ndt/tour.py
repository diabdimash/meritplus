"""
The guided tour of the NDT File Loader, step by step; see ui/tour.py.

Most of the page only exists once files have been read, and the filing panel
only does anything once a rig is chosen too, so those steps say what brings
their part up when the tour is taken on an empty page.

A few targets name a second selector after a comma. The browser lights the
first of them that is on screen, so a step about the drop target lights the
whole "The files" card once the target has stood down after a drop.
"""

from ui.tour import Step

AFTER_DROP = 'Appears once a campaign folder has been dropped and read.'

#: The three settings live in a fold that starts shut.
IN_SETUP = ('Inside "How to read them" in the rail, which appears once '
            'files are read. Click its heading to open it.')

STEPS = (
    Step(
        title='Sort an NDT campaign onto its joints',
        body='An NDT campaign comes back as hundreds of scan files in '
             'whatever folders the crew made. This page reads their names, '
             'sorts every file onto the riser joint and tube it belongs to, '
             'and shows which joints are finished. Then it files the scans '
             'onto those joints\' inspections in Merit.\n\n'
             'Reading, sorting, correcting and exporting never write to '
             'Merit. Only sending, removing and confirming do, and each '
             'happens only when you press its button.',
        points=('Choose the rigs the campaign was run on',
                'Drop the campaign folder, or bring back a list of paths '
                'in a spreadsheet',
                'Check how the names were read, and put right anything '
                'read wrongly',
                'See which joints are finished, tube by tube, and export '
                'them to Excel',
                'Tick the joints to file, send them to Merit, and confirm'),
    ),
    Step(
        section='Which rigs',
        title='Choose the rigs',
        target='[data-tour="ndt-rigs"]',
        body='Type in the box to find a rig and click it in the list. Each '
             'chosen rig shows as a chip; its × takes it off again. Every '
             'joint Merit holds on these rigs is read, and the filenames '
             'are matched against them.',
        points=('Joints are read in every state, scrapped and out of '
                'program included, so an old scan still finds its joint',
                'Changing the rigs reads the joints again from scratch: a rig '
                'taken off stops being matched against',
                'Once a rig has been read, its joint count shows beside it in '
                'the list, and the line under the box says how many joints '
                'were read',
                'Without a rig the files are still read and counted, but '
                'nothing is matched to Merit and nothing can be filed'),
    ),
    Step(
        section='The files',
        title='Drop the campaign folder',
        target='.ndt-drop, [data-tour="ndt-files"]',
        body='Drag the whole folder here, subfolders and all, or use '
             '"Choose a folder" or "Choose files". Only the names and sizes '
             'are read; nothing is uploaded at this point.',
        points=('.scn and .wld files are scans, .csv files are data exports',
                'Several drops add up. A path already read is not counted '
                'twice, and the card says how many were already seen',
                'Once read, the card shows how many files, their total size, '
                'how many folders and when. Check the size against the '
                'folder: a half-copied campaign shows up here first',
                '"Start again" forgets the files and every correction. The '
                'rigs and the reading settings stay',
                'The browser keeps hold of the dropped files until the tab is '
                'closed. They are what gets sent to Merit later'),
    ),
    Step(
        section='The files',
        title='Or start from a spreadsheet',
        target='[data-ndt-fromxl], [data-tour="ndt-files"]',
        body='"From a spreadsheet" reads a workbook exported from this page, '
             'or the empty template, instead of a folder. Put one path per '
             'row in the Path column of its Files sheet.',
        points=('Takes .xlsx and .xlsm files',
                'Where the Joint or Line column disagrees with what the path '
                'says, it is taken as a correction',
                'Rows without a path are skipped, and the page says how many',
                'A workbook holds names, not files. It can be read, corrected '
                'and exported, but filing to Merit needs the folder dropped'),
    ),
    Step(
        section='Reading the names',
        title='How a filename is read',
        body='The filename is the record. A name like '
             'CLIENT-RIG-JOINT-MW.scn says which joint it is and which '
             'tube; folders are only looked at when the name cannot say.',
        points=('MW is the main tube, BR the booster (Mud Boost in Merit), '
                'CK the choke line and KL the kill line',
                'GW is a girth weld, taken at BOX, MID or PIN',
                'A scan number such as S2 or SCN2 marks a repeat scan; a name '
                'without one is the first',
                'CAL marks a calibration run, and TEST or ELEM a practice '
                'scan. Both are kept and listed, and neither counts',
                'With no joint in the name, the nearest folder that looks '
                'like one is used. The filename always wins over a folder',
                'A file named like "Girth Weld Report" is taken as the '
                'campaign\'s girth weld report'),
    ),
    Step(
        section='How to read them',
        title='How joints are labelled',
        target='[data-ndt-fold="setup"]',
        absent='Appears in the rail once files are read.',
        body='Every setting here has a working default, so this step starts '
             'done and folded, with what is set written on its heading. '
             'Click the heading to open it.\n\n'
             'The label pattern fixes a whole campaign at once: given one, '
             'every path is searched for that label and nothing else about '
             'the name is used.',
        points=('Type a pattern like AMS-### and press Enter. # is a run of '
                'digits, * any run of letters or digits, the rest is literal',
                'The patterns found in the drop are offered with how many '
                'files carry each. Click one to use it, again to take it off',
                'Files without that label are set aside, where they can be '
                'put right',
                'Left empty, each name is worked out on its own'),
    ),
    Step(
        section='How to read them',
        title='Folders to ignore',
        target='[data-tour="ndt-folders"]',
        absent=IN_SETUP,
        body='The drop as a folder tree. "ignore" on a folder leaves out '
             'everything under it; the number beside each folder is how many '
             'files that would leave out.',
        points=('By the folder\'s place in the tree, not its name: two '
                'folders with the same name are ignored separately',
                'Done before the levels below are worked out, so a stray '
                'folder cannot change what they look like',
                '"use it" puts one folder back, "Use them all again" puts '
                'back every one'),
    ),
    Step(
        section='How to read them',
        title='What the levels are',
        target='[data-tour="ndt-levels"]',
        absent=IN_SETUP,
        body='Each depth of folders, with how many there are and a sample of '
             'their names. Say what a level is when the guess is wrong.',
        points=('Only "the joint" and "the scan type" change how a file is '
                'read, and only when the filename cannot say',
                '"looks like the joints" marks the level the page guessed '
                'names the joints',
                'The day and the project are labels and change nothing'),
    ),
    Step(
        section='The joints',
        title='What is owed',
        target='.ndt-figures',
        body='The counts for the whole campaign, leading with the work left. '
             'A tube only counts when its scan and its data export are both '
             'in.',
        points=('Joints complete: all four tubes have both files',
                'Main tube, Booster, Choke and Kill: how many joints still owe '
                'that tube, or how many are in when none are owed',
                'Girth welds are counted but never owed, because how many a '
                'joint needs cannot be told from a filename',
                'The line underneath checks that every file is against a '
                'joint, in the calibration list or set aside. If it says '
                'files went missing, do not trust the counts'),
    ),
    Step(
        section='The joints',
        title='Every joint, tube by tube',
        target='.ndt-grid',
        body='One row per joint, with a cell for each tube and the girth '
             'welds at the end, so a gap shows without reading anything.',
        points=('S is the scan and D the data export. S2 means two scans '
                'arrived for that tube',
                'Green: scan and export in. Amber: one half owed. Dashed red: '
                'nothing received',
                'BOX, MID and PIN light up where a girth weld scan was taken',
                'The dot before a joint shows the worst of its four tubes',
                'With a rig chosen, a joint is named by its Merit number, and '
                'files typed two ways that reach the same Merit joint become '
                'one row',
                'Click the Joint heading to sort; click it again to turn the '
                'order round'),
    ),
    Step(
        section='The joints',
        title='Open a joint',
        target='[data-ndt-row]',
        absent=AFTER_DROP,
        body='Click a joint\'s name or any of its cells to open it: every '
             'tube and each girth weld place as a row, with the scan file and '
             'data export written out. Click again to close it.',
        points=('BOX, MID and PIN each get a row even when nothing was taken '
                'there',
                'Repeat files are listed dimmed under the one that counts',
                'When the files spelt the joint several ways, the spellings '
                'are listed under the table',
                'An open joint stays open while you make corrections'),
    ),
    Step(
        section='The joints',
        title='Find a joint, or only the unfinished',
        target='[data-ndt-look]',
        absent=AFTER_DROP,
        body='Type a joint as the files wrote it, a Merit number, a serial, '
             'a rig or any part of a filename. "Only unfinished" hides the '
             'complete joints.',
        points=('They only change what is shown. The heading says how many '
                'of the joints are showing',
                'Nothing matching says so in the table, with the search and '
                'the filter still there to undo'),
    ),
    Step(
        section='The joints',
        title='Export to Excel',
        target='[data-ndt-toxl]',
        body='"To Excel" writes what the table shows to a workbook. Before '
             'anything is read the same button is "Excel template", an empty '
             'workbook to fill in by hand.',
        points=('Files sheet: one row per file, with its joint, line, kind, '
                'name, path and size',
                'Joints sheet: one row per joint, with its Merit number, '
                'serial, rig, state, the lines owed and the girth welds',
                'Fill in the Path column of the template and bring it back '
                'through "From a spreadsheet"'),
    ),
    Step(
        section='Corrections',
        title='Change which Merit joint it is',
        target='[data-ndt-riser]',
        absent='Appears once a rig is chosen and files are read.',
        body='Joints are placed by the joint number in their names, matched '
             'against the joints on the chosen rigs (005 and 5 agree). Where '
             'a match is wrong, click the joint\'s number in the table to '
             'choose another.',
        points=('The chooser lists every joint on the chosen rigs, with the '
                'current one lit and the files this joint holds',
                '"Use this joint" files the pile against it whatever the '
                'names say. "Clear" goes back to matching by name',
                'Where several Merit joints share a number and nothing tells '
                'them apart, the joint is left for you to choose'),
    ),
    Step(
        section='Corrections',
        title='Girth weld report',
        target='[data-tour="ndt-welds"]',
        absent=AFTER_DROP,
        body='The campaign\'s girth weld report is one file that goes onto '
             'every joint with a girth weld, so it has a slot of its own '
             'under the table.',
        points=('Found by its name. The heading says how many joints it '
                'would go on',
                '"Not it" takes a file off the slot',
                '"Choose a file" or "Change" picks one from the files nothing '
                'else could read. Choosing one takes off any other'),
    ),
    Step(
        section='Corrections',
        title='What did not count',
        target='[data-ndt-fold="aside"]',
        absent='Appears once files are read, when any of them did not count '
               'towards a joint.',
        body='Every file that counted towards nothing, kept and listed with '
             'the reason. Each tab shows how many it holds.',
        points=('Not on this rig: joints no chosen rig has. "Which joint is '
                'it?" places one; "Not a joint" moves its files to Set aside',
                'Calibration runs: kept because they were in the folder, '
                'never counted',
                'Set aside: files nothing could read, each with why and its '
                'size. "empty" means a file of no bytes'),
    ),
    Step(
        section='Corrections',
        title='Put a file right',
        target='[data-ndt-fix]',
        absent='Appears beside each file in the Set aside and Calibration '
               'runs tabs.',
        body='Opens the file with its folder and why it did not count. '
             'Choose which joint it is and which line, then "Read it '
             'anyway"; or "Leave it out".',
        points=('"Read it anyway" with nothing chosen reads it as its own '
                'name says, for a file set aside over a word like TEST',
                'Corrections are kept apart from the files and applied on '
                'every read, so "Undo" on any one changes the counts back',
                'A bar shows how many have been put right; "Undo all" takes '
                'every correction back'),
    ),
    Step(
        section='File to Merit',
        title='File to Merit',
        target='[data-tour="ndt-tomerit"]',
        absent=AFTER_DROP,
        body='The one part of the page that writes to Merit. Nothing is '
             'filed until you tick joints and press "Send ticked joints".',
        points=('Only major and ad hoc inspections take NDT files',
                'With a rig chosen and files read, Merit is asked by itself. '
                'Each joint is offered its latest major inspection, or its '
                'latest ad hoc when it has no major',
                '"Between dates" looks within two dates instead; press "Find '
                'inspections" once they are set',
                'What each inspection already holds is read in the '
                'background, and the panel says how far it has got'),
    ),
    Step(
        section='File to Merit',
        title='Where each joint goes',
        target='[data-ndt-frow]',
        absent=AFTER_DROP,
        body='One row per joint: how many files, what it still owes, and the '
             'inspection its files would go on. Click the inspection to see '
             'every major and ad hoc inspection on that joint, what each '
             'already holds, and to choose another.',
        points=('"not checked", "NDT empty" or how many files are already in '
                'its NDT section',
                '"3 to send" when the inspection already holds some of the '
                'files by name; "all on it" when it holds every one',
                '"no major or ad hoc inspection" and "not on a chosen rig" '
                'are the two reasons a joint cannot be sent',
                'Unfinished joints can still be filed; what they owe is on '
                'the row'),
    ),
    Step(
        section='File to Merit',
        title='Tick and send',
        target='[data-ndt-send]',
        absent=AFTER_DROP,
        body='Tick the joints to file (the box in the heading ticks every '
             'joint that has somewhere to go and something to send) and '
             'press "Send ticked joints". For each joint, every file is '
             'uploaded, then the inspection is saved with them added to the '
             'main tube\'s NDT section, then submitted for confirming.',
        points=('An inspection is saved only once all of that joint\'s files '
                'got there',
                'A file with the same name as one already on the inspection '
                'is left alone, and a warning names joints going onto '
                'inspections that already hold NDT files',
                'The girth weld report goes on every joint sent that has a '
                'girth weld',
                'Files go from this browser. If the tab was closed or reloaded '
                'since the drop, drop the folder again before sending'),
    ),
    Step(
        section='File to Merit',
        title='While it sends',
        target='.ndt-run',
        absent='Appears while joints are being sent.',
        body='The line says which joint is going, how many files and '
             'megabytes are up, and how fast. Each row then says what came '
             'of it: "filed, waiting to be confirmed", "confirmed", or '
             'Merit\'s reason for refusing.',
        points=('"Stop" stops after the file that is going now',
                'What already went up stays on Merit. The joints not reached '
                'stay ticked, so sending again carries on'),
    ),
    Step(
        section='File to Merit',
        title='Confirm what was filed',
        target='[data-ndt-confirmme]',
        absent='Appears once something filed or removed here is waiting to '
               'be confirmed.',
        body='Filed inspections wait for a second person to confirm them. '
             '"Confirm as me" confirms them under your own sign-in; "Confirm '
             'as someone else" asks for the approver\'s Merit email and '
             'password.',
        points=('The approver\'s sign-in is used once and not stored',
                'It is refused if it is the account that filed the scans'),
    ),
    Step(
        section='File to Merit',
        title='Remove NDT files',
        target='[data-ndt-takeoff]',
        absent=AFTER_DROP,
        body='Takes files back off the inspections. It first lists every '
             'file it would remove, under its joint, and does nothing until '
             'you press "Remove".',
        points=('First, only what this session filed. "Show everything in '
                'NDT" widens it to every file in the NDT section, whoever put '
                'it there',
                'Aimed at the ticked joints, or at every joint when none is '
                'ticked',
                'Each inspection is saved and submitted again, so it needs '
                'confirming again',
                'The files are deleted from the inspection. It cannot be '
                'undone from here'),
    ),
    Step(
        title='That\'s the page',
        body='Choose a rig and drop the campaign folder to start. Your files '
             'and corrections are kept for this browser session, so a '
             'dropped connection does not lose them.\n\n'
             'The "Take the tour" button by the page title brings this back '
             'whenever you want it.',
    ),
)
