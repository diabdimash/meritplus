"""
COS Generator: a sheet of joints in, certificates out, or certificates in.

There are two things anyone comes to this page to do, so there are two modes
and no third.

**From a spreadsheet.** Upload the sheet and generate. What is in the sheet is
what goes on the certificates, and nothing reaches for Merit unless you ask it
to: that is the "only the Excel" case, and it is the default rather than a
setting, because a sheet somebody has already checked should not be quietly
rewritten on upload.

Asking is two buttons. *Fill the gaps* leaves every cell that has something in
it and closes the rest. *Fill everything* recomputes every derived column. Both
leave alone whichever of the serial number or the customer reference identified
the joint, because that is the one thing in the row that came from a person.
The filled sheet can be downloaded back as the same workbook, with the same
header block and the same formatting, rather than a fresh export of nine
columns.

**Existing certificates.** Documents generated somewhere else, filed against
the joints they belong to. The serial comes from the filename and the dates
come from inside the document, and any file that cannot supply both is listed
as skipped rather than uploaded on a guess.

The rules themselves are not here. They are in fill.py, checked against a real
completed workbook, because what goes in column F of a certificate matters more
than any of this and should be readable without a browser.
"""

import asyncio
import re
from html import escape
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from nicegui import app, events, ui

from config.settings import settings
from core import files, session, sites
from core.api_client import ATTACHMENT_CERTIFICATE, MeritAPIClient
from core.job_manager import job_manager, JobStatus
from core.logger import logger
from features.cos import (codes, convert, filing, fill, naming, reader, sheet,
                          source, templates)
from features.cos.generator import COSGenerator
from ui.controls import ChoiceCards, group, hint, row, section, step_html
from ui.layout import app_shell, panel, require_sign_in

#: What this page's jobs are tagged with, so its list is its own work and
#: not everything this person has run elsewhere in the app.
KIND = 'cos'

#: This tool's accent. features/registry.py reads it from here for the
#: tool's card and sidebar entry, so the page and its card cannot disagree.
#: The card's green, which is the one the home page and sidebar always
#: showed; this page had its own slightly different one (#3f7a5f).
ACCENT = '#2f7d5f'

FROM_SHEET = 'From a spreadsheet'
EXISTING = 'Existing certificates'

MODES = {
    FROM_SHEET: 'Upload the joint list and generate certificates from it. '
                'Missing columns can be filled from Merit first.',
    EXISTING: 'File certificates generated elsewhere against their joints. '
              'The serial comes from the filename.',
}

#: The sheet columns, in sheet order, with the share of the width each takes.
#: Proportional rather than fixed, so the table fills the panel instead of
#: ending in a band of nothing, and widened by how much each actually holds: a
#: certificate number is thirty characters and a buoyancy rating is five.
#: Each carries a floor as well as a share. Without one, a narrow window
#: squeezed the certificate number to 200px and cut it off, which is the one
#: column nobody can afford to read half of; with one the table scrolls instead.
SHOWN = [('certNum', 'Certificate number', 'minmax(250px, 2.5fr)'),
         ('SerialNum', 'Serial', 'minmax(120px, 1.5fr)'),
         ('RFID', 'RFID', 'minmax(56px, 0.7fr)'),
         ('CustomerRefNum', 'Reference', 'minmax(84px, 1fr)'),
         ('BuoyRating', 'Buoyancy', 'minmax(70px, 0.85fr)'),
         ('Zones', 'Zones', 'minmax(104px, 1.2fr)'),
         ('IssueDate', 'Inspected', 'minmax(84px, 1fr)'),
         ('NextInspectDate', 'Next by', 'minmax(84px, 1fr)')]

#: A checkbox at the front and a flag at the end. The flag is at the end
#: because a column of ticks down the left says only that most rows are fine,
#: which is the default; the checkbox is at the front because it is the one
#: thing in the row that is pressed rather than read.
SHEET_COLS = ('26px ' + ' '.join(width for _, _, width in SHOWN)
              + ' 22px 24px 26px')

#: Columns holding a date, which is edited as text and stored as a date.
DATE_COLUMNS = ('IssueDate', 'NextInspectDate')

#: What a certificate cannot be written without. A joint with no number and no
#: dates produces a document with blanks where the three things that identify
#: it and date it should be, and that document goes to a customer.
REQUIRED = (('certNum', 'certificate number'),
            ('SerialNum', 'serial number'),
            ('IssueDate', 'last inspection date'),
            ('NextInspectDate', 'next inspection date'))

#: What Merit records as the document number. Its own number is what a
#: certificate is looked up by and so the default, but a joint the customer
#: files under their own reference is looked for under that instead.
NUMBER_SOURCES = (
    ('certNum', 'Certificate number'),
    ('SerialNum', 'Serial number'),
    ('CustomerRefNum', 'Customer reference'),
)

#: Where the filing details are remembered. Per user, because the name filed
#: against a certificate is the name of whoever filed it.
FILING_KEYS = {'issued_by': 'cos_issued_by',
               'number_source': 'cos_number_source',
               'is_current': 'cos_is_current'}

#: Of those, the two that have to read as a date and not merely be filled in.
#: A cell holding "TBC" is filled in. It printed on the certificate as TBC and
#: was filed in Merit as the day the button was pressed, because the only check
#: was that the cell was not empty.
DATE_COLUMNS = ('IssueDate', 'NextInspectDate')

def create_cos_page():
    """Compose the page."""
    if not require_sign_in():
        return

    app_shell('COS Generator',
              'Certificates of service, from a joint list or from documents')

    state = {
        'mode': FROM_SHEET,
        'sheet': None,          # features.cos.sheet.Sheet
        'rows': [],             # the working copy, which the table edits
        'problems': {},         # row index -> what could not be filled
        'files': [],            # upload mode: read certificates
        # Which of them this run will file, by index. Filing was all or
        # nothing here while the generated run had been tickable for
        # months, so a drop of forty with one that should not go could not
        # be filed at all without taking that one out of the folder.
        'files_picked': set(),
        'selected': set(),      # row indices the actions apply to
        'busy': None,           # what is running, or None
        'owner': session.current().id,
    }

    with ui.column().classes('w-full gap-4 page-width'):
        panels = _build(state)

    # Held so an upload handler, which has no reference to them, can ask for a
    # redraw once it has changed what there is to draw.
    state['_panels'] = panels
    _show_mode(state, panels)

    # Owned by the page. An earlier version made a timer per run from inside
    # the task doing the run, and a detached task has no slot to create UI in,
    # so every generate ended in "the slot stack for this task is empty".
    ui.timer(1.0, lambda: _tick(state, panels))


def _build(state: dict) -> dict:
    panels = {}
    steps = state['steps'] = {}

    with panel('New certificates'):
        with ui.column().classes('w-full gap-0 form-card'):
            with group():
                steps['mode'] = section('What are you doing', 1)
                state['mode_cards'] = ChoiceCards(MODES)

            panels['setup'] = ui.element('div').classes('w-full')
            with panels['setup']:
                with group():
                    with ui.element('div').classes('setup-columns'):
                        with ui.column().classes('gap-0 min-w-0 w-full'):
                            steps['common'] = section(
                                'Common to every certificate', 2)
                            state.update(_common_fields(state))
                        with ui.column().classes('gap-0 min-w-0 w-full'):
                            steps['document'] = section('The document', 3)
                            state.update(_document_fields(state))
                            state.update(_sheet_source(state))

            panels['existing'] = ui.element('div').classes('w-full')
            with panels['existing']:
                with group():
                    steps['certificates'] = section('The certificates', 2)
                    state.update(_existing_source(state))

            with group():
                # Wraps rather than staying on one line: four buttons and a
                # sentence do not fit across a laptop, and a status message
                # pushed off the end of the row is a status message nobody
                # reads.
                state['footer'] = ui.element('div').classes('w-full')

    panels['table'] = ui.element('div').classes('w-full')
    with panels['table']:
        state['table'] = _table_panel(state)

    panels['results'] = ui.element('div').classes('w-full')
    with panels['results']:
        state['results'] = _results_panel(state)

    state['mode_cards'].on_change(lambda: _show_mode(state, panels))
    return panels


def _show_mode(state: dict, panels: dict):
    """Only the mode in hand is on screen. The other one is not dimmed, it is gone."""
    state['mode'] = state['mode_cards'].value
    from_sheet = state['mode'] == FROM_SHEET
    panels['setup'].visible = from_sheet
    panels['existing'].visible = not from_sheet
    panels['table'].visible = from_sheet
    _render_actions(state, panels)
    _render_table(state)


# ------------------------------------------------------- common fields

def _common_fields(state: dict) -> dict:
    """
    What every certificate on this run shares.

    Customer and rig are the two the certificate number is built from, so they
    are pickers over the codes dictionary rather than free text: a certificate
    number is never built from a name this app has no code for, and typing one
    that is nearly right is the way to find that out too late.
    """
    controls = {}

    with row('Customer'):
        with ui.row().classes('w-full items-center gap-1 no-wrap'):
            # A customer need not be in Merit at all. Merit holds accounts,
            # and an account is opened when somebody gets round to it; a
            # certificate is written for whoever the work was done for. Any
            # name can be typed, and what it needs is a code, which the
            # preview underneath asks for by name when it has none.
            controls['customer'] = _name_field(
                _known_and_merit(codes.customers(),
                                 _customer_names_in_merit())) \
                .classes('flex-1 min-w-0')
            ui.button(icon='tune', on_click=lambda: _edit_codes(state)) \
                .props('flat dense size=sm').tooltip('Edit the customer and rig codes')
        controls['customer_note'] = hint()

    with row('Rig'):
        # No free text. A rig that is not a Merit site has no joints to fill
        # from and nothing to file a certificate against, so a name typed here
        # could only fail later and less clearly.
        controls['rig'] = ui.select(
            options=_known_and_merit(codes.rigs(), _merit_sites()),
            with_input=True) \
            .props('outlined dense hide-bottom-space use-input options-dense') \
            .classes('w-full')
        controls['rig_note'] = hint()

        def describe_rig():
            chosen = controls['rig'].value or ''
            if chosen and not _site_for(chosen):
                # An entry left from when a code was keyed on a rig rather than
                # on one of its sites. It builds a certificate number and then
                # finds no joints, which is the worst of both.
                controls['rig_note'].text = (
                    f'No Merit site is named {chosen}. Point this code at one '
                    f'of Merit’s own sites, or joints cannot be filled or '
                    f'filed against it.')
            else:
                controls['rig_note'].text = ''
        controls['rig'].on_value_change(lambda _event: describe_rig())
        describe_rig()

    with row('Riser type'):
        controls['riser_type'] = ui.input() \
            .props('outlined dense hide-bottom-space').classes('w-full')

    with row('Project no'):
        controls['project'] = ui.input() \
            .props('outlined dense hide-bottom-space').classes('w-full')

    state['common'] = controls
    return controls


