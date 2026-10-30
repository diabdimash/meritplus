"""
The guided tour of the Bolts & Inserts page, step by step; see ui/tour.py.

The page has two halves behind one switch. The Inspections half is what a
new person sees, so its steps light it straight away; the Assets steps click
the switch over to Assets and back again, which only changes which half is
showing -- each keeps what it was doing. The results on either side only
exist after a read, so those steps carry an example drawn by the page's own
markup code from made-up inspections and assets, and drawn in the page
itself, in the results column where the real ones will be. The check before
deleting is a window with no place on the page, so it is shown in the card.
"""

import re
from datetime import datetime

from ui.tour import Step

AFTER_FIND = 'Appears after "Find inspections" has finished.'
INSPECTIONS = 'Shown when the switch at the top of the page is on Inspections.'
ASSETS = 'Shown when the switch at the top of the page is on Assets.'
AFTER_SHEET = ('Appears on the Assets side once the assets are read and a '
               'filled sheet has been brought back.')

TO_ASSETS = '[data-bi-mode="assets"]'
TO_INSPECTIONS = '[data-bi-mode="inspections"]'

RIGS = ['Northern Kestrel - Offshore', 'Polar Merlin - Offshore']
SINCE, UNTIL = datetime(2025, 1, 1), datetime(2025, 12, 31, 23, 59, 59)
#: What the example group was narrowed by: confirmed and rejected left out.
OFF = {'status': {'CONFIRMED', 'REJECTED'}, 'kind': set(), 'type': set(),
       'person': set()}
LEFT_OUT = 'tour-3'


def _found():
    from features.bolts import finder
    rows = (
        ('PE 42-015', 'E200 3412 0115', 0, 'Annual', 'DRAFT',
         datetime(2025, 11, 18), 'J. Okafor', 0),
        ('PE 42-021', 'E200 3412 0121', 0, 'Annual', 'PENDING',
         datetime(2025, 11, 18), 'J. Okafor', 0),
        ('IN 10-007', 'E200 5530 0007', 1, 'Visual', 'DRAFT',
         datetime(2025, 9, 2), 'M. Lindqvist', 1),
        ('PE 42-033', 'E200 3412 0133', 0, 'Visual', 'DRAFT',
         datetime(2025, 6, 24), 'M. Lindqvist', 1),
        ('IN 10-012', 'E200 5530 0012', 1, 'Annual', 'PENDING',
         datetime(2025, 3, 11), 'J. Okafor', 0),
    )
    return [finder.Found(
        id=f'tour-{n}', serial=serial, rfid=rfid, site=RIGS[rig],
        site_id=f'rig-{rig}', asset_type=kind, kind=type_, status=status,
        when=when, created_by=who, confirmed_by='')
        for n, (serial, rfid, kind, type_, status, when, who, rig)
        in enumerate(rows, start=1)]


#: The page's own hooks on its rows, ticks and buttons. An example drawn
#: among the real panels must not answer to them: the row search and the
#: heading tick scan the whole document for `data-bi-row`/`data-ba-row`,
#: and a click on a `data-bi-*` button would ask the server to act.
_HOOKS = re.compile(r'\sdata-(?:b[ia]-[\w-]+|hay)(?:="[^"]*")?')


def _quiet(markup: str) -> str:
    """The page's markup without its hooks, and out of the tab order."""
    markup = _HOOKS.sub('', markup)
    return (markup.replace('<button ', '<button tabindex="-1" ')
            .replace('<input ', '<input tabindex="-1" '))


def _results() -> str:
    """
    The right-hand column as a find leaves it: the breakdowns, the rows and
    the bar, each from the page's own markup code, in a column laid out as
    the real one (`bi-col`) lays out its panels.
    """
    from features.bolts import page
    found = _found()
    n_out = 1
    return _quiet(
        '<div class="bi-col">'
        + page._breaks_html(found, RIGS)
        + page._rows_html(page._ordered(found, 'when', True), {LEFT_OUT},
                          'when', True)
        + '<div class="panel w-full">'
        + page._bar_html(len(found) - n_out, n_out, True, len(found), '')
        + '</div></div>')


def _check() -> str:
    from features.bolts import finder, page
    group = [r for r in _found() if r.id != LEFT_OUT]
    said = finder.describe(group, RIGS, SINCE, UNTIL, OFF, (),
                           finder.facets(_found()))
    return ('<div class="ndt-dlg" style="min-width:0">'
            + page._check_html(said, len(group), 1)
            + '<input class="bi-serial" type="text" value="4" style="margin-top:8px" '
              'aria-label="The number, typed back">'
              '<div class="bi-typed ok">That matches. The button below is '
              'live.</div>'
              '<div class="ndt-dlg-acts"><button type="button" '
              'class="ndt-only">Cancel</button><button type="button" '
              'class="ndt-top-btn bi-danger">Delete 4 inspections</button>'
              '</div></div>')


