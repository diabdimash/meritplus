"""
Report Builder: pick a report, pick the rigs, get a spreadsheet.

A library and a workbench. The reports somebody keeps on the left, the one
in hand on the right -- most visits are "run the monthly list" rather than
"design something", and a page opening on a blank builder makes the common
case do the rare case's work.

The workbench, top to bottom:

  What the report is   a line per choice, each joined to the one above:
                       One row per [riser] / with [the latest] [assessment]
                       / where [Status is Confirmed] / and [whether there
                       is any] [inspection] / split into [each line]. The
                       highlighted words are the controls.
  The spreadsheet      the columns as the header row of the file, each
                       tagged with the record it comes from and dragged to
                       where it should sit. Before a run a ghost of the
                       file's shape; after one, the real rows, a tab per
                       sheet.
  Run on               the rigs, what it will ask Merit for, and the run,
                       with anything stopping it listed underneath.

Every choice depends on the ones above it, and the page never decides that
itself: features/reports/rules.py says what each step allows and why not,
and this draws an option that does not fit greyed with that reason beside
it. A change that strands something already chosen marks it in red and
lists it under Run, rather than deleting what somebody built.

The look is a working tool's, not a poster's: 13px text, controls the
height of a line of it, and colour kept for what the colour means -- the
record a column comes from, and what is wrong.

What this page does not do is decide anything about reports. The shape of
one is domain/reporting.py, the fields domain/report_fields.py, what is
allowed rules.py, the reading gather.py and the workbook sheet.py.

This module composes the page; each part is drawn by its own:

  library.py     the reports down the left
  head.py        the open report's bar: rename, duplicate, delete
  start.py       the new-report screen
  builder.py     what the report is, a clause per choice
  condition.py   the dialog one condition is made in
  status.py      how the last run went
  sheet_view.py  the spreadsheet: headers, tabs, rows, the column chooser
  running.py     the run bar, the run, and what it leaves
  changes.py     the one way the report changes, and the redraw after it

with what the controls do to a report in edits.py, the preview's shape in
preview.py, and what the page holds in pagestate.py.
"""

from typing import Dict

from nicegui import ui

from core import session, sites
from features.reports import changes, look, running, saved, sheet_view
from features.reports.sheet_view import DRAG_JS
from ui import blocks, sitepicker
from ui.layout import app_shell, require_sign_in

# What the tests and the rest of the app ask this module for.
from features.reports.edits import (  # noqa: F401 -- re-exported
    LINKED_COLUMNS, SPLIT_COLUMNS, STARTING_COLUMNS, conditions_in, linked,
    moved, per_parted, place_of_column, placed, reduced, relinked, required,
    split, starting, unlinked, with_rule, without_rule)
from features.reports.library import shown  # noqa: F401 -- re-exported
from features.reports.pagestate import KIND  # noqa: F401 -- re-exported
from features.reports.preview import (  # noqa: F401 -- re-exported
    PREVIEW, PREVIEW_PER_RIG, blocks_of, gaps_in, ghost, head_of,
    merged_keys, merged_titles, rig_of, rows_html, said, spans, where_from,
    workbook_sheets)
from features.reports.running import answered  # noqa: F401 -- re-exported
from features.reports.sheet_view import (  # noqa: F401 -- re-exported
    preview_said)


def create_reports_page():
    """Compose the page."""
    if not require_sign_in():
        return

    app_shell('Report Builder',
              'Pick what each row is and which columns it carries, then run '
              'it across your rigs')
    ui.add_head_html('<style>' + blocks.CSS + sitepicker.CSS + look.CSS
                     + '</style>')
    ui.add_body_html(sitepicker.JS)
    ui.add_body_html(DRAG_JS)

    state: Dict = {
        'reports': saved.mine(),
        'chosen': None,
        'view': 'edit',
        'find': '',
        'sites': [],
        'owner': session.current().id,
        'job': None,
        'made': None,         # what the last run produced, for `made_for`
        'made_for': '',       # which report: saved.identity, not its name
        'made_as': '',        # what it asked then: saved.definition
        'failed': '',
        'cancelled': False,
        'stale': False,       # it finished, but the report had changed
        'editing': False,
        'renaming': False,
        'tab': '',
        'note': ('saved', 'Saved'),
        'seen': None,
    }
    state['chosen'] = state['reports'][0] if state['reports'] else None
    running.restore(state)

    with ui.element('div').classes('rp-shell page-width'):
        state['library'] = ui.element('section') \
            .classes('rp-card rp-lib-card').props('aria-label="Reports"')
        with ui.element('div').classes('rp-main'):
            state['head'] = ui.element('div')
            state['start'] = ui.element('div')
            state['builder'] = ui.element('div')
            state['status'] = ui.element('div')
            state['sheet'] = ui.element('div')
            state['runbar'] = ui.element('section').classes('rp-runbar') \
                .props('aria-label="Run on"')
            with state['runbar']:
                with ui.element('div').classes('rp-runbar-row'):
                    ui.html('<h2 class="rp-h">Run on</h2>')
                    state['picker'] = sitepicker.Picker(
                        roster=sites.options(), chosen=list(state['sites']),
                        on_change=lambda chosen: running.resite(state,
                                                                chosen),
                        add_label='Add rig',
                        empty_words='No rig yet', most=2, compact=True)
                    # The rigs the picker shows, which leave out any the
                    # roster no longer has -- so a run cannot include a rig
                    # that is on nobody's screen.
                    state['sites'] = list(state['picker'].chosen)
                    state['picker'].draw()
                    state['run'] = ui.element('div') \
                        .classes('rp-runbar-row')
                state['blockers'] = ui.element('div')

    # Where dialogs are made. Made inside the menu that asked for one, a
    # dialog went with the menu as it closed, and never opened.
    state['dialogs'] = ui.element('div')
    ui.on('rp_move', lambda e: sheet_view.dropped(state,
                                                  getattr(e, 'args', None)))
    ui.on('rp_step', lambda e: sheet_view.stepped(state,
                                                  getattr(e, 'args', None)))
    changes.redraw(state)
    ui.timer(0.7, lambda: running.tick(state))