def _document_fields(state: dict) -> dict:
    """
    The template, the numbering and what comes out.

    Numbering sits here rather than with the customer because it is part of the
    certificate's identity rather than part of the job: the year and revision on
    a reissue change while the customer and the rig do not.
    """
    controls = {}

    with row('Template'):
        generator = COSGenerator()
        offered = templates.names()
        with ui.row().classes('w-full items-center no-wrap gap-2'):
            controls['template'] = ui.select(
                options=offered or ['No template found'],
                value=offered[0] if offered else None) \
                .props('outlined dense hide-bottom-space options-dense') \
                .classes('w-full')
            ui.button(icon='folder_open',
                      on_click=lambda: _manage_templates(state)) \
                .props('flat dense') \
                .style('color: var(--text-faint);') \
                .tooltip('Add or remove certificate templates')

    with row('Numbering'):
        with ui.row().classes('items-center gap-2 no-wrap'):
            hint('Year')
            controls['year'] = ui.number(value=datetime.now().year, format='%d') \
                .props('outlined dense hide-bottom-space').style('width: 76px;')
            hint('Revision')
            controls['revision'] = ui.number(value=1, min=1, format='%d') \
                .props('outlined dense hide-bottom-space').style('width: 62px;')
        controls['number_note'] = ui.element('div').style('margin-top: 6px;')

    with row('Output'):
        with ui.row().classes('items-center gap-4 no-wrap'):
            controls['pdf'] = ui.checkbox('PDF', value=True).props('dense') \
                .style('font-size: 0.82rem; margin-left: -7px;')
            controls['word'] = ui.checkbox('Word', value=False).props('dense') \
                .style('font-size: 0.82rem;')

    common = state['common']

    def describe():
        _example_number({**common, **controls}, controls['number_note'])
    for source_control in (common['customer'], common['rig'],
                           controls['year'], controls['revision']):
        source_control.on_value_change(lambda _event: describe())
    describe()
    # Held so saving a code can ask for the preview again. Adding the code a
    # message asked for and then being shown the same message is the page
    # telling you it has not noticed.
    state['describe_number'] = describe

    return controls


def _example_number(controls: dict, into):
    """
    The shape of the number this run will produce, drawn rather than described.

    Written as the number itself, with the parts that are fixed for the whole
    run in the accent and the two that come from each joint left as their own
    names. Read that way it is checkable at a glance: the customer code, the
    rig, and the year and revision at the end are exactly the four things that
    are wrong when a batch of certificates is wrong.
    """
    into.clear()
    with into:
        try:
            customer = codes.customer_code(controls['customer'].value or '')
            rig = codes.rig_code(controls['rig'].value or '')
            year = int(controls['year'].value or datetime.now().year)
            revision = int(controls['revision'].value or 1)
        except codes.UnknownCode as exc:
            ui.label(str(exc)).classes('form-hint') \
                .style('margin-top: 0; color: var(--caution);')
            return
        except (TypeError, ValueError):
            return

        with ui.element('div').classes('number-preview'):
            ui.html(_number_preview_html(customer, rig, year, revision))


def _number_preview_html(customer: str, rig: str, year: int,
                         revision: int) -> str:
    """
    The example number as markup, its fixed parts escaped.

    The codes come from the dictionary, which any signed-in user can edit and
    every user's page draws. codes.py checks they are letters and digits when
    they are saved and when they are read, and they are escaped here as well:
    markup that is safe only because another file checked its input stops being
    safe the day that check is loosened.
    """
    fixed = escape(f'{customer}-{rig}-', quote=True)
    tail = escape(f'-{year % 100:02d}-{revision}', quote=True)
    return (f'<span class="np-set">{fixed}</span>'
            f'<span class="np-var">joint</span>'
            f'<span class="np-set">-</span>'
            f'<span class="np-var">serial</span>'
            f'<span class="np-set">{tail}</span>')


# ------------------------------------------------------- the joint list

def _sheet_source(state: dict) -> dict:
    """
    The spreadsheet, in a row like every other field.

    It was briefly given a band of its own to stop its file list growing over
    the control above it. Capping the height and hiding the overflow is the
    actual fix, and it costs no room.
    """
    controls = {}

    async def receive(event: events.UploadEventArguments):
        await _load_sheet(state, event)

    with row('Joint list'):
        with ui.element('div').classes('drop-zone w-full'):
            ui.upload(on_upload=receive, auto_upload=True, max_files=1,
                      label='Drop a spreadsheet, or browse') \
                .props('accept=".xlsx,.xlsm" flat bordered hide-upload-btn') \
                .classes('w-full')
        controls['sheet_note'] = hint('Column C or column E has to name the joint')
    return controls


def _keep_and_read(name: str, content: bytes) -> 'sheet.Sheet':
    """The upload on disk, so it can be written back, and read. Off the loop."""
    settings.TEMP_DIR.mkdir(parents=True, exist_ok=True)
    held = files.reserve_unique_path(settings.TEMP_DIR, name)
    held.write_bytes(content)
    return sheet.read(held)


async def _load_sheet(state: dict, event: events.UploadEventArguments):
    """
    Read an uploaded workbook, keeping the file so it can be written back.

    Written and read in a worker: load_workbook over a customer's sheet is
    the event loop -- every browser on the server -- standing still for it.
    What it found is put on the page back here, on the loop.
    """
    try:
        loaded = await asyncio.to_thread(
            _keep_and_read, Path(event.name).name, event.content.read())
        state['sheet'] = loaded
        state['rows'] = [dict(entry) for entry in loaded.rows]
        state['problems'] = {}
        # Every joint, ticked. A sheet is uploaded to be worked on whole, and
        # boxes that read as empty while the buttons act on everything anyway
        # say two different things about the same state.
        state['selected'] = set(range(len(state['rows'])))

        state['sheet_note'].text = (
            f'{len(loaded)} joints from {Path(event.name).name}')
        _say(state, f'{len(loaded)} joints read. Generate from the sheet as it is, '
               f'or fill from Merit first.', 'positive')
    except Exception as exc:
        logger.error(f"Could not read the workbook: {exc}")
        state['rows'] = []
        state['sheet'] = None
        # Both are held by position against rows that have just gone. Left
        # behind, the next row added by hand inherited a note about a joint
        # from the sheet that failed to load.
        state['selected'] = set()
        state['problems'] = {}
        _say(state, f'Could not read that workbook: {exc}', 'critical')
    _after_change(state)


# ------------------------------------------------- existing certificates

def _existing_source(state: dict) -> dict:
    controls = {}

    with row('Site'):
        controls['site'] = ui.select(options=sites.options(), with_input=True) \
            .props('outlined dense hide-bottom-space use-input').classes('w-full')
        hint('The certificates are filed against the joints on this site')

    async def receive(event: events.UploadEventArguments):
        await _load_certificate(state, event)

    with ui.element('div').classes('drop-zone w-full').style('margin-top: 10px;'):
        ui.upload(on_upload=receive, auto_upload=True, multiple=True,
                  label='Drop the certificates here, or browse') \
            .props('accept=".pdf,.docx" flat bordered hide-upload-btn') \
            .classes('w-full')
    controls['files_note'] = hint(
        'Named as this app names them, for example '
        'COS Letter_1003-AMS-AMS087-2009148510613-26-2.pdf')
    controls['files_list'] = ui.column().classes('w-full gap-0') \
        .style('margin-top: 8px; max-height: 220px; overflow-y: auto;')

    return controls


def _render_certificates(state: dict):
    """
    Every dropped certificate, and why any of them cannot be filed.

    A count of how many are ready says nothing about the ones that are not, and
    a file skipped without a reason is a file nobody can fix.
    """
    listing = state.get('files_list')
    if listing is None:
        return
    listing.clear()

    fileable = _fileable_certificates(state)
    picked = _picked_certificates(state)

    with listing:
        if fileable:
            # Worded as the generated run words it, because they are the
            # same question asked of the same kind of list.
            with ui.row().classes('w-full items-center gap-2 no-wrap') \
                    .style('padding: 2px 0 4px;'):
                every = ui.checkbox(
                    value=len(picked) == len(fileable)).props('dense')
                every.on_value_change(
                    lambda event: _pick_all_certificates(state, event.value))
                filed = sum(1 for c in state['files'] if c.filed)
                ui.label(f'{len(picked)} of {len(fileable)} to file'
                         + (f', {filed} already in Merit' if filed else '')) \
                    .style('font-size: 0.74rem; color: var(--text-muted);')

        for index, certificate in enumerate(state['files']):
            with ui.row().classes('w-full items-start gap-2 no-wrap') \
                    .style('padding: 4px 0;'):
                if index in fileable:
                    box = ui.checkbox(value=index in picked).props('dense')
                    box.on_value_change(
                        lambda event, i=index:
                            _pick_certificate(state, i, event.value))
                else:
                    if certificate.outcome:
                        mark = 'cloud_done' if certificate.filed else 'cancel'
                        tint = ('var(--positive)' if certificate.filed
                                else 'var(--critical)')
                    else:
                        mark = ('check_circle' if certificate.ok
                                else 'error_outline')
                        tint = ('var(--positive)' if certificate.ok
                                else 'var(--caution)')
                    ui.icon(mark).classes('text-sm') \
                        .style(f'color: {tint}; margin-top: 2px;')
                with ui.column().classes('gap-0 min-w-0').style('flex: 1;'):
                    ui.label(certificate.name).style(
                        'font-size: 0.76rem; overflow: hidden;'
                        'text-overflow: ellipsis; white-space: nowrap;')
                    if certificate.outcome:
                        ui.label(certificate.outcome).style(
                            'font-size: 0.72rem; white-space: normal; color: '
                            + ('var(--positive);' if certificate.filed
                               else 'var(--critical);'))
                    elif certificate.ok:
                        ui.label(
                            f'{certificate.serial}   '
                            f'{fill.format_date(certificate.issue_date)} to '
                            f'{fill.format_date(certificate.expiry_date)}'
                        ).style('font-size: 0.72rem; color: var(--text-faint);')
                    else:
                        for problem in certificate.problems:
                            ui.label(problem).style(
                                'font-size: 0.72rem; color: var(--caution);'
                                'white-space: normal;')


def _fileable_certificates(state: dict) -> set:
    """
    Which of the dropped certificates could be filed: readable, not yet sent.

    `ready` is both -- reader.Certificate calls itself ready when it has no
    problems and is not already filed -- and filing one twice puts a second
    copy of the same document on the same joint, which nothing here can undo.
    """
    return {index for index, certificate in enumerate(state['files'])
            if certificate.ready}


def _picked_certificates(state: dict) -> set:
    """The ticked ones, never counting any that has stopped being fileable."""
    return state['files_picked'] & _fileable_certificates(state)


def _pick_all_certificates(state: dict, wanted: bool):
    state['files_picked'] = _fileable_certificates(state) if wanted else set()
    _render_certificates(state)
    _after_change(state)


def _pick_certificate(state: dict, index: int, wanted: bool):
    if wanted:
        state['files_picked'].add(index)
    else:
        state['files_picked'].discard(index)
    _render_certificates(state)
    _after_change(state)


def _upload_folder() -> Path:
    """
    Where this browser's dropped certificates are kept until they are filed.

    A folder per session, not one for everybody. Unique names alone keep two
    uploads from overwriting each other; a folder of one's own also means no
    name anybody can give a file reaches a document somebody else dropped.
    """
    folder = settings.TEMP_DIR / 'cos_uploads' / session.current().id
    folder.mkdir(parents=True, exist_ok=True)
    return folder


