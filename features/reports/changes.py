"""
The one way a report in hand changes, and the page redrawn after it.

Every control hands `change` the report as it should now be. It is kept
in the file -- unless it is a template, or the name is taken -- and what
the last run found is let go if the change means it answers something
else. `redraw` draws the parts of the page again, all of them or those
named.
"""

from typing import Dict

from nicegui import ui

from core.logger import logger
from domain.reporting import Report
from features.reports import (builder, head, library, running, saved,
                              sheet_view, start, status)
from features.reports.bits import alive
from features.reports.pagestate import is_mine


def redraw(state: Dict, *parts: str):
    every = ('library', 'head', 'start', 'builder', 'status', 'sheet', 'run')
    for part in parts or every:
        {'library': library.draw, 'head': head.draw, 'start': start.draw,
         'builder': builder.draw, 'status': status.draw,
         'sheet': sheet_view.draw, 'run': running.draw}[part](state)
    runbar = state.get('runbar')
    if alive(runbar):
        runbar.set_visibility(state['view'] == 'edit'
                              and state['chosen'] is not None)


def change(state: Dict, made: Report):
    """Swap the report for a changed one, keep it, and redraw."""
    old = state['chosen']
    if old is None or made == old:
        return
    if saved.is_built_in(old.name):
        ui.notify('Built-in reports stay as they ship. Make a copy to '
                  'change it.', type='warning')
        return
    try:
        kept = saved.keep(made, replacing=old.name)
    except saved.NameTaken as exc:
        # Taken in the file since this page read the list: nothing changes.
        ui.notify(str(exc), type='warning')
        state['reports'] = saved.mine()
        redraw(state, 'library', 'head')
        return
    except Exception as exc:
        logger.error(f'could not save report {made.name!r}: {exc}')
        state['note'] = ('bad', 'Not saved')
        ui.notify(head.not_saved(exc, 'That change could not be saved'),
                  type='negative', multi_line=True)
        state['reports'] = [made if r is old else r
                            for r in state['reports']]
        state['chosen'] = made
    else:
        state['note'] = ('saved', 'Saved')
        # The list as the file has it now, with whatever anybody else has
        # saved since this page opened.
        state['reports'] = saved.mine()
        state['chosen'] = head.same_report(state['reports'], kept) or kept
    # A rename asks the same thing, and keeps the run it had; any other
    # change and what the last run found is about something else.
    if is_mine(state) and saved.definition(old) != \
            saved.definition(state['chosen']):
        state['made'] = None
        state['made_for'] = ''
        state['made_as'] = ''
        state['failed'] = ''
        state['cancelled'] = False
        state['stale'] = False
    state['editing'] = True
    redraw(state)
