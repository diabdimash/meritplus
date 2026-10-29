"""
The open report's bar: its name, renamed in place, and what can be done
with it -- duplicate, copy a template to edit, delete.

Saving a new report is here too, as every way of making one -- a copy, a
template, a fresh start -- ends with it saved under a free name and open.
"""

from dataclasses import replace
from html import escape
from typing import Dict, Optional, Sequence

from nicegui import ui

from core.logger import logger
from domain.reporting import Report
from features.reports import changes, library, look, saved, wording
from features.reports.bits import alive, option_item
from features.reports.pagestate import is_locked
from features.reports.rules import Option


def draw(state: Dict):
    spot = state.get('head')
    if not alive(spot):
        return
    spot.clear()
    report = state['chosen']
    # The page's own heading is the shell's, as on every other page; this is
    # the open report's bar, a card like the rest of what is under it.
    with spot, ui.element('section').classes('rp-card rp-head') \
            .props('aria-label="This report"'):
        with ui.element('div').classes('rp-head-text'):
            with ui.element('div').classes('rp-title-row'):
                if report is None:
                    ui.html('<h2 class="rp-title-text">New report</h2>')
                    ui.html('<span class="rp-state quiet">Saved once you '
                            'choose what a row is</span>')
                    return
                # The name is text, as long as it is; a box only to rename.
                # An input sized to its own text cut the last letters off.
                if state['renaming'] and not is_locked(state):
                    title = ui.input(value=report.name) \
                        .props('outlined dense hide-bottom-space autofocus '
                               'aria-label="Report name"').classes('rp-title')
                    state['title'] = title
                    title.on('blur', lambda: _rename(state, title.value))
                    title.on('keydown.enter',
                             lambda: _rename(state, title.value))
                    title.on('keydown.esc', lambda: _stop_rename(state))
                    ui.html('<span class="rp-title-keys">Enter to save · Esc '
                            'to cancel</span>')
                else:
                    ui.html(f'<h2 class="rp-title-text">'
                            f'{escape(report.name)}</h2>')
                    if not is_locked(state):
                        ui.button(icon='edit',
                                  on_click=lambda: start_rename(state)) \
                            .props('flat round dense size=sm '
                                   'aria-label="Rename report"') \
                            .classes('rp-title-pen').tooltip('Rename')
                kind, words = ('quiet', 'Template · read-only') \
                    if is_locked(state) else state['note']
                icon = {'saved': 'check', 'quiet': 'lock',
                        'bad': 'error_outline'}[kind]
                if not state['renaming']:
                    with ui.element('span').classes(f'rp-state {kind}'):
                        ui.icon(icon)
                        ui.html(escape(words), tag='span')
            colour = look.SOURCE_COLOURS.get(report.spine, '#5f6b7a')
            ui.html(f'<p class="rp-head-says"><span class="rp-dot" style="'
                    f'background:{colour}"></span><span>'
                    f'{escape(wording.brief(report))}</span></p>')
        if report is None:
            return
        locked = is_locked(state)
        with ui.element('div').classes('flex gap-1.5 items-center'):
            if locked:
                ui.button('Copy to edit', icon='content_copy',
                          on_click=lambda: duplicate(state)) \
                    .props('unelevated no-caps dense').classes('rp-small-btn')
            else:
                ui.button('Duplicate', icon='content_copy',
                          on_click=lambda: duplicate(state)) \
                    .props('flat no-caps dense').classes('rp-quiet-btn')
            with ui.button(icon='more_horiz') \
                    .props('flat dense aria-label="More actions"') \
                    .classes('rp-quiet-btn rp-icon-btn'):
                with ui.menu().classes('rp-menu'):
                    option_item(
                        Option('rename', 'Rename', enabled=not locked,
                               why='Templates keep their names. Copy one to '
                                   'name your own.'),
                        False, lambda _: start_rename(state))
                    option_item(Option('copy', 'Copy to edit' if locked
                                       else 'Duplicate'), False,
                                lambda _: duplicate(state))
                    option_item(
                        Option('delete', 'Delete…',
                               enabled=not is_locked(state),
                               why='Templates ship with the app.'),
                        False, lambda _: confirm_delete(state))


