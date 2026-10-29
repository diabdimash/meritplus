"""
The NDT file loader: a campaign's scans, sorted onto the joints they belong to.

An NDT campaign comes back as several hundred files with no usable folder
structure and no two inspectors naming things the same way. What somebody needs
from that pile is one answer, which joints are finished, and then for the
finished ones to reach Merit without being dragged there by hand.

The page is built around that, in the order the work happens:

    1  which rig      so there is a roster to match against
    2  the files      dropped in, however they are organised
    3  what they are  every joint, tube by tube, with the filenames written out

The third part is a table rather than a summary because at sixty joints and
eight hundred files a summary answers nothing. The question is which files
landed on which joint, and a gap in a column is the thing being looked for, so
every tube gets a row whether or not there is a file for it.

Anything the parser got wrong can be corrected, and the correction changes the
counts. Corrections are decisions kept in an Edits and applied on a fresh read
of the filenames, never written over the parse, so one can be undone and a bad
one costs nothing.

The parts that decide anything are not here. Reading a filename is in
naming.py, laying the pile out is in gather.py, placing it on the rig is in
match.py and the corrections are in edits.py, all four pure and none importing
NiceGUI. This module composes the page; each part of it is drawn by its own:

    rail        the numbered steps down the side, and the drop (step two)
    roster      step one, the rigs and their joints
    reading     step three, how the filenames are read
    answer      the column on the right, and the redraw that fills it
    table       the joints, tube by tube
    welds       the campaign's girth weld report
    asides      everything that did not count
    correcting  the two forms: which joint, and what a file is
    tomerit     step four, the panel that files to Merit
    runs        a run of uploads, as the browser reports it
    removal     taking files back off
    confirming  the second person's confirmation
    excel       the workbook out and back in
    wiring      every browser event, to the handler for it
    pieces      the folds, chips and liveness check the others share
"""

from nicegui import ui

from core import session
from features.ndt import (answer, correcting, dropzone, excel, layout,
                          pagestate, rail, roster, runs, style, wiring)
from features.ndt import edits as corrections
from ui import sitepicker
from ui.layout import app_shell, require_sign_in


def create_ndt_page():
    """Compose the page."""
    if not require_sign_in():
        return

    app_shell('NDT File Loader',
              'Scans sorted onto the joints they belong to, and filed')

    # The work is held on the browser's session rather than in this closure,
    # so a reconnect finds it again. A NiceGUI page that loses its socket is
    # rebuilt from scratch, and eight hundred filenames and an afternoon of
    # corrections are not something to lose to one dropped connection.
    mine = session.current()
    kept = mine.notes.get('ndt')
    if kept is None:
        kept = mine.notes['ndt'] = {
            'filenames': [],  # every path dropped in, in the order it arrived
            'sites': [],      # every rig chosen
            'risers': [],     # their joints, from Merit
            'edits': corrections.Edits(),
            'plan': layout.Plan(),
            'again': 0,       # duplicates ignored on the last drop
            'view': 'lines',  # which table is showing
            'order': 'joint',  # which column the table is by
            'down': False,
            'look': '',       # the joint being searched for
            'open': {},       # which sections are unfolded
            'opened': set(),  # which joints are expanded
            'tab': None,      # which did-not-count list is showing
            'hide_done': False,
            'owner': mine.id,
        }
    # The session keeps the work; this page keeps its own elements. See
    # `pagestate.OnePage`: everything set below that is a piece of this page lands on
    # it, and the rest goes through to the session's dict.
    state = pagestate.OnePage(kept)
    # Never carried across: these are rebuilt from the filenames every draw,
    # and holding them would keep a page's worth of objects alive for nothing.
    # A session saved before rigs could be chosen in the plural has no
    # such key, and its page would fail on the first read rather than
    # the upgrade being invisible.
    state.setdefault('sites', [])
    state.setdefault('sizes', {})
    state.setdefault('open', {})
    state.setdefault('order', 'joint')
    state.setdefault('down', False)
    state.setdefault('look', '')
    state.setdefault('opened', set())
    state.setdefault('tab', None)
    state['gathering'] = None
    state['survey'] = None
    state['shape'] = None
    state['tree'] = None
    state['matches'] = []
    state['asides'] = []

    ui.add_head_html(style.CSS)
    ui.add_head_html('<style>' + sitepicker.CSS + '</style>')
    ui.add_body_html(sitepicker.JS)
    dropzone.wire(lambda names: rail.take(state, names))
    wiring.wire(state)

    with ui.column().classes('w-full gap-0 page-width'):
        with ui.element('div').classes('ndt-shell w-full'):
            with ui.element('div').classes('ndt-rail'):
                with rail.card(state, '1', 'WHICH RIGS', 'rigs',
                               done=bool(state['sites'])):
                    roster.rig_fields(state)
                with rail.card(state, '2', 'THE FILES', 'files',
                               done=bool(state['filenames'])):
                    rail.file_fields(state)
                state['setup'] = ui.element('div')
            # A column with a gap, like the rail beside it. Left as a
            # plain div the three panels sat flush against each other
            # and read as one long panel with rules through it.
            state['answer'] = ui.element('div').classes('ndt-answer')

    # Whatever was read before the reload is still here; put it back on screen.
    answer.rematch(state) if state['filenames'] else answer.draw(state)


# Reached by these names from tests outside the page's own: the row patch
# that has no page to run in, the workbooks built in a worker, the riser
# choices read through the domain.
_patch_row = runs.patch_row
_to_excel = excel.to_excel
_from_excel = excel.from_excel
_riser_choices = correcting.riser_choices