async def _load_certificate(state: dict, event: events.UploadEventArguments):
    """Read one dropped certificate and add it to the list."""
    try:
        given = Path(event.name).name
        held = files.reserve_unique_path(_upload_folder(), given)
        held.write_bytes(event.content.read())

        # Read from the held copy, but under the name the user gave it: the
        # serial and the number are in that name, and the held copy can carry a
        # uniqueness suffix that would stop it parsing. The name is handed over
        # as a string. This used to open held.with_name(event.name) -- the file
        # of that name in a folder everyone's uploads went into, which is the
        # one somebody else dropped a minute earlier if they dropped one.
        certificate = reader.read(held, name=given)
        if not certificate.ok:
            logger.warning(f"{event.name} cannot be filed: "
                           f"{'; '.join(certificate.problems)}")
        state['files'].append(certificate)
        # Ticked on arrival. Dropping a folder in and filing it is the
        # ordinary case; taking one out is the exception, so the exception
        # is what costs a click.
        if certificate.ready:
            state['files_picked'].add(len(state['files']) - 1)
    except Exception as exc:
        logger.error(f"Could not read {event.name}: {exc}")

    ready = sum(1 for item in state['files'] if item.ready)
    state['files_note'].text = (
        f'{ready} of {len(state["files"])} ready to file')
    _render_certificates(state)
    _after_change(state)


# --------------------------------------------------------------- actions

def _render_actions(state: dict, panels: dict):
    """
    The buttons that apply to the mode in hand, and only those.

    While something is running they are replaced by what is running. Reading
    Merit for a rig takes a call per joint, which is long enough that a page
    that says nothing gets reloaded, and reloading it throws away the sheet.
    """
    footer = state['footer']
    footer.clear()

    if state['busy']:
        with footer:
            with ui.element('div').classes('busy'):
                ui.element('div').classes('busy-dot')
                ui.spinner(size='22px').style(f'color: {ACCENT};')
                ui.label(state['busy']).classes('busy-text')
                ui.label('Leave the page open').classes('busy-since')
        return

    with footer:
        with ui.row().classes('w-full items-center justify-between '
                              'gap-x-4 gap-y-3 flex-wrap'):
            tone = state.get('tone', 'neutral')
            holder = ui.element('div').classes(f'status status-{tone}') \
                .style('flex: 1 1 260px;')
            if state.get('message'):
                icons = {'neutral': '', 'positive': 'check_circle',
                         'caution': 'error_outline', 'critical': 'cancel'}
                with holder:
                    if icons.get(tone):
                        ui.icon(icons[tone]).classes('text-base')
                    ui.label(state['message'])
            state['actions'] = ui.row() \
                .classes('items-center gap-2 flex-wrap justify-end')

    with state['actions']:
        if state['mode'] == FROM_SHEET:
            has_rows = bool(state['rows'])
            chosen = _chosen(state)
            some = len(chosen) if has_rows else 0
            _action('Fill the gaps', 'auto_fix_normal',
                    lambda: _fill(state, panels, overwrite=False), has_rows,
                    'Leave every cell that has something in it')
            _action('Fill everything', 'auto_fix_high',
                    lambda: _fill(state, panels, overwrite=True), has_rows,
                    'Recompute every column except the one naming the joint')
            _action('Add joint', 'add', lambda: _add_row(state), True,
                    'A row to type into, with no spreadsheet')
            _action('Blank sheet', 'file_download',
                    lambda: _download_template(state), True,
                    'An empty workbook laid out the way this one reads them')
            _action('Download sheet', 'download',
                    lambda: _download_sheet(state), has_rows,
                    'The whole workbook, with the gaps closed')
            _primary(f'Generate {some} certificates' if some != 1
                     else 'Generate 1 certificate',
                     'play_arrow', lambda: _generate(state, panels), has_rows)
        else:
            picked = _picked_certificates(state)
            _primary(f'File {len(picked)} in Merit' if len(picked) != 1
                     else 'File 1 in Merit', 'cloud_upload',
                     lambda: _upload(state, panels), bool(picked))


def _action(label, icon, on_click, enabled: bool, tip: str = ''):
    """
    A secondary action: quiet text, no outline, no icon.

    Four outlined buttons with icons beside a fifth solid one read as five
    equally important things to do. Only one of them is what the page is for.
    """
    button = ui.button(label, on_click=on_click) \
        .props('flat no-caps dense') \
        .style(f'color: {ACCENT}; height: 34px; padding: 0 10px;')
    button.set_enabled(enabled)
    if tip:
        button.tooltip(tip)
    return button


def _primary(label, icon, on_click, enabled: bool):
    button = ui.button(label, icon=icon, on_click=on_click) \
        .props('unelevated no-caps') \
        .style(f'background: {ACCENT}; height: 34px; padding: 0 18px;'
               'margin-left: 6px;')
    button.set_enabled(enabled)
    return button


def _say(state: dict, message: str, tone: str = 'neutral'):
    """
    Say something in the footer.

    Held as state rather than written into an element, because the footer is
    rebuilt whenever what is running changes, and a reference to the element
    that was there before the rebuild writes into a div nobody can see.
    """
    state['message'] = message
    state['tone'] = tone
    panels = state.get('_panels')
    if panels:
        _render_actions(state, panels)


def _busy(state: dict, what: str):
    """Say what is running, in place of the buttons that started it."""
    state['busy'] = what
    state['message'] = what
    state['tone'] = 'neutral'
    panels = state.get('_panels')
    if panels:
        _render_actions(state, panels)


def _after_change(state: dict):
    """Redraw whatever the last action could have changed."""
    panels = state.get('_panels')
    if panels:
        _show_mode(state, panels)


# ------------------------------------------------------------- filling

def _fill(state: dict, panels: dict, overwrite: bool):
    """Fill the sheet from Merit, on a worker thread, against one site."""
    customer = state['customer'].value or ''
    rig = state['rig'].value or ''
    if not customer or not rig:
        _say(state, 'Choose the customer and the rig first', 'caution')
        return
    try:
        codes.customer_code(customer)
        codes.rig_code(rig)
    except codes.UnknownCode as exc:
        _say(state, str(exc), 'caution')
        return

    site_id = _site_for(rig)
    if not site_id:
        _say(state, f'No Merit site matches {rig}. Pick the rig by its Merit name.',
               'caution')
        return

    state['_fill_running'] = True
    _busy(state, 'Reading the joints from Merit')
    asyncio.create_task(_run_fill(
        state=state, panels=panels, overwrite=overwrite, site_id=site_id,
        customer=customer, rig=rig, auth=session.get_auth(),
        year=int(state['year'].value or datetime.now().year),
        revision=int(state['revision'].value or 1),
    ))


def _keys_in_sheet(state: dict) -> List[str]:
    """
    Every serial and customer reference the selected rows name.

    What the fill is actually about. Passed to Merit so it reads those joints
    and not the whole rig.
    """
    chosen = set(_chosen(state))
    keys = []
    for index, entry in enumerate(state['rows']):
        if index not in chosen:
            continue
        for column in ('SerialNum', 'CustomerRefNum'):
            value = str(entry.get(column) or '').strip()
            if value:
                keys.append(value)
    return keys


def _site_for(rig: str) -> str:
    """
    The Merit site a rig name stands for.

    Matched exactly, because the name is a site name. It matched on a prefix
    once, which is how "Deepwater Corcovado" found one of three Corcovado sites
    and never said which of them the joints had been looked for on.
    """
    wanted = _squashed(rig)
    if not wanted:
        return ''
    for site in sites.sites():
        if _squashed(site.name) == wanted:
            return site.id
    return ''


def _squashed(text: str) -> str:
    """
    A name with its spacing and case taken out of the comparison.

    Merit spells one rig two ways, with one space and with two, so a rig name
    matched literally against a site name finds nothing for whichever spelling
    was not the one picked.
    """
    return ' '.join(str(text or '').split()).casefold()


async def _run_fill(state, panels, overwrite, site_id, customer, rig,
                    auth, year, revision):
    """Gather from Merit, then apply the rules row by row."""
    try:
        # Written from the worker thread and drawn by the page's own timer.
        # Reading a big rig is a minute of one unchanging message otherwise,
        # which reads as a page that has stopped.
        def note(done, total, message):
            state['busy'] = f'{message} ({done} of {total})'

        # Only the joints this sheet names. Merit is asked for the buoyancy of
        # one joint at a time, so filling four rows on a rig of two hundred
        # used to make two hundred of those requests and use four.
        wanted = _keys_in_sheet(state)
        roster = await asyncio.to_thread(source.gather, auth, site_id, wanted,
                                         note)
        if not len(roster):
            _say(state, 'Merit returned no joints for that site', 'caution')
            return

        chosen = set(_chosen(state))
        filled, problems, touched, unmatched = [], {}, 0, 0
        for index, entry in enumerate(state['rows']):
            if index not in chosen:
                filled.append(entry)
                continue
            facts = roster.find(serial=str(entry.get('SerialNum') or ''),
                                joint=str(entry.get('CustomerRefNum') or ''))
            if facts is None:
                filled.append(entry)
                problems[index] = ['This joint is not on that site in Merit']
                unmatched += 1
                continue
            result = fill.fill_row(entry, facts, customer, rig,
                                   year=year, revision=revision,
                                   overwrite=overwrite)
            if facts.riser_id:
                result.row['_riser_id'] = facts.riser_id
            filled.append(result.row)
            if result.problems:
                problems[index] = result.problems
            touched += len(result.changed)

        state['rows'] = filled
        state['problems'] = problems

        done = len(chosen) - len(problems)
        message = (f'{touched} cells filled across {done} joints')
        if problems:
            message += f', {len(problems)} need a look'
        if unmatched:
            message += f' ({unmatched} not on that site)'
        _say(state, message,
               'caution' if problems else 'positive')
    except Exception as exc:
        logger.error(f"Fill failed: {exc}")
        _say(state, f'Could not fill from Merit: {exc}', 'critical')
    finally:
        state['busy'] = None
        state['_fill_running'] = False
    _show_mode(state, panels)


def _refresh_templates(state: dict):
    """Put the picker back in step with what is on disk."""
    offered = templates.names()
    picker = state.get('template')
    if not picker:
        return
    picker.options = offered or ['No template found']
    if picker.value not in offered:
        picker.value = offered[0] if offered else None
    picker.update()