def _rename(state: Dict, wanted: str):
    # Enter saves, and the box going then blurs it: the second is a no-op.
    if not state['renaming']:
        return
    state['renaming'] = False
    report = state['chosen']
    wanted = (wanted or '').strip()
    if report is None or not wanted or wanted == report.name:
        draw(state)
        return
    problem = saved.name_problem(wanted)
    if problem:
        ui.notify(problem, type='warning')
        draw(state)
        return
    # A first look at the list this page has; the file, which may hold a
    # name somebody else has saved since, is asked as it saves.
    taken = {r.name for r in state['reports'] if r.name != report.name}
    if wanted in taken:
        ui.notify(f'There is already a report called {wanted}',
                  type='warning')
        draw(state)
        return
    changes.change(state, replace(report, name=wanted))


def start_rename(state: Dict):
    """Turn the name into a box, all of it selected."""
    if state['chosen'] is None or is_locked(state):
        return
    state['renaming'] = True
    draw(state)
    title = state.get('title')
    if alive(title):
        title.run_method('select')


def _stop_rename(state: Dict):
    state['renaming'] = False
    draw(state)


def duplicate(state: Dict, report: Optional[Report] = None):
    report = report or state['chosen']
    made = saved.copy_of(report, {r.name for r in state['reports']})
    keep_new(state, made)


def keep_new(state: Dict, made: Report):
    """
    Save a new report under its name or the next one free in the file --
    somebody else may have taken it since this page read the list -- and
    open it.
    """
    try:
        made = saved.keep_new(made)
    except Exception as exc:
        logger.error(f'could not save report: {exc}')
        ui.notify(not_saved(exc, 'That report could not be saved'),
                  type='negative', multi_line=True)
        return
    state['reports'] = saved.mine()
    library.choose(state, same_report(state['reports'], made) or made)


def same_report(reports: Sequence[Report],
                report: Report) -> Optional[Report]:
    """`report` as it is in a list read again, found by which report it is."""
    wanted = saved.identity(report)
    return next((r for r in reports if saved.identity(r) == wanted), None)


def not_saved(exc: Exception, words: str) -> str:
    """
    What to tell somebody a save failed with. The saved reports file
    unreadable, or a name taken, says so; anything else is the plain words.
    """
    if isinstance(exc, (saved.Unreadable, saved.NameTaken)):
        return str(exc)
    if isinstance(exc, ValueError) and str(exc):
        return str(exc)
    return words


def confirm_delete(state: Dict, report: Optional[Report] = None):
    report = report or state['chosen']
    with state['dialogs'], ui.dialog() as dialog, \
            ui.card().classes('rp-dlg'):
        dialog.on('hide', dialog.delete)
        ui.html(f'<div class="rp-dlg-title">Delete {escape(report.name)}?'
                f'</div><div class="rp-quiet" style="margin-top:6px;">The '
                f'definition goes for everyone on this deployment. Files '
                f'already downloaded are not affected.</div>')
        with ui.element('div').classes('rp-dlg-foot'):
            ui.button('Cancel', on_click=dialog.close) \
                .props('flat no-caps dense').classes('rp-quiet-btn')
            ui.button('Delete', on_click=lambda: (dialog.close(),
                                                  _delete(state, report))) \
                .props('unelevated no-caps dense color=negative') \
                .classes('rp-small-btn')
    dialog.open()


def _delete(state: Dict, report: Optional[Report] = None):
    report = report or state['chosen']
    try:
        saved.drop(report.name, report.id)
    except Exception as exc:
        logger.error(f'could not delete report {report.name!r}: {exc}')
        ui.notify(not_saved(exc, 'That report could not be deleted'),
                  type='negative', multi_line=True)
        return
    state['reports'] = saved.mine()
    chosen = state['chosen']
    if chosen is None or saved.identity(chosen) == saved.identity(report):
        library.choose(state, state['reports'][0])
    else:
        library.draw_shelves(state)
