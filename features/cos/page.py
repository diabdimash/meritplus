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

This module composes the page; each panel is drawn by its own module:

    setup_fields     customer, rig, template, numbering, output
    codes_editor     the customer and rig codes window
    templates_dialog the certificate templates window
    joint_list       the spreadsheet coming in
    table            the joints, editable
    fill_from_merit  Fill the gaps / Fill everything
    generating       Generate
    existing         existing certificates, and filing them
    filing_details   what a run is filed in Merit as
    results          the output panel, and filing a generated run
    downloads        everything handed back to the browser
    actions          the footer
    steps            the number beside each band
    state            the names every part shares, and the footer's voice
"""

from nicegui import ui

from core import session
from core.job_manager import job_manager, JobStatus
from features.cos.actions import _render_actions
from features.cos.existing import _existing_source, _render_certificates
from features.cos.joint_list import _sheet_source
from features.cos.results import _render_results, _results_panel
from features.cos.setup_fields import _common_fields, _document_fields
from features.cos.state import ACCENT, EXISTING, FROM_SHEET, KIND, _say
from features.cos.steps import _draw_steps
from features.cos.table import _render_table, _table_panel
from ui.controls import ChoiceCards, group, section
from ui.layout import app_shell, panel, require_sign_in

__all__ = ['ACCENT', 'EXISTING', 'FROM_SHEET', 'KIND', 'MODES',
           'create_cos_page']

MODES = {
    FROM_SHEET: 'Upload the joint list and generate certificates from it. '
                'Missing columns can be filled from Merit first.',
    EXISTING: 'File certificates generated elsewhere against their joints. '
              'The serial comes from the filename.',
}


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
        # The page's own redraws, which the panels ask for through the state.
        '_draw_actions': _render_actions,
        '_draw_mode': _show_mode,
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