def _plan() -> str:
    from features.bolts import assets, changes, fields, sheet
    by = fields.by_key()
    marking, rfid, material = (by['markinginformation'], by['rfid'],
                               by['boltinsertmaterial'])
    first = changes.Planned(
        serial='PE 42-015', asset_id='tour-a1', site=RIGS[0], line=3,
        asked={}, changes=[
            changes.Change(marking, 'PE42', 'PE 42-015 H'),
            changes.Change(material, '4140', '4340')])
    second = changes.Planned(
        serial='IN 10-007', asset_id='tour-a2', site=RIGS[0], line=4,
        asked={}, changes=[changes.Change(rfid, '', 'E200 5530 0007')])
    same = changes.Planned(
        serial='PE 42-021', asset_id='tour-a3', site=RIGS[0], line=5,
        asked={}, nothing_to_do=True)
    plan = changes.Plan(matched=[first, second, same],
                        unmatched=[sheet.Row(6, 'PE 99-001')])
    gone = {changes.mark(first, first.changes[1])}
    wanted = changes.without(plan, gone)
    names = ['Northern Kestrel']
    # What was read, 26 bolts and 12 inserts, above what the sheet asks.
    read = [{'assetType': 0}] * 26 + [{'assetType': 1}] * 12
    return _quiet(
        '<div class="bi-col">'
        + assets._summary_html(read, names, True, '')
        + '<div class="panel w-full">'
        + assets._plan_body_html(
            plan, wanted, names, assets._plan_lines(plan, gone),
            assets._plan_notes(plan, sheet.Read(True)), False, len(gone))
        + '<div>' + assets._plan_bar_html(len(wanted.to_do), len(gone), True)
        + '</div></div></div>')


RESULTS = '[data-tour="bolts-results"]'
ASSET_RESULTS = '[data-tour="bolts-assets-results"]'