def _manage_templates(state: dict):
    """
    Add and remove the Word templates a certificate is generated from.

    Two kinds, and the difference is not cosmetic. One that ships with the
    application comes back with every deploy, so removing it hides it rather
    than deleting it. One added here is written to the data directory, which a
    deployment points at a volume, and removing it deletes it.
    """
    previous = state.pop('_templates_dialog', None)
    if previous is not None:
        try:
            previous.delete()
        except Exception:
            pass

    body = {}

    with ui.dialog() as dialog, ui.card().classes('p-0').style(
            'width: 660px; max-width: 94vw;'):
        with ui.column().classes('w-full gap-0'):
            with ui.row().classes('w-full items-center justify-between no-wrap').style(
                    'padding: 16px 22px 14px; border-bottom: 1px solid var(--border);'):
                ui.label('Certificate templates').style(
                    'font-size: 0.98rem; font-weight: 620;')
                ui.button(icon='close', on_click=dialog.close).props(
                    'flat dense size=sm').style('color: var(--text-faint);')

            listing = ui.column().classes('w-full gap-0').style(
                'padding: 4px 22px 8px; max-height: 50vh; overflow-y: auto;')
            body['listing'] = listing

            with ui.column().classes('w-full gap-0').style(
                    'padding: 6px 22px 16px; border-top: 1px solid var(--border);'):
                note = ui.label().style('font-size: 0.78rem; margin: 8px 0 6px;')
                body['note'] = note

                async def receive(event: events.UploadEventArguments):
                    try:
                        added = templates.add(event.name, event.content.read())
                    except templates.TemplateProblem as problem:
                        note.text = str(problem)
                        note.style('color: var(--danger);')
                        return
                    except Exception as exc:
                        logger.error(f"Could not add template: {exc}")
                        note.text = f'Could not add that: {exc}'
                        note.style('color: var(--danger);')
                        return

                    short = templates.missing_from(
                        templates.placeholders_in(added.path))
                    note.text = (
                        f'{added.name} added. It has no '
                        f'{", no ".join(short)}, so those stay blank on the '
                        f'certificate.' if short else f'{added.name} added.')
                    note.style(f'color: {"var(--caution)" if short else "var(--positive)"};')
                    _draw_templates(state, body)
                    _refresh_templates(state)

                with ui.element('div').classes('drop-zone w-full'):
                    ui.upload(on_upload=receive, auto_upload=True, multiple=True,
                              label='Drop a Word template here, or browse').props(
                        'accept=".docx" flat bordered hide-upload-btn').classes('w-full')
                hint('A template is a Word document with the fields written in, '
                     'like #certNum# and #SerialNum#. Download one below to start '
                     'from what is already working.')

    _draw_templates(state, body)
    state['_templates_dialog'] = dialog
    dialog.open()


def _draw_templates(state: dict, body: dict):
    """The list, rebuilt whenever it changes."""
    listing = body['listing']
    listing.clear()
    with listing:
        for template in templates.available():
            _template_row(state, body, template)

        gone = templates.hidden_built_ins()
        if gone:
            ui.label('REMOVED').style(
                'font-size: 0.68rem; letter-spacing: 0.08em; font-weight: 600;'
                'color: var(--text-faint); padding: 14px 0 4px;')
            hint('These come with the application, so they are hidden rather '
                 'than deleted and can be put back.')
            for template in gone:
                _template_row(state, body, template, restorable=True)


def _template_row(state: dict, body: dict, template, restorable: bool = False):
    with ui.row().classes('w-full items-center no-wrap gap-3').style(
            'padding: 9px 0; border-bottom: 1px solid var(--border);'):
        ui.icon('description').classes('text-base').style(
            'color: var(--text-faint);')
        with ui.column().classes('gap-0 min-w-0').style('flex: 1;'):
            ui.label(template.name).style(
                'font-size: 0.83rem; overflow: hidden; text-overflow: ellipsis;'
                'white-space: nowrap;'
                + ('color: var(--text-faint);' if restorable else ''))
            ui.label(f'{template.origin} · {_size_of(template.path)}').style(
                'font-size: 0.72rem; color: var(--text-muted);')

        if restorable:
            ui.button('Put back', icon='undo',
                      on_click=lambda name=template.name:
                          _change_template(state, body, templates.restore, name)) \
                .props('flat dense no-caps size=sm').style(f'color: {ACCENT};')
            return

        ui.button(icon='download',
                  on_click=lambda name=template.name: _download_one_template(state, name)) \
            .props('flat dense size=sm').style('color: var(--text-faint);') \
            .tooltip('A copy to edit and upload again')
        ui.button(icon='delete_outline',
                  on_click=lambda name=template.name:
                      _change_template(state, body, templates.remove, name)) \
            .props('flat dense size=sm').style('color: var(--text-faint);') \
            .tooltip('Hide this one; it comes back with the application'
                     if template.built_in else 'Delete this one')


def _change_template(state: dict, body: dict, action, name: str):
    try:
        action(name)
        body['note'].text = ''
    except templates.TemplateProblem as problem:
        body['note'].text = str(problem)
        body['note'].style('color: var(--danger);')
    except Exception as exc:
        logger.error(f"Could not change templates: {exc}")
        body['note'].text = f'Could not do that: {exc}'
        body['note'].style('color: var(--danger);')
    _draw_templates(state, body)
    _refresh_templates(state)


def _download_one_template(state: dict, name: str):
    """A copy of a template, to edit and bring back."""
    try:
        folder = settings.COS_OUTPUTS_DIR
        out = files.reserve_unique_path(folder, name)
        templates.copy_out(name, out)
        ui.download.file(out, name)
    except Exception as exc:
        logger.error(f"Could not copy out {name}: {exc}")
        _say(state, f'Could not download that template: {exc}', 'critical')


async def _download_template(state: dict):
    """
    An empty workbook to fill in elsewhere and bring back.

    Laid out exactly as this reads them, which is the point: a sheet somebody
    builds in Excel from a blank page has the columns in whatever order seemed
    sensible that day, and this reads by letter. Built in a worker, handed
    over on the loop.
    """
    try:
        out = await asyncio.to_thread(_write_template)
        ui.download.file(out, 'Joint list template.xlsx')
    except Exception as exc:
        logger.error(f"Could not write the template: {exc}")
        _say(state, f'Could not write the template: {exc}', 'critical')


def _write_template() -> Path:
    folder = settings.COS_OUTPUTS_DIR
    folder.mkdir(parents=True, exist_ok=True)
    out = files.reserve_unique_path(folder, 'Joint_list_template.xlsx')
    return sheet.write_new([sheet.blank_row() for _ in range(20)], out)


async def _download_sheet(state: dict):
    """
    Hand back the same workbook with the gaps closed.

    The rows are taken here, on the loop, as they stand when the button is
    pressed; copying the workbook, loading it and saving it is a worker's.
    """
    if not state['rows']:
        return
    rows = [dict(entry) for entry in state['rows']]
    loaded = state.get('sheet')
    try:
        out = await asyncio.to_thread(_write_sheet, loaded, rows)
        ui.download.file(out, out.name)
    except Exception as exc:
        logger.error(f"Could not write the workbook: {exc}")
        _say(state, f'Could not write the workbook: {exc}', 'critical')


def _write_sheet(loaded, rows) -> Path:
    """The workbook written back, or laid out new. Off the loop."""
    folder = settings.COS_OUTPUTS_DIR
    folder.mkdir(parents=True, exist_ok=True)
    if loaded:
        out = files.reserve_unique_path(
            folder, f'{loaded.path.stem}_filled.xlsx')
        return sheet.write(loaded, rows, out)
    # Typed in rather than uploaded, so there is no workbook to write back
    # into and a new one is laid out the way this reads them.
    out = files.reserve_unique_path(folder, 'Joint_list.xlsx')
    return sheet.write_new(rows, out)


# ---------------------------------------------------------- generating

def _generate(state: dict, panels: dict):
    """Generate a certificate per row, from the sheet as it stands."""
    generator = COSGenerator()
    template = state['template'].value
    if not template or not templates.path_for(template):
        _say(state, 'No Word template to generate from. Add one under Templates.',
             'caution')
        return

    chosen = _chosen(state)
    if not chosen:
        _say(state, 'Nothing is selected', 'caution')
        return

    # Said before the run rather than after it. Without a converter the PDFs
    # were simply not written, and the run reported success with nothing in it.
    if state['pdf'].value and not convert.converter():
        _say(state, 'This machine has neither Microsoft Word nor LibreOffice, '
                    'so no PDF can be made. Turn PDF off to generate Word '
                    'documents, or install LibreOffice.', 'caution')
        return

    # Refused rather than skipped. Generating the readable ones and quietly
    # dropping the rest hands over a batch that looks complete and is not, and
    # the missing ones are exactly the certificates somebody will look for.
    short = [(index, _missing_for(state['rows'][index])) for index in chosen]
    short = [(index, missing) for index, missing in short if missing]
    if short:
        first = state['rows'][short[0][0]]
        name = first.get('SerialNum') or first.get('CustomerRefNum') or 'a joint'
        _say(state,
             f'{len(short)} of {len(chosen)} selected joints cannot be '
             f'certified yet. {name} has no {", no ".join(short[0][1])}. '
             f'Fill them from Merit, type them in, or deselect them.',
             'caution')
        _render_table(state)
        return

    # Printed on the document: what the customer calls the rig, not how Merit
    # files the site. Merit has "Noble Venturer Offshore"; the certificate says
    # "Venturer".
    common = {
        'Customer': codes.customer_label(state['customer'].value or ''),
        'Rig': codes.rig_label(state['rig'].value or ''),
        'RiserType': state['riser_type'].value or '',
        'ProjectNo': state['project'].value or '',
    }
    rows = [{**common, **state['rows'][index]} for index in chosen]

    _busy(state, f'Generating {len(rows)} certificates')
    asyncio.create_task(_run_generate(
        state=state, panels=panels, generator=generator,
        template=str(templates.path_for(template)), rows=rows,
        output_pdf=state['pdf'].value, output_word=state['word'].value,
        owner=state['owner'], site_id=_site_for(state['rig'].value or ''),
    ))


async def _run_generate(state, panels, generator, template, rows,
                        output_pdf, output_word, owner, site_id):
    job = job_manager.create_job(f'{len(rows)} certificates', owner=owner,
                                 kind=KIND)
    # Everything filing needs, kept from before the documents were written.
    job.payload['rows'] = [dict(entry) for entry in rows]
    job.payload['site_id'] = site_id

    def work(current_job, *_):
        return generator.generate_bulk(
            template_path=template, data_rows=rows,
            output_pdf=output_pdf, output_word=output_word,
            progress_callback=lambda done, total, name:
                current_job.progress.update(done, total, f'{name}'),
        )

    try:
        await job_manager.submit_job(job, work)
    except Exception as exc:
        logger.error(f"Generation failed: {exc}")
        state['busy'] = None
        _say(state, f'Generation failed: {exc}', 'critical')
        _render_actions(state, panels)


# ------------------------------------------------------------ uploading

def _upload(state: dict, panels: dict):
    site_id = state['site'].value
    if not site_id:
        _say(state, 'Choose the site to file them against', 'caution')
        return

    picked = _picked_certificates(state)
    if not _fileable_certificates(state):
        _say(state, 'Everything readable here has already been filed',
             'caution')
        return
    if not picked:
        _say(state, 'Tick the certificates to file', 'caution')
        return
    ready = [state['files'][index] for index in sorted(picked)]

    # Marked before the run, not after. Merit takes a second per
    # certificate and the button is live for all of it; pressing it again
    # files a second copy of the same document against the same riser, and
    # nothing here can take that back.
    for certificate in ready:
        certificate.filed = True
    def go(choices):
        _busy(state, f'Filing {len(ready)} certificates in Merit')
        asyncio.create_task(_run_upload(
            state=state, panels=panels, ready=ready, site_id=site_id,
            choices=choices, auth=session.get_auth(), owner=state['owner'],
        ))

    first = ready[0]
    _filing_details(state, len(ready), go,
                    sample={'certNum': first.certificate_number,
                            'SerialNum': first.serial})


