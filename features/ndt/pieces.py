"""
The small parts every section of the NDT page draws with.

A section that folds and remembers whether it was open, a row of chips to
choose from, and the check that an element still has a page to be drawn on.
"""

from typing import Dict

from nicegui import ui

from features.ndt import markup
from features.ndt.pagestate import Page


def alive(element) -> bool:
    """
    Whether an element still has a page to be drawn on.

    The work is held on the session so a reconnect finds it, and the
    elements to draw it into are held beside it. That is what lets a redraw
    arrive for a page that has gone: a second tab on the same session that
    was since closed, a run's ending or the reader loop finishing after the
    tab did, a handler on one page drawing into elements the other page
    made. NiceGUI answers that with "the client this element belongs to has
    been deleted", from wherever the element was first touched -- and
    everything after it on the page stopped.

    Asked here rather than caught there, so a draw for a page that is gone
    is a draw that quietly does not happen.
    """
    if element is None:
        return False
    try:
        element.client
    except RuntimeError:
        return False
    return True


def fold(state: Page, key: str, name: str, note: str = '',
         shut_by_default: bool = True, step: str = '', done: bool = False,
         flush: bool = False):
    """
    A section that folds, remembering whether somebody had it open.

    The page rebuilds itself whenever a correction is made, so an open section
    would shut under the person who opened it. The state is kept here and put
    back on the element, and the browser tells us when it changes.

    Reference material starts shut and the answer starts open. What a shut
    section says on its summary line matters more than it looks: a section
    that has to be opened to find out whether it is worth opening is a section
    everybody opens.
    """
    opened = state.work.open
    is_open = opened.get(key, not shut_by_default)
    panel = ui.element('details').classes('ndt-fold w-full')
    panel._props['data-ndt-fold'] = key
    # Named for the guided tour as well. The tour's example of a fold keeps
    # this and drops the one above, which the browser reports a fold's
    # opening and shutting by: a made-up fold must not report anything.
    panel._props['data-tour'] = f'ndt-{key}'
    if is_open:
        panel._props['open'] = True
    with panel:
        with ui.element('summary'):
            # Each part its own ui.html. Emitted together they are wrapped in
            # one div and become a single flex item, and the gaps between the
            # number, the name and the note never fall.
            if step:
                ui.html(f'<span class="ndt-step{"" if done else " todo"}">'
                        f'{markup.escape(step)}</span>')
            ui.html(f'<span class="ndt-fold-name">{markup.escape(name)}</span>')
            if note:
                ui.html(f'<span class="ndt-fold-note">'
                        f'{markup.escape(note)}</span>')
        body = ui.element('div').classes(
            'ndt-fold-body' + (' flush' if flush else ''))
    return body


def folded(state: Page, said):
    """The browser saying a section was opened or shut."""
    if not isinstance(said, dict):
        return
    key = str(said.get('id') or '')
    if key:
        state.work.open[key] = bool(said.get('open'))


def picks(choices: Dict[str, str], chosen: str, field: str,
          word: bool = False, rows: bool = False) -> str:
    """
    Every choice as a chip, with what is chosen lit.

    Chips rather than a select, and markup rather than widgets. Four hundred
    joints behind a drop-down is four hundred options to scroll past; the same
    four hundred as chips under a filter is three characters and one click.
    As widgets they could not be drawn at all: a select per correction is the
    shape that stalled this page once already.
    """
    return (f'<div class="ndt-picks{" rows" if rows else ""}" '
            f'data-ndt-field="{field}">') + ''.join(
        f'<button type="button" class="ndt-pick{" word" if word else ""}'
        f'{" on" if key == chosen else ""}" data-ndt-chip="{markup.escape(key)}" '
        f'data-name="{markup.escape(str(label).lower())}" '
        f'title="{markup.escape(label)}">{markup.escape(label)}</button>'
        for key, label in choices.items()) + \
        '<div class="ndt-picks-none" hidden>Nothing matches that.</div></div>'