STEPS = (
    Step(
        title='Delete inspections, or edit assets from a sheet',
        body='Two bulk jobs on bolts and inserts that Merit only does one '
             'record at a time. Inspections: name a group of them precisely, '
             'then delete it. Assets: change fields on many of them at once '
             'from a spreadsheet.\n\n'
             'Both write to Merit and neither has an undo, so each ends with '
             'you typing the number back before anything is sent. Finding, '
             'reading and exporting only read.',
        points=('Choose the rigs and dates, and narrow the group',
                'Find the inspections and check the rows',
                'Delete, after typing the number back',
                'Or on Assets: read the assets, fill in a sheet, bring it '
                'back and apply it'),
    ),
    Step(
        section='The two halves',
        title='Inspections or Assets',
        target='.bi-modes',
        body='Chooses which half of the page you work in. Switching keeps '
             'what each half was doing.\n\n'
             'Start over appears at the right of this row once something is '
             'found or read. It stops any delete or change still running, '
             'then clears only the half that is showing. What was done by '
             'then stays done.',
    ),
    Step(
        section='Which inspections',
        title='Choose the rigs and the dates',
        target='[data-tour="bolts-which"]',
        elsewhere=INSPECTIONS,
        body='Tick one or more rigs, then set a date range if you want one; '
             'both ends are included and the presets fill both boxes. Dates, '
             'and everything below them, only narrow what was found, so '
             'changing them never asks Merit again.',
        points=('Changing the rigs throws away what was found, and anything '
                'you had unticked',
                'An inspection with no date is never in the group, with a '
                'range or without. The line under the presets counts them'),
    ),
    Step(
        section='Which inspections',
        title='Narrow the group',
        target='[data-tour="bolts-narrow"]',
        elsewhere=INSPECTIONS,
        body='Every chip starts in. Click one to leave out everything '
             'carrying it, again to put it back; "all" puts a whole heading '
             'back. Inspection type and Created by fill in after a find.\n\n'
             'Serial begins with keeps only the serials that start with what '
             'you type; separate several with commas. Case and spaces are '
             'ignored, so "pe42" finds "PE 42-015".',
        points=('Any change here puts back the rows you had unticked by '
                'hand',),
    ),
    Step(
        section='Find',
        title='Find inspections',
        target='[data-tour="bolts-find"]',
        elsewhere=INSPECTIONS,
        body='Reads every bolt and insert inspection on the chosen rigs from '
             'Merit, once. It deletes nothing. "Find again" shows what the '
             'rigs hold now.',
    ),
    Step(
        section='Results',
        title='What the group holds',
        target='.bi-breaks',
        absent=AFTER_FIND,
        sample=_results,
        sample_at=RESULTS,
        body='The group as the dates and the narrowing leave it, by rig, '
             'kind, inspection type and status. Check it before deleting: a '
             'rig or a status you did not expect shows up here first.',
    ),
    Step(
        section='Results',
        title='Every row, and the ones to keep',
        target='.bi-rows',
        absent=AFTER_FIND,
        sample=_results,
        sample_at=RESULTS,
        body='One row per inspection in the group. A ticked row will be '
             'deleted; untick one to keep it, and it stays listed, struck '
             'through. The tick in the heading does every row, and "Put N '
             'back" returns them.',
        points=('Click a column heading to sort by it, again to reverse',
                'The search box only changes what is shown, never what will '
                'be deleted'),
    ),
    Step(
        section='Results',
        title='The number, and the whole-list check',
        target='[data-tour="bolts-results"] .bi-bar',
        absent=AFTER_FIND,
        sample=_results,
        sample_at=RESULTS,
        body='The big number is how many will be deleted: the group, less '
             'anything unticked. It is the number on the Delete button and '
             'the one you will type.\n\n'
             'If Merit did not confirm it handed over the whole list, a '
             'warning says so and Delete is replaced by "Read it again". '
             'Deleting part of a group and calling the rig clean is the one '
             'result this page refuses to risk.',
        points=('"Export these rows" saves the ticked rows as an Excel '
                'workbook, to keep a record of what is about to go. It '
                'writes nothing',),
    ),
    Step(
        section='Delete',
        title='Delete, with the number typed back',
        target='[data-bi-delete]',
        absent='Appears after a find, when Merit has confirmed the list is '
               'whole.',
        sample=_check,
        body='Deletes the group from Merit for good. This cannot be undone.'
             '\n\n'
             'The button opens a check that restates every choice the group '
             'was made with and how many rows you left out. Its delete button '
             'stays dead until you type the number exactly; commas are fine. '
             'Cancel sends nothing.',
        points=('Inspections go one at a time. Stop ends the run after the '
                'one in hand; what was deleted stays deleted',
                'Anything Merit refuses is listed with Merit\'s reason, and '
                'every deletion is written to the server log',
                'Afterwards press Find again: the page does not assume the '
                'rig is clear'),
    ),
    Step(
        section='Assets',
        title='Assets: read the rigs first',
        target='[data-tour="bolts-assets-rigs"]',
        show=TO_ASSETS,
        hide=TO_INSPECTIONS,
        elsewhere=ASSETS,
        body='Choose the rigs and press "Read the assets": every bolt and '
             'insert on them is read from Merit. Reading changes nothing.',
        points=('Changing the rigs throws away what was read',
                'If Merit did not confirm every asset arrived, nothing can be '
                'applied until a read completes: a sheet against half a list '
                'edits the wrong half of a rig'),
    ),
    Step(
        section='Assets',
        title='Get a sheet, fill it in, bring it back',
        target='[data-tour="bolts-sheet"]',
        show=TO_ASSETS,
        hide=TO_INSPECTIONS,
        elsewhere=ASSETS,
        body='Download a sheet, either with the assets just read already in '
             'it or blank with the columns. Fill in only what should change '
             'and choose the filled .xlsx. Its rows are matched to the assets '
             'by serial, and each match is read in full from Merit to compare '
             'against. Still only reading.',
        points=('Serial says which asset a row is about; the sheet never '
                'changes a serial',
                'A blank cell leaves the field alone; a cell holding just - '
                'clears it',
                'A cell that already says what Merit holds is not a change',
                'The Site column (the rig), and any column this page does '
                'not know, is '
                'ignored and named under the button'),
    ),
    Step(
        section='Assets',
        title='Check the changes, then apply them',
        target='[data-tour="bolts-assets-results"] .bi-sentence',
        show=TO_ASSETS,
        hide=TO_INSPECTIONS,
        absent=AFTER_SHEET,
        sample=_plan,
        sample_at=ASSET_RESULTS,
        body='One sentence says how many changes, on how many assets, to '
             'which fields, then one line per change: what Merit holds now '
             'and what it becomes. Untick a line to leave that change out. '
             'What the sheet asked and could not have is listed under "Not '
             'used, and why".\n\n'
             '"Change N..." writes the ticked changes to Merit after you type '
             'the number of assets, not changes. Each asset is read fresh, '
             'changed, saved and read back; if anything moved that was not '
             'asked for, the run stops there and nothing further is sent.',
        points=('There is no undo. "Download what changed" afterwards keeps '
                'every field\'s value from before',
                'Greyed unless the read of the assets was whole'),
    ),
    Step(
        title='That\'s the page',
        body='Choose a rig and press "Find inspections", or switch to Assets '
             'to work from a sheet. Nothing is deleted or changed until you '
             'type the number back.',
    ),
)