async def _run_upload(state, panels, ready, site_id, choices, auth, owner):

    job = job_manager.create_job(f'{len(ready)} certificates to Merit',
                                 owner=owner, kind=KIND)

    def work(current_job, *_):
        done = filing.file_all(
            MeritAPIClient(auth), [_uploaded(c) for c in ready],
            site_id=site_id, choices=choices,
            told=lambda at, total, name:
                current_job.progress.update(at, total, name))

        # What Merit said, rather than that it said no. A run that refuses
        # everything for one reason read as a run that refused everything.
        for certificate, outcome in zip(ready, done.outcomes):
            certificate.filed = outcome.filed
            certificate.outcome = outcome.said

        current_job.record('Filed', done.filed)
        if done.refused:
            current_job.record('Refused', done.refused)
        return [(c.name, c.filed, c.outcome) for c in ready]

    try:
        await job_manager.submit_job(job, work)
    except Exception as exc:
        logger.error(f"Upload failed: {exc}")
        state['busy'] = None
        _say(state, f'Upload failed: {exc}', 'critical')
        _render_actions(state, panels)


def _codes_known(state: dict) -> bool:
    """
    Both names chosen, and both known to the codes dictionary.

    Presence alone is not the question. A customer or a rig this app has no
    code for builds no certificate number, so the band is not answered
    until the two it is answered with are ones the run can actually use.
    Riser type and project number are not asked for here: both reach the
    document as whatever was typed, blank included, so holding the band
    open for them would be the page inventing a requirement.
    """
    customer = (state['customer'].value or '') if 'customer' in state else ''
    rig = (state['rig'].value or '') if 'rig' in state else ''
    if not customer or not rig:
        return False
    try:
        codes.customer_code(customer)
        codes.rig_code(rig)
    except codes.UnknownCode:
        return False
    return True


def _document_ready(state: dict) -> bool:
    """A template to write from, something to write, and a list to write about."""
    template = state.get('template')
    chosen = bool(template is not None and template.value
                  and template.value != 'No template found')
    wants = bool((state['pdf'].value if 'pdf' in state else False)
                 or (state['word'].value if 'word' in state else False))
    return chosen and wants and bool(state['rows'])


#: Each numbered band, with its number and what counts as having answered
#: it. The mode is answered from the start and says so: a choice card is
#: always on, so there is never a moment when that band is outstanding.
STEPS = (
    ('mode', 1, lambda state: True),
    ('common', 2, _codes_known),
    ('document', 3, _document_ready),
    ('certificates', 2,
     lambda state: any(item.ready for item in state['files'])),
)


def _draw_steps(state: dict):
    """Fill in each band's number once that band has been answered."""
    for key, number, answered in STEPS:
        spot = state.get('steps', {}).get(key)
        if spot is not None:
            spot.content = step_html(number, answered(state))


def _tick(state: dict, panels: dict):
    """
    Follow whatever this session has running.

    Redraws only when something has changed, and reports a job that has just
    stopped once. A run is followed by asking the job manager rather than by
    holding a reference to the job, so a reload picks up a run already going.
    """
    # Before the signature check below, which returns early whenever no job
    # has moved -- and typing a customer or dropping a sheet is not a job.
    _draw_steps(state)

    jobs = job_manager.get_jobs_for(state['owner'], kind=KIND)
    signature = (state.get('busy'),
                 tuple((job.id, job.status, job.progress.current,
                        job.progress.message) for job in jobs))
    if signature == state.get('_seen'):
        return
    state['_seen'] = signature

    # A fill is not a job, so it moves the busy message without moving any of
    # the job state above. Draw it and stop; there are no results to redraw.
    if state.get('_fill_running'):
        _render_actions(state, panels)
        return

    _render_results(state)

    running = [job for job in jobs
               if job.status in (JobStatus.QUEUED, JobStatus.RUNNING)]
    if running:
        state['busy'] = running[0].progress.message or running[0].name
        _render_actions(state, panels)
        return

    if state['busy'] and not state.get('_fill_running'):
        state['busy'] = None
        _render_certificates(state)
        _render_actions(state, panels)
        latest = jobs[0] if jobs else None
        if latest and latest.status == JobStatus.FAILED:
            _say(state, latest.error or 'That run failed', 'critical')
        elif latest:
            _say(state, 'Done', 'positive')


# --------------------------------------------------------------- tables

def _table_panel(state: dict) -> dict:
    with ui.element('div').classes('panel w-full'):
        with ui.row().classes('w-full items-center justify-between no-wrap') \
                .style('padding: 11px 18px; border-bottom: 1px solid var(--border);'):
            heading = ui.label('Joints').classes('panel-header') \
                .style('padding: 0; border: none;')
            counts = ui.label().style('font-size: 0.76rem; color: var(--text-muted);')
        body = ui.column().classes('w-full gap-0 sheet-body') \
            .style(f'--sheet-cols: {SHEET_COLS};')
    return {'heading': heading, 'counts': counts, 'body': body}


def _counts_text(state: dict) -> str:
    rows, problems = state['rows'], state['problems']
    chosen = _chosen(state)
    joints = 'joint' if len(rows) == 1 else 'joints'
    text = (f'{len(rows)} {joints}' if len(chosen) == len(rows)
            else f'{len(chosen)} of {len(rows)} selected')
    short = sum(1 for entry in rows if _missing_for(entry))
    if short:
        text += f', {short} cannot be certified yet'
    elif problems:
        text += f', {len(problems)} need a look'
    return text


def _render_table(state: dict):
    table = state.get('table')
    if not table:
        return
    body = table['body']
    body.clear()

    rows = state['rows']
    problems = state['problems']
    table['counts'].text = _counts_text(state)

    if not rows:
        with body:
            with ui.row().classes('w-full items-center gap-2 no-wrap')                     .style('padding: 15px 18px;'):
                ui.icon('table_rows').classes('text-base')                     .style('color: var(--text-faint);')
                ui.label('No joints yet. Add one, or upload a spreadsheet.')                     .style('font-size: 0.82rem; color: var(--text-muted);')
        return

    with body:
        with ui.element('div').classes('sheet-head'):
            everything = ui.checkbox(
                value=len(state['selected']) == len(rows)).props('dense') \
                .tooltip('Select every joint')
            everything.on_value_change(
                lambda event: _select_all(state, event.value))
            for _, title, _ in SHOWN:
                ui.label(title)
            ui.label()
            ui.label()
            ui.label()

        for index, entry in enumerate(rows):
            _table_row(state, index, entry, problems.get(index))


def _add_row(state: dict):
    """
    One more joint, typed rather than uploaded.

    Selected as it is added: a row added by hand is a row somebody is about to
    work on, and leaving it unticked would leave it out of the very next thing
    they press.
    """
    state['rows'].append(sheet.blank_row())
    state['selected'].add(len(state['rows']) - 1)
    _render_table(state)
    panels = state.get('_panels')
    if panels:
        _render_actions(state, panels)


def _remove_row(state: dict, index: int):
    """
    Drop a joint.

    The selection and the notes about what could not be filled are both held by
    position, so both are rebuilt around the gap rather than left pointing at
    whatever moved up into it.
    """
    if not 0 <= index < len(state['rows']):
        return
    state['rows'].pop(index)
    state['selected'] = {position - (1 if position > index else 0)
                         for position in state['selected'] if position != index}
    state['problems'] = {position - (1 if position > index else 0): value
                         for position, value in state['problems'].items()
                         if position != index}
    _render_table(state)
    panels = state.get('_panels')
    if panels:
        _render_actions(state, panels)


def _select_all(state: dict, wanted: bool):
    state['selected'] = set(range(len(state['rows']))) if wanted else set()
    _render_table(state)
    panels = state.get('_panels')
    if panels:
        _render_actions(state, panels)


def _toggle_row(state: dict, index: int, wanted: bool):
    if wanted:
        state['selected'].add(index)
    else:
        state['selected'].discard(index)
    counts = state.get('table', {}).get('counts')
    if counts:
        counts.text = _counts_text(state)
    panels = state.get('_panels')
    if panels:
        _render_actions(state, panels)


def _chosen(state: dict) -> List[int]:
    """
    The rows the buttons act on, in sheet order.

    Every joint is ticked when a sheet loads, so this is normally all of them.
    Indices past the end are dropped rather than trusted: the selection is held
    by position, and a shorter sheet loaded over a longer one would otherwise
    carry selections for rows that no longer exist.
    """
    return sorted(index for index in state['selected']
                  if index < len(state['rows']))


def _missing_for(entry: Dict) -> List[str]:
    """
    What this row still needs before a certificate can be written from it.

    A date is checked for being a date, not for being typed in. Presence alone
    let "TBC" through the gate, on to the document as the words TBC, and into
    Merit as today: the document and the record then disagreed, and neither
    said anything was wrong.
    """
    short = []
    for name, what in REQUIRED:
        value = entry.get(name)
        if not _has(value):
            short.append(what)
        elif name in DATE_COLUMNS and _as_date(value) is None:
            short.append(f'{what} that reads as a date (10-Aug-26)')
    return short


def _has(value) -> bool:
    return value not in (None, '') and str(value).strip().lower() not in ('', 'nan')


def _table_row(state: dict, index: int, entry: Dict,
               problems: Optional[List[str]]):
    """
    One joint, every cell editable.

    Merit is right about most joints and wrong about some, and the person
    generating the certificates knows which. Editing a cell here is the only
    alternative to going back to Excel, fixing it, and uploading again.

    Cells are borderless until pointed at, so a sheet that is usually read
    rather than typed into does not look like a wall of boxes.
    """
    missing = _missing_for(entry)
    classes = 'sheet-row'
    if problems:
        classes += ' flagged'
    elif missing:
        classes += ' short'
    cells = {}
    with ui.element('div').classes(classes) as line:
        ticked = ui.checkbox(value=index in state['selected']).props('dense')
        ticked.on_value_change(
            lambda event, i=index: _toggle_row(state, i, event.value))

        for name, _, _ in SHOWN:
            value = entry.get(name)
            if isinstance(value, datetime):
                value = fill.format_date(value)
            # on_change rather than a blur handler. A blur handler reads the
            # Python side value, which only holds what was typed once the
            # client has sent the model update, so an edit followed quickly by
            # a button press could be written back stale. The debounce keeps
            # this from being one round trip per keystroke across 350 cells.
            cell = ui.input(value=str(value or '')) \
                .props('dense borderless hide-bottom-space debounce=400') \
                .classes('sheet-cell w-full')
            cells[name] = cell
            cell.on_value_change(
                lambda event, i=index, n=name, c=cell:
                _write_cell(state, i, n, event.value, c, cells, line))

        # Straight to the joint in Merit, once a fill has found which one it is.
        with ui.element('div'):
            riser_id = entry.get('_riser_id')
            if riser_id:
                with ui.link(target=settings.MERIT_RISER_URL.format(id=riser_id),
                             new_tab=True).classes('no-underline') \
                        .style('line-height: 0;') \
                        .tooltip('Open this joint in Merit'):
                    ui.icon('open_in_new').classes('text-sm') \
                        .style(f'color: {ACCENT};')

        with ui.element('div'):
            if problems:
                ui.icon('error_outline').classes('text-sm') \
                    .style('color: var(--caution);').tooltip('\n'.join(problems))
            elif missing:
                ui.icon('block').classes('text-sm') \
                    .style('color: var(--critical);') \
                    .tooltip('No certificate can be written: this joint has no '
                             + ', no '.join(missing))

        with ui.element('div'):
            ui.button(icon='close',
                      on_click=lambda i=index: _remove_row(state, i)) \
                .props('flat dense size=xs') \
                .style('color: var(--text-faint);') \
                .tooltip('Remove this joint')


