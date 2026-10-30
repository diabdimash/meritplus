"""
The guided tour of the Bolts & Inserts page, step by step; see ui/tour.py.

The page has two halves behind one switch. The Inspections half is what a
new person sees, so its steps light it straight away; the Assets half is
built underneath and hidden, so its steps say where the switch is when the
tour is taken on the other half. The results on either side only exist after
a read, and those steps say so.
"""

from ui.tour import Step

AFTER_FIND = 'Appears after "Find inspections" has finished.'
ASSETS = ('Shown when the switch at the top of the page is on Assets.')
INSPECTIONS = ('Shown when the switch at the top of the page is on '
               'Inspections.')
AFTER_SHEET = ('Appears on the Assets side once the assets are read and a '
               'filled sheet has been brought back.')

STEPS = (
    Step(
        title='Delete inspections, or edit assets from a sheet',
        body='Two jobs on bolts and inserts that Merit only does one record '
             'at a time. Inspections: name a group of them precisely, then '
             'delete it. Assets: change fields on many of them at once from '
             'a spreadsheet.\n\n'
             'Both of them write to Merit. Deleting cannot be undone, and a '
             'change to an asset is saved straight into Merit, so each ends '
             'with you typing the number back before anything is sent. '
             'Finding, reading and exporting only read.',
        points=('Choose the rigs and the dates',
                'Narrow the group by status, kind, type, person and serial',
                'Find the inspections, check the rows, untick any to keep',
                'Delete, after typing the number back',
                'Or, on the Assets side: read the assets, fill in a sheet, '
                'bring it back and apply it'),
    ),
    Step(
        section='The two halves',
        title='Inspections or Assets',
        target='.bi-modes',
        body='The switch chooses which half of the page you are working in. '
             'Inspections is for deleting inspections; Assets is for '
             'changing the bolts and inserts themselves. Switching keeps '
             'what each half was doing, so you can go back and forth '
             'without losing anything.',
        points=('Start over appears on the right of this row once something '
                'has been found or read',
                'Start over clears only the half that is showing, and stops '
                'a delete or a change that is running first',
                'A run that is stopped finishes the request already sent; '
                'what was done by then stays done'),
    ),
    Step(
        section='Which inspections',
        title='Choose the rigs',
        target='[data-tour="bolts-rigs"]',
        elsewhere=INSPECTIONS,
        body='Type in the box to find a rig and tick it. Each chosen rig '
             'shows as a chip; its × takes it off again. Under the Find '
             'button the page then says roughly how many inspections those '
             'rigs hold, from one small count asked of Merit.',
        points=('Several rigs can be done in one go',
                'Changing the rigs throws away what was found, and anything '
                'you had unticked, so the rows always belong to the rigs '
                'named here',
                'The panel heading counts the rigs chosen'),
    ),
    Step(
        section='Which inspections',
        title='Inspected between',
        target='[data-tour="bolts-dates"]',
        elsewhere=INSPECTIONS,
        body='Type a date in either box or pick one from the calendar icon. '
             'Both ends are included. Leave both empty for any date, or use '
             'a preset: Any date, Last 30 days, Last 12 months or Last 3 '
             'years.',
        points=('Dates narrow what was found here. They never ask Merit '
                'again, so changing them is instant',
                'An inspection with no date is never in the group, with a '
                'range or without one. The line under the presets says how '
                'many were left out that way'),
    ),
    Step(
        section='Narrow the group',
        title='Leave out by status, kind, type or person',
        target='[data-tour="bolts-narrow"]',
        elsewhere=INSPECTIONS,
        body='Every chip starts in. Click one to leave everything carrying '
             'it out of the group; click it again to put it back. "all" '
             'beside a heading puts that whole heading back.',
        points=('Status: Draft, Pending, Confirmed, Rejected',
                'Kind: Bolt or Insert',
                'Inspection type and Created by are filled in from what a '
                'find brings back',
                'After a find each chip carries how many inspections have it',
                'The panel heading says "everything", or how many things are '
                'narrowed',
                'Any change here puts back the rows you had unticked by hand, '
                'because the group has changed shape'),
    ),
    Step(
        section='Narrow the group',
        title='Serial begins with',
        target='[data-bi-serial]',
        elsewhere=INSPECTIONS,
        body='Keep only the inspections whose serial starts with what you '
             'type. Separate several with commas, as in "PE 42, IN 10". '
             'Case and spaces are ignored, so "pe42" finds "PE 42-015". '
             'Leave it empty for every serial.',
    ),
    Step(
        section='Find',
        title='Find inspections',
        target='[data-tour="bolts-find"]',
        elsewhere=INSPECTIONS,
        body='Reads every bolt and insert inspection on the chosen rigs from '
             'Merit, once. Finding deletes nothing. Everything after it -- '
             'dates, narrowing, sorting, unticking -- is worked out on this '
             'page without asking Merit again.',
        points=('Greyed until a rig is chosen',
                'Says "Find again" after the first find; press it to see '
                'what the rigs hold now'),
    ),
    Step(
        section='Results',
        title='What the group holds',
        target='.bi-breaks',
        absent=AFTER_FIND,
        body='Four breakdowns of the group as the dates and the narrowing '
             'leave it: by rig, by kind, by inspection type and by status. '
             'Read them before deleting; a status or a rig you did not '
             'expect shows up here first.',
    ),
    Step(
        section='Results',
        title='Every row in the group',
        target='.bi-rows',
        absent=AFTER_FIND,
        body='One row per inspection, every one drawn however many there '
             'are. Click a column heading to sort by it, and again to turn '
             'it round. Newest first to begin with.',
        points=('Inspected, Rig, Serial, RFID, Kind, Type, Status, Created by',
                'The search box above finds a serial, RFID, rig, person or '
                'date. It only changes what is shown, never what will be '
                'deleted',
                'The foot says how many rows there are'),
    ),
    Step(
        section='Results',
        title='Untick rows to keep them',
        target='.bi-rhead .bi-tick',
        absent=AFTER_FIND,
        body='A ticked row will be deleted. Untick one to leave it alone; it '
             'stays on the list, struck through. The tick in the heading '
             'leaves every row out, or puts them all back.',
        points=('"Put N back" appears in the panel heading once something is '
                'left out',
                'Changing the dates or the narrowing puts every row back'),
    ),
    Step(
        section='Results',
        title='The number, and the whole-list check',
        target='[data-tour="bolts-results"] .bi-bar',
        absent=AFTER_FIND,
        body='The big number is how many inspections are in the group now, '
             'after anything unticked. It is the number the delete button '
             'carries and the one you will type.\n\n'
             'Merit hands its answer over a page at a time, and the page '
             'checks it got every page. If Merit did not confirm the list is '
             'whole, the number says how many arrived, a warning says why, '
             'and Delete is not offered at all, only "Read it again".',
        points=('Deleting part of a group and calling the rig clean is the '
                'one outcome this page refuses to risk',),
    ),
    Step(
        section='Results',
        title='Export these rows',
        target='[data-bi-export]',
        absent=AFTER_FIND,
        body='Downloads the ticked rows of the group as an Excel workbook, '
             'to keep a record of what is about to go or to check it with '
             'somebody first. It writes nothing to Merit.',
        points=('Inspected, Site, Serial, RFID, Kind, Inspection, Status, '
                'Created by, Confirmed by and the Merit id',),
    ),
    Step(
        section='Delete',
        title='Delete, with the number typed back',
        target='[data-bi-delete]',
        absent='Appears after a find, when Merit has confirmed the list is '
               'whole.',
        body='Deletes the inspections in the group from Merit, for good. '
             'This cannot be undone.\n\n'
             'The button opens a check first. It says in one sentence what is '
             'about to go, with every choice the group was made with, and how '
             'many rows were left out by hand. Type the number back exactly '
             'and only then does the delete button come alive.',
        points=('Commas in the number are fine: 1,204 or 1204',
                'Cancel closes it and nothing is sent'),
    ),
    Step(
        section='Delete',
        title='While it deletes, and after',
        target='[data-tour="bolts-results"] .bi-stats',
        absent='Appears once a delete has been started.',
        body='Inspections are deleted one at a time, with a bar and the '
             'counts moving: deleted, refused, to go and roughly how many '
             'minutes are left. Anything Merit refuses is listed with '
             'Merit\'s own reason.\n\n'
             'Stop ends the run after the inspection being deleted; what was '
             'deleted by then stays deleted.',
        points=('Afterwards: how many were deleted, refused, not attempted, '
                'and how many undated ones were left untouched',
                'Every deletion is written to the server log with its id, '
                'serial and rig',
                'The page does not assume the rig is clear: Find again shows '
                'what Merit holds now'),
    ),
    Step(
        section='Assets',
        title='Choose the rigs and read the assets',
        target='[data-tour="bolts-assets-rigs"]',
        elsewhere=ASSETS,
        body='Choose the rigs, then "Read the assets" reads every bolt and '
             'insert on them from Merit. Reading changes nothing. The right '
             'hand side then says how many assets there are, bolts and '
             'inserts counted apart.',
        points=('If a sheet is already in hand, choosing the rigs reads them '
                'straight away',
                'Changing the rigs throws away what was read',
                'If Merit did not confirm every asset arrived, a warning says '
                'so and nothing can be applied until a read completes, '
                'because a sheet against half a list edits the wrong half '
                'of a rig'),
    ),
    Step(
        section='The sheet',
        title='Get a sheet',
        target='[data-tour="bolts-sheet"] .ba-acts',
        elsewhere=ASSETS,
        body='Two downloads, neither of which writes anything. "These N '
             'assets" appears after a read: one row per asset, with its '
             'serial, rig and what the read already knows filled in. "Blank, '
             'with the columns" is the headings only.',
        points=('The second row of the sheet says what each column takes',
                'Columns: Kind, Marking, RFID, Material, Riser manufacturer, '
                'Riser model, Manufactured, Part number, Heat number, '
                'Coating, Colour, Min and Max hardness, Hardness units, '
                'Nominal diameter and length, Flange position, Tag two, '
                'Status',
                'The steps are numbered and tick themselves off as they are '
                'done'),
    ),
    Step(
        section='The sheet',
        title='Fill in what should change',
        target='.ba-rules',
        elsewhere=ASSETS,
        body='This part happens in Excel. Put the serial in the first '
             'column and only what should change in the others.',
        points=('Serial says which asset a row is about; the sheet never '
                'changes a serial',
                'A blank cell leaves that field as it is',
                'A cell holding just - clears the field',
                'A cell that already says what Merit holds is not a change',
                'The Site column, and any column this page does not know, '
                'is ignored and named when the sheet comes back'),
    ),
    Step(
        section='The sheet',
        title='Bring it back',
        target='[data-ba-pick]',
        elsewhere=ASSETS,
        body='Choose the filled .xlsx. It is matched to the assets read, by '
             'serial, and each matched asset is then read in full from Merit '
             'to compare against. That is still only reading.',
        points=('Under the button: the file, how many rows have something '
                'to change, which columns are being filled in and which are '
                'ignored',
                'Rows with no serial are skipped, and cells that could not '
                'be read are counted',
                'The sheet needs a Serial column; one without it is refused '
                'and the page says why',
                'Brought back with rigs chosen but not yet read, it starts '
                'the read itself'),
    ),
    Step(
        section='The sheet',
        title='What the sheet asks',
        target='[data-tour="bolts-assets-results"] .bi-sentence',
        absent=AFTER_SHEET,
        body='One sentence says how many changes, on how many assets, to '
             'which fields, on which rigs. Under it is one line per change: '
             'serial, rig, field, what Merit holds now and what it becomes.',
        points=('Rows that already match Merit, serials that are not assets '
                'on these rigs and serials that name more than one asset are '
                'said under the sentence',
                '"Not used, and why" at the foot lists each one by its line '
                'on the sheet'),
    ),
    Step(
        section='The sheet',
        title='Untick changes to leave them out',
        target='.ba-head',
        absent=AFTER_SHEET,
        body='Every change starts ticked. Untick a line to leave that one '
             'change out; the tick in the heading leaves them all out or '
             'puts them all back. The number on the bar below counts the '
             'assets still to change.',
        points=('"Put N back" appears once something is left out',
                'The search finds a serial, field or value. It only changes '
                'what is shown, never what will be written'),
    ),
    Step(
        section='Apply',
        title='Change the assets in Merit',
        target='[data-ba-apply]',
        absent=AFTER_SHEET,
        body='Writes the ticked changes to Merit. It stays greyed unless the '
             'read was whole. The check before it repeats the sentence and '
             'asks you to type the number of assets (not changes) back.\n\n'
             'Each asset is then read fresh, changed on a full copy, saved '
             'and read back. If anything moved that was not asked for, the '
             'run stops on that asset and nothing further is sent.',
        points=('There is no undo here. The workbook of what changed keeps '
                'every field\'s value from before',),
    ),
    Step(
        section='Apply',
        title='While it changes, and after',
        target='[data-tour="bolts-assets-results"] .bi-stats',
        absent='Appears once a run of changes has been started.',
        body='The counts move as each asset is done: changed and checked, '
             'not changed, to go. Stop ends it after the asset in hand.\n\n'
             'Afterwards the page says how many were changed and checked, how '
             'many were not and why: refused by Merit, not given back to '
             'check, or saved with something else moving too.',
        points=('"Download what changed": serial, site, field, before, after, '
                'result and note for every change',
                'Every change is also written to the server log',
                'Read again to see what the assets hold now'),
    ),
    Step(
        title='That\'s the page',
        body='Choose a rig and press "Find inspections" to start, or flip '
             'the switch to Assets to work from a sheet. Nothing is deleted '
             'or changed until you have typed the number back. The "Take the '
             'tour" button by the page title brings this back whenever you '
             'want it.',
    ),
)