def _write_cell(state: dict, index: int, name: str, value, cell,
                cells=None, line=None):
    """
    Put an edited cell back into the row it came from.

    A date goes back as a date, so it reaches the workbook as one and the Word
    template formats it the same way it formats every other date. Text that is
    not a date the template recognises is left as typed rather than guessed at,
    and shows as typed, which is the signal that it will not be read as a date.
    """
    raw = str(value or '').strip()
    if index >= len(state['rows']):
        return

    if name in DATE_COLUMNS and raw:
        parsed = reader.parse_date(raw)
        state['rows'][index][name] = parsed if parsed else raw
    else:
        state['rows'][index][name] = raw

    # Zones follow the buoyancy rating, in the table as much as in a fill.
    # Editing a joint from slick to ten thousand feet and leaving it certified
    # for every zone would licence exactly what the rule exists to prevent.
    if name == 'BuoyRating':
        zones = fill.zones_for(raw)
        state['rows'][index]['Zones'] = zones
        if cells and 'Zones' in cells:
            cells['Zones'].value = zones
            cells['Zones'].classes(add='edited')

    cell.classes(add='edited')

    # Whether the row can be certified changes as it is typed into, so the mark
    # that says it cannot has to change with it. Only this row is redrawn: a
    # full redraw on every keystroke would take the focus out of the cell being
    # typed in.
    if line is not None and index not in state['problems']:
        line.classes(remove='short')
        if _missing_for(state['rows'][index]):
            line.classes(add='short')

    counts = state.get('table', {}).get('counts')
    if counts:
        counts.text = _counts_text(state)


def _results_panel(state: dict) -> dict:
    with ui.element('div').classes('panel w-full'):
        ui.label('Output').classes('panel-header')
        body = ui.column().classes('w-full gap-0')
    return {'body': body}


def _render_results(state: dict):
    # Asked for rather than indexed, as everything else that redraws here does.
    # Reached before the panel exists -- or from a helper that only wanted to
    # change what is selected -- indexing it raised KeyError.
    panel_parts = state.get('results')
    if not panel_parts:
        return
    body = panel_parts['body']
    body.clear()

    jobs = job_manager.get_jobs_for(state['owner'], kind=KIND)
    jobs.sort(key=lambda j: -j.created_at.timestamp())

    with body:
        if not jobs:
            with ui.row().classes('w-full items-center gap-2 no-wrap') \
                    .style('padding: 15px 18px;'):
                ui.icon('description').classes('text-base') \
                    .style('color: var(--text-faint);')
                ui.label('Certificates you generate or file will appear here') \
                    .style('font-size: 0.82rem; color: var(--text-muted);')
            return

        for index, job in enumerate(jobs[:6]):
            _result_row(state, job, first=index == 0)


def _result_row(state: dict, job, first: bool):
    if not first:
        ui.element('div').style('width: 100%; border-top: 1px solid var(--border);')
    with ui.column().classes('w-full gap-0').style('padding: 12px 18px 14px;'):
        with ui.row().classes('w-full items-center gap-3 no-wrap'):
            icon, colour = {
                JobStatus.RUNNING: ('sync', ACCENT),
                JobStatus.QUEUED: ('schedule', 'var(--text-faint)'),
                JobStatus.COMPLETED: ('check_circle', 'var(--positive)'),
                JobStatus.FAILED: ('cancel', 'var(--critical)'),
            }.get(job.status, ('help_outline', 'var(--text-faint)'))
            # A job that ran to the end is not a job that worked. Merit refusing
            # every certificate finishes cleanly, and a green tick over "1
            # Refused" says the opposite of what happened.
            if job.status == JobStatus.COMPLETED and job.summary.get('Refused'):
                icon = ('error_outline' if job.summary.get('Filed')
                        else 'cancel')
                colour = ('var(--caution)' if job.summary.get('Filed')
                          else 'var(--critical)')
            ui.icon(icon).classes('text-lg').style(f'color: {colour};')

            with ui.column().classes('gap-0 min-w-0').style('flex: 1;'):
                ui.label(job.name).style('font-size: 0.85rem; font-weight: 540;')
                ui.label(job.progress.message or
                         job.created_at.strftime('%d %b %Y at %H:%M')) \
                    .style('font-size: 0.76rem; color: var(--text-muted);')

            documents = _generated_files(job)
            if job.status == JobStatus.COMPLETED and documents:
                if job.payload.get('rows'):
                    picked = _picked_names(job, documents)
                    button = ui.button(
                        f'File {len(picked)} in Merit' if picked
                        else 'File in Merit',
                        icon='cloud_upload',
                        on_click=lambda j=job: _file_generated(state, j))
                    button.props('outline no-caps dense').style(
                        f'color: {ACCENT}; height: 30px; padding: 0 12px;')
                    button.set_enabled(bool(picked))
                    if not picked:
                        button.tooltip(
                            'Every certificate in this run is already in Merit'
                            if _filed_names(job) else 'Tick the ones to file')
                ui.button(f'Download all ({len(documents)})', icon='download',
                          on_click=lambda d=documents, j=job: _download_all(d, j)) \
                    .props('unelevated no-caps dense') \
                    .style(f'background: {ACCENT}; height: 30px; padding: 0 12px;')

        if job.status == JobStatus.RUNNING:
            ui.linear_progress(value=job.progress.percentage / 100,
                               show_value=False, size='4px') \
                .props('rounded color=primary').classes('mt-3')

        if job.status == JobStatus.COMPLETED and documents:
            _document_list(state, job, documents)

        if job.summary:
            with ui.row().classes('items-baseline gap-x-6 flex-wrap') \
                    .style('padding: 10px 0 0 31px;'):
                for label, value in job.summary.items():
                    with ui.row().classes('items-baseline gap-1.5 no-wrap'):
                        ui.label(str(value)).style(
                            f'font-size: 0.95rem; font-weight: 620; color: {ACCENT};')
                        ui.label(label).style(
                            'font-size: 0.74rem; color: var(--text-muted);')


def _filed_names(job) -> set:
    """Which of a run's certificates are already in Merit."""
    return set(job.payload.get('filed_names') or [])


def _picked_names(job, documents) -> set:
    """
    Which of a run's certificates the file button will send.

    Held on the job rather than in the row that draws it, because the results
    list is rebuilt whenever anything changes and a checkbox owned by the
    drawing would forget itself every second.

    Everything not already filed, until somebody says otherwise: a run is
    generated to be filed, and boxes that read as empty while the button files
    them all anyway say two different things about the same state.
    """
    if 'to_file' not in job.payload:
        job.payload['to_file'] = [d.name for d in documents
                                  if d.name not in _filed_names(job)]
    already = _filed_names(job)
    return {name for name in job.payload['to_file'] if name not in already}


def _toggle_document(state: dict, job, name: str, wanted: bool):
    picked = set(job.payload.get('to_file') or [])
    if wanted:
        picked.add(name)
    else:
        picked.discard(name)
    job.payload['to_file'] = sorted(picked)
    _render_results(state)


def _pick_all_documents(state: dict, job, documents, wanted: bool):
    already = _filed_names(job)
    job.payload['to_file'] = ([d.name for d in documents if d.name not in already]
                              if wanted else [])
    _render_results(state)


def _generated_pairs(job) -> List[tuple]:
    """
    Each certificate a run produced, paired with the row it came from.

    generate_bulk preserves the order it was given and numbers each result, so
    the rows kept on the job line up with the documents written from them. That
    pairing is what lets a run be filed in Merit without opening a single one
    of them: the number, the serial and both dates were known before the
    document existed, and reading them back out of a PDF to learn what we
    already knew is work for no reason.
    """
    rows = job.payload.get('rows') or []
    pairs = []
    for index, entry in enumerate(job.result or []):
        if not isinstance(entry, dict) or index >= len(rows):
            continue
        document = entry.get('pdf') or entry.get('word')
        if document and Path(document).exists():
            pairs.append((rows[index], Path(document)))
    return pairs


def _file_generated(state: dict, job):
    """File a run's certificates in Merit, from what generated them."""
    site_id = job.payload.get('site_id') or _site_for(state['rig'].value or '')
    if not site_id:
        _say(state, 'No Merit site matches that rig, so there is nowhere to '
                    'file these', 'caution')
        return

    pairs = _generated_pairs(job)
    if not pairs:
        _say(state, 'Those certificates are no longer on disk', 'caution')
        return

    # Only what is ticked, and never one that is already in Merit. Filing was
    # all or nothing, so a run with one bad row could not be filed at all.
    picked = _picked_names(job, [document for _entry, document in pairs])
    pairs = [(entry, document) for entry, document in pairs
             if document.name in picked]
    if not pairs:
        _say(state, 'None of those certificates are selected', 'caution')
        return

    def go(choices):
        _busy(state, f'Filing {len(pairs)} certificates in Merit')
        asyncio.create_task(_run_file_rows(
            state=state, panels=state['_panels'], pairs=pairs, site_id=site_id,
            choices=choices, auth=session.get_auth(), owner=state['owner'],
            source_job=job,
        ))

    _filing_details(state, len(pairs), go, sample=pairs[0][0])


async def _run_file_rows(state, panels, pairs, site_id, choices, auth,
                         owner, source_job):

    job = job_manager.create_job(f'{len(pairs)} certificates to Merit',
                                 owner=owner, kind=KIND)

    def work(current_job, *_):
        done = filing.file_all(
            MeritAPIClient(auth),
            [_generated(entry, document) for entry, document in pairs],
            site_id=site_id, choices=choices,
            told=lambda at, total, name:
                current_job.progress.update(at, total, name))

        # Named rather than counted, so a run filed in two goes knows which
        # half it has already sent.
        already = list(source_job.payload.get('filed_names') or [])
        source_job.payload['filed_names'] = already + done.filed_names

        current_job.record('Filed', done.filed)
        if done.refused:
            current_job.record('Refused', done.refused)
        current_job.payload['reasons'] = done.reasons
        return done.reasons

    try:
        await job_manager.submit_job(job, work)
    except Exception as exc:
        logger.error(f"Filing failed: {exc}")
        state['busy'] = None
        _say(state, f'Filing failed: {exc}', 'critical')


def _filing_defaults() -> Dict:
    """What was filed with last time, so it is typed once and not every run."""
    try:
        store = app.storage.user
    except Exception:
        store = {}
    return {
        'issued_by': str(store.get(FILING_KEYS['issued_by']) or ''),
        'number_source': str(store.get(FILING_KEYS['number_source']) or 'certNum'),
        'is_current': bool(store.get(FILING_KEYS['is_current'], True)),
    }


def _remember_filing(choices: Dict):
    """Keep them for next time. Filing the same rig twice asks twice otherwise."""
    try:
        store = app.storage.user
    except Exception:
        return
    for name, key in FILING_KEYS.items():
        store[key] = choices[name]


#: Kept as a name here because the dialog's preview and the table both ask
#: it. The rule itself is in features/cos/filing.py, with the run that uses
#: it, so the preview cannot answer differently from the filing.
_document_number = filing.document_number


def _uploaded(certificate) -> filing.ToFile:
    """
    A certificate somebody uploaded, as the filing run needs it.

    The reference is read from Merit's riser record rather than carried on
    the item, because reader.Certificate reads the customer reference off
    the document and then does not keep it. That is the same number: the
    customer reference and the joint number are one field, written into the
    joint list by fill.py as CustomerRefNum and held by Merit as
    jointNumber. See the note on filing.ToFile.reference.
    """
    return filing.ToFile(
        name=certificate.name, document=certificate.path,
        serial=certificate.serial,
        certificate_number=certificate.certificate_number,
        reference_from_riser='jointNumber',
        issue_date=certificate.issue_date,
        expiry_date=certificate.expiry_date)


def _generated(entry: Dict, document) -> filing.ToFile:
    """One this app has just written, with its row from the joint list."""
    return filing.ToFile(
        name=document.name, document=document,
        serial=str(entry.get('SerialNum') or ''),
        certificate_number=str(entry.get('certNum') or ''),
        reference=str(entry.get('CustomerRefNum') or ''),
        issue_date=_as_date(entry.get('IssueDate')),
        expiry_date=_as_date(entry.get('NextInspectDate')))


def _filing_details(state: dict, count: int, on_confirm,
                    sample: Optional[Dict] = None):
    """
    Ask what these are being filed as, then file them.

    Filing writes to the customer's system and cannot be taken back. The three
    things Merit records that this app was deciding on its own -- who issued
    it, what number it goes under, and whether it supersedes the one before --
    were on no screen anywhere, and who issued it defaulted to a colleague.
    """
    previous = state.pop('_filing_dialog', None)
    if previous is not None:
        try:
            previous.delete()
        except Exception:
            pass

    chosen = _filing_defaults()
    controls: Dict = {}
    many = '' if count == 1 else 's'

    with ui.dialog() as dialog, ui.card().classes('p-0').style(
            'width: 520px; max-width: 94vw;'):
        with ui.column().classes('w-full gap-0'):
            with ui.row().classes('w-full items-center justify-between no-wrap').style(
                    'padding: 16px 22px 14px; border-bottom: 1px solid var(--border);'):
                ui.label(f'Filing {count} certificate{many} in Merit').style(
                    'font-size: 0.98rem; font-weight: 620;')
                ui.button(icon='close', on_click=dialog.close).props(
                    'flat dense size=sm').style('color: var(--text-faint);')

            with ui.column().classes('w-full gap-0').style('padding: 6px 22px 10px;'):
                with row('Issued by'):
                    controls['issued_by'] = ui.input(
                        value=chosen['issued_by'],
                        placeholder='The name Merit records against these').props(
                        'outlined dense hide-bottom-space').classes('w-full')

                with row('Document number'):
                    controls['number_source'] = ui.select(
                        options=dict(NUMBER_SOURCES),
                        value=chosen['number_source']).props(
                        'outlined dense hide-bottom-space').classes('w-full')
                    preview = hint('')

                with row('Current certificate'):
                    controls['is_current'] = ui.switch(
                        'This is the certificate in force',
                        value=chosen['is_current'])
                    hint('Merit shows it against the joint and stands the '
                         'previous one down. Turn it off to file a copy for '
                         'the record.')

            with ui.row().classes('w-full items-center justify-end gap-2').style(
                    'padding: 14px 22px 16px; border-top: 1px solid var(--border);'):
                note = ui.label().style(
                    'font-size: 0.76rem; color: var(--danger); margin-right: auto;')
                ui.button('Cancel', on_click=dialog.close).props(
                    'flat no-caps dense').style('color: var(--text-muted);')

                def confirm():
                    picked = {
                        'issued_by': (controls['issued_by'].value or '').strip(),
                        'number_source': controls['number_source'].value or 'certNum',
                        'is_current': bool(controls['is_current'].value),
                    }
                    # Asked for rather than left blank. It used to be filled in
                    # with somebody else's name without anyone being asked,
                    # which is worse than either, and Merit keeps what it is sent.
                    if not picked['issued_by']:
                        note.text = 'Say who is issuing these'
                        return
                    _remember_filing(picked)
                    dialog.close()
                    on_confirm(picked)

                ui.button(f'File {count} in Merit', icon='cloud_upload',
                          on_click=confirm).props('unelevated no-caps dense').style(
                    f'background: {ACCENT}; padding: 0 18px; height: 32px;')

    def show_preview():
        if not sample:
            preview.text = ''
            return
        number = _document_number(
            {'number_source': controls['number_source'].value},
            certificate_number=str(sample.get('certNum') or ''),
            serial=str(sample.get('SerialNum') or ''),
            reference=str(sample.get('CustomerRefNum') or ''))
        preview.text = (f'The first of these goes in as {number}' if number
                        else 'The first of these has nothing in that column')

    controls['number_source'].on_value_change(lambda _: show_preview())
    show_preview()

    state['_filing_dialog'] = dialog
    dialog.open()


def _as_date(value):
    """
    A row's date, whether it is already one or was typed as text.

    None when it is neither. This used to fall back to the current date, which
    meant a cell nobody could read was filed against the customer's joint as
    today rather than refused, and quietly.
    """
    if isinstance(value, datetime):
        return value
    return reader.parse_date(value)


def _generated_files(job) -> List[Path]:
    """
    The documents a generate job produced, as paths that still exist.

    generate_bulk returns a row per certificate carrying whichever of the PDF
    and the Word file was asked for. The upload job returns something else
    entirely, so anything that is not that shape yields nothing rather than
    raising.
    """
    found = []
    for entry in (job.result or []):
        if not isinstance(entry, dict):
            continue
        for key in ('pdf', 'word'):
            path = entry.get(key)
            if path and Path(path).exists():
                found.append(Path(path))
    return found


def _document_list(state: dict, job, documents: List[Path]):
    """
    Every certificate in the run: downloadable on its own, and tickable.

    Filing was all or nothing, so a run of forty with one that should not go
    could not be filed at all. One already in Merit shows as filed and has no
    box, because filing it twice puts two of the same certificate on the joint.
    """
    already = _filed_names(job)
    picked = _picked_names(job, documents)
    fileable = [d for d in documents if d.name not in already]

    if fileable and job.payload.get('rows'):
        with ui.row().classes('w-full items-center gap-2 no-wrap') \
                .style('padding: 8px 0 2px 31px;'):
            every = ui.checkbox(value=len(picked) == len(fileable)).props('dense')
            every.on_value_change(
                lambda event: _pick_all_documents(state, job, documents,
                                                  event.value))
            ui.label(f'{len(picked)} of {len(fileable)} to file'
                     + (f', {len(already)} already in Merit' if already else '')) \
                .style('font-size: 0.74rem; color: var(--text-muted);')

    with ui.column().classes('w-full gap-0') \
            .style('padding: 4px 0 0 31px; max-height: 210px; overflow-y: auto;'):
        for document in documents:
            with ui.row().classes('w-full items-center gap-2 no-wrap') \
                    .style('padding: 3px 0;'):
                if document.name in already:
                    ui.icon('check_circle').classes('text-sm') \
                        .style('color: var(--positive);') \
                        .tooltip('Already in Merit')
                elif job.payload.get('rows'):
                    box = ui.checkbox(
                        value=document.name in picked).props('dense')
                    box.on_value_change(
                        lambda event, n=document.name:
                            _toggle_document(state, job, n, event.value))
                else:
                    ui.icon('description').classes('text-sm') \
                        .style('color: var(--text-faint);')

                ui.label(document.name).style(
                    'font-size: 0.76rem; flex: 1; min-width: 0; overflow: hidden;'
                    'text-overflow: ellipsis; white-space: nowrap;'
                    + ('color: var(--text-muted);' if document.name in already
                       else ''))
                ui.label(_size_of(document)).style(
                    'font-size: 0.72rem; color: var(--text-faint);')
                ui.button(icon='download',
                          on_click=lambda d=document: _download_one(d)) \
                    .props('flat dense size=xs').style(f'color: {ACCENT};')


def _download_one(document: Path):
    if not document.exists():
        ui.notify('That certificate is no longer on disk', type='negative')
        return
    ui.download.file(document, document.name)


async def _download_all(documents: List[Path], job):
    """
    Every certificate in the run, as one zip.

    This replaces a button that opened the output folder. Opening a folder
    works only while the server and the browser are the same machine, which
    stops being true the moment this is deployed, and downloading forty four
    certificates one at a time is not a workflow either.

    Zipped in a worker: deflating forty certificates on the event loop is
    every browser on the server waiting for one person's download. What is
    said about it, and the download itself, happen back on the loop.
    """
    live = [document for document in documents if document.exists()]
    if not live:
        ui.notify('Those certificates are no longer on disk', type='negative')
        return
    if len(live) == 1:
        _download_one(live[0])
        return

    try:
        archive, missing = await asyncio.to_thread(
            _zip, live, f'Certificates_{job.created_at:%Y%m%d_%H%M}.zip')
    except OSError as exc:
        logger.error(f'Could not build the zip: {exc}')
        ui.notify('Could not build the zip. The certificates are still '
                  'listed above and can be downloaded one at a time.',
                  type='negative')
        return

    if archive is None:
        ui.notify('Those certificates are no longer on disk', type='negative')
        return
    if missing:
        ui.notify(f'{len(missing)} of {len(live)} are no longer on disk and '
                  f'are not in the zip: {", ".join(missing[:3])}'
                  + (' ...' if len(missing) > 3 else ''), type='warning')
    ui.download.file(archive, archive.name)


def _zip(live: List[Path], name: str):
    """
    The certificates in one zip: (where it is, the names that had gone).

    Checked for existing a moment ago and checked again per file, because
    housekeeping sweeps outputs/ on its own schedule and can take one between
    the two. A certificate that has gone is named rather than silently left
    out of the zip somebody then sends on. If every one has gone there is no
    zip, rather than an empty one, and nothing half built is left behind.
    """
    folder = settings.COS_OUTPUTS_DIR
    archive = None
    try:
        folder.mkdir(parents=True, exist_ok=True)
        archive = files.reserve_unique_path(folder, name)
        missing = []
        with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as bundle:
            for document in live:
                try:
                    bundle.write(document, document.name)
                except OSError:
                    missing.append(document.name)
    except OSError:
        if archive is not None:
            archive.unlink(missing_ok=True)
        raise
    if len(missing) == len(live):
        archive.unlink(missing_ok=True)
        return None, missing
    return archive, missing


def _size_of(path: Path) -> str:
    try:
        size = float(path.stat().st_size)
    except OSError:
        return ''
    if size < 1024:
        return f'{size:.0f} B'
    for unit in ('KB', 'MB', 'GB'):
        size /= 1024
        if size < 1024 or unit == 'GB':
            return f'{size:.1f} {unit}'
    return ''


# ------------------------------------------------------ the dictionaries

def _edit_codes(state: dict):
    """
    Edit the two dictionaries a certificate is named from.

    Every entry is editable where it sits. The first version could only add and
    delete, so correcting one character of a code meant removing the entry and
    typing it again from memory, and the name is the part that must not be
    retyped: it is what the site search runs on.
    """
    # Built fresh each time, so the last one goes. Without this, opening the
    # dictionary ten times leaves ten dialogs in the page, each holding its own
    # copy of the tables and its own handlers.
    previous = state.pop('_codes_dialog', None)
    if previous is not None:
        try:
            previous.delete()
        except Exception:
            pass

    current = codes.all_codes()
    tables = {'customers': dict(current['customers']),
              'rigs': dict(current['rigs'])}
    redraw = {}

    with ui.dialog() as dialog, ui.card().classes('p-0') \
            .style('width: 720px; max-width: 94vw;'):
        with ui.column().classes('w-full gap-0'):
            with ui.row().classes('w-full items-center justify-between no-wrap') \
                    .style('padding: 16px 22px 14px;'
                           'border-bottom: 1px solid var(--border);'):
                ui.label('Certificate number codes') \
                    .style('font-size: 0.98rem; font-weight: 620;')
                ui.button(icon='close', on_click=dialog.close) \
                    .props('flat dense size=sm') \
                    .style('color: var(--text-faint);')

            with ui.column().classes('w-full gap-0') \
                    .style('padding: 4px 22px 8px; max-height: 62vh;'
                           'overflow-y: auto;'):
                _code_section(tables, 'customers', 'Customers',
                              'Customer', '1001', redraw,
                              _customer_names_in_merit())

                suggestions = ui.element('div').classes('w-full')
                _code_section(tables, 'rigs', 'Rigs',
                              'Site in Merit', 'DAQ', redraw,
                              _merit_sites(), extra=suggestions, fixed=True)

            with ui.row().classes('w-full items-center justify-end gap-2') \
                    .style('padding: 14px 22px 16px;'
                           'border-top: 1px solid var(--border);'):
                ui.button('Cancel', on_click=dialog.close) \
                    .props('flat no-caps dense').style('color: var(--text-muted);')

                def keep():
                    # Checked again here, not only as each is typed: a code
                    # edited in its row is held as typed, and nothing is
                    # written while any of them could not be a number.
                    try:
                        codes.save(tables['customers'], tables['rigs'])
                    except codes.InvalidCode as exc:
                        ui.notify(str(exc), type='warning', multi_line=True)
                        return
                    state['customer'].options = _known_and_merit(
                        tables['customers'], _customer_names_in_merit())
                    state['customer'].update()
                    state['rig'].options = _known_and_merit(
                        tables['rigs'], _merit_sites())
                    state['rig'].update()
                    if state.get('describe_number'):
                        state['describe_number']()
                    dialog.close()
                    ui.notify('Codes saved', type='positive')
                ui.button('Save codes', on_click=keep) \
                    .props('unelevated no-caps dense') \
                    .style(f'background: {ACCENT}; padding: 0 18px; height: 32px;')

    state['_codes_dialog'] = dialog
    dialog.open()


def _code_section(tables: dict, kind: str, title: str, name_hint: str,
                  code_example: str, redraw: dict, choices: List[str],
                  extra=None, fixed: bool = False):
    """
    One dictionary: a heading that counts it, its entries, and a row to add to.

    The name comes from Merit where Merit has it, because that name is what the
    site search runs on and a code attached to anything else finds no joints.
    It is a plain field rather than a list, so a customer Merit has never heard
    of can still be named: an account is opened when somebody gets round to it,
    and a certificate is written for whoever the work was done for.
    """
    with ui.row().classes('w-full items-baseline gap-2 no-wrap') \
            .style('padding: 16px 0 4px;'):
        ui.label(title).classes('section-label').style('margin-bottom: 0;')
        count = ui.label().style('font-size: 0.72rem; color: var(--text-faint);')

    with ui.element('div').classes('code-head'):
        ui.label('Name')
        ui.label('Prints as')
        ui.label('Code')
        ui.label()

    listing = ui.column().classes('w-full gap-0')

    with ui.element('div').classes('code-add'):
        if fixed:
            # A rig has to be a site Merit holds, so this list is the whole of
            # what a code can be attached to.
            name_input = ui.select(options=sorted(choices), with_input=True,
                                   label=name_hint)                 .props('outlined dense hide-bottom-space use-input '
                       'options-dense').classes('w-full')
        else:
            name_input = _name_field(choices, name_hint).classes('w-full')
        label_input = ui.input(placeholder='same') \
            .props('outlined dense hide-bottom-space').classes('w-full') \
            .tooltip('What the certificate prints, if not the name on the left')
        code_input = ui.input(placeholder=code_example) \
            .props('outlined dense hide-bottom-space').classes('w-full')

        def add():
            name = (name_input.value or '').strip()
            code = (code_input.value or '').strip()
            if not name:
                ui.notify('Give it a name', type='warning')
                return
            if not code:
                ui.notify(f'{name} needs a code', type='warning')
                return
            try:
                code = codes.check_code(code, name)
            except codes.InvalidCode as exc:
                ui.notify(str(exc), type='warning', multi_line=True)
                return
            tables[kind][name] = codes.Code(
                code=code, label=(label_input.value or '').strip() or name)
            name_input.value = None
            label_input.value = ''
            code_input.value = ''
            draw()
            if 'suggest' in redraw:
                redraw['suggest']()
        ui.button(icon='add', on_click=add).props('flat dense') \
            .style(f'color: {ACCENT};').tooltip('Add')

    if extra is not None:
        _merit_suggestions(tables, redraw, extra)

    def draw():
        listing.clear()
        count.text = f'{len(tables[kind])}'
        with listing:
            if not tables[kind]:
                ui.label('Nothing here yet.').classes('code-empty')
                return
            for name in sorted(tables[kind]):
                _code_row(tables, kind, name, draw, redraw)

    redraw[kind] = draw
    draw()


def _code_row(tables: dict, kind: str, name: str, draw, redraw):
    """
    One entry, editable where it sits.

    The name is not editable. It is the key, it is what the site search runs
    on, and changing it in place would silently orphan the entry rather than
    rename it; remove it and add it back under the name that is wanted.
    """
    entry = tables[kind][name]

    def revise(label=None, code=None):
        held = tables[kind][name]
        tables[kind][name] = codes.Code(
            code=(code if code is not None else held.code).strip() or held.code,
            label=(label if label is not None else held.label).strip() or name)

    with ui.element('div').classes('code-row'):
        ui.label(name).classes('code-name').tooltip(name)

        printed = ui.input(value='' if entry.label == name else entry.label,
                           placeholder='same') \
            .props('dense borderless hide-bottom-space debounce=300') \
            .classes('code-cell')
        printed.on_value_change(lambda event: revise(label=event.value or name))

        code_cell = ui.input(value=entry.code) \
            .props('dense borderless hide-bottom-space debounce=300') \
            .classes('code-cell code-strong')
        def recode(event):
            revise(code=event.value)
            # Said as it is typed, so the warning on Save is not the first
            # anyone hears of it.
            try:
                codes.check_code(tables[kind][name].code, name)
            except codes.InvalidCode as exc:
                ui.notify(str(exc), type='warning', multi_line=True)
        code_cell.on_value_change(recode)

        def drop():
            tables[kind].pop(name, None)
            draw()
            redraw.get('suggest', lambda: None)()
        ui.button(icon='close', on_click=drop).props('flat dense size=xs') \
            .style('color: var(--text-faint);').tooltip(f'Remove {name}')


def _merit_suggestions(tables: dict, redraw: dict, holder):
    """
    Rigs whose code Merit already publishes in its own site names.

    "Deepwater Luanda (DSL) - Onshore" says the code is DSL. Reading that is not
    a guess; offering it rather than applying it is, because the certificate
    number depends on it.
    """
    found = _rigs_in_merit()

    def offer():
        missing = {name: entry for name, entry in found.items()
                   if name not in tables['rigs']}
        holder.clear()
        if not missing:
            return
        with holder:
            with ui.row().classes('w-full items-center gap-2 no-wrap') \
                    .style('padding: 8px 0 0;'):
                ui.icon('lightbulb_outline').classes('text-sm') \
                    .style('color: var(--text-faint);')
                ui.label('One more rig carries a code in Merit’s own site '
                         'names' if len(missing) == 1 else
                         f'{len(missing)} more rigs carry a code in '
                         f'Merit’s own site names') \
                    .style('font-size: 0.74rem; color: var(--text-muted);')

                def adopt():
                    tables['rigs'].update(missing)
                    redraw['rigs']()
                    offer()
                ui.button('Add them', on_click=adopt) \
                    .props('flat dense no-caps size=sm') \
                    .style(f'color: {ACCENT};')

    redraw['suggest'] = offer
    offer()


def _merit_sites() -> List[str]:
    """
    Every site Merit holds, named exactly as Merit names it.

    Not a rig name derived by cutting the location off. A rig can be several
    sites and they hold different joints: this roster has Corcovado offshore and
    twice onshore, and fourteen rigs in all whose derived names collide. Deriving
    one name for them meant the fill searched whichever site came first, which
    is a wrong answer that looks like a right one.
    """
    return sorted({site.name.strip() for site in sites.sites() if site.name.strip()})


def _customer_names_in_merit() -> List[str]:
    """Every account Merit holds. A customer on a certificate is one of these."""
    return sorted({site.account.strip() for site in sites.sites()
                   if site.account and site.account.strip()})


def _name_field(choices: List[str], placeholder: str = ''):
    """
    A list to browse and a box to type in.

    Both halves are needed and each alone was wrong. A dropdown over what Merit
    holds cannot name a customer Merit has never heard of; a plain field that
    completes as you type shows no list at all, so there is nothing to pick from
    and no way to see what is already there.

    Quasar takes a name that is not on the list when Enter is pressed, and says
    so nowhere, which comes to the same thing as not taking one. The empty
    result is where a person finds out, so that is where it is said.
    """
    field = ui.select(options=sorted(choices), with_input=True,
                      new_value_mode='add-unique', label=placeholder or None) \
        .props('outlined dense hide-bottom-space use-input options-dense '
               'input-debounce=0')
    with field.add_slot('no-option'):
        with ui.row().classes('items-center gap-2 no-wrap') \
                .style('padding: 8px 14px;'):
            ui.icon('keyboard_return').classes('text-sm') \
                .style('color: var(--text-faint);')
            ui.label('Press Enter to use the name you typed') \
                .style('font-size: 0.76rem; color: var(--text-muted);')
    return field


def _known_and_merit(table: Dict[str, str], from_merit: List[str]) -> List[str]:
    """
    Everything with a code, and everything Merit knows, in one list.

    Offering only the names that already have a code hides the gap: a rig that
    is in Merit and not in the dictionary is simply not there to pick, and
    nothing on screen says why. Picking one without a code says so instead.
    """
    return sorted(set(table) | set(from_merit))


def _rigs_in_merit() -> Dict[str, codes.Code]:
    """
    Sites whose code Merit already publishes in its own name.

    "Deepwater Luanda (DSL) - Onshore" says the code is DSL and the rig is
    Deepwater Luanda. Both come out of it: the entry keeps the site's whole
    name, because that is what holds the joints, and the rig name without the
    code or the location is what the certificate prints. Reading it is not a
    guess; offering it rather than applying it is, because a certificate number
    depends on it.
    """
    found = {}
    for site in sites.sites():
        match = re.match(r'^(.*?)\s*\(([A-Z]{2,5})\)', site.name.strip())
        if not match:
            continue
        printed = ' '.join(match.group(1).split())
        found[site.name.strip()] = codes.Code(code=match.group(2), label=printed)
    return found
