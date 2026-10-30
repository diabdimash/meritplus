"""
The rail down the side of the NDT page: one card per step, and step two.

The rail is built once and the page redraws around it, so what each card has
been told is written into elements kept for the purpose rather than into the
heading. Step two is the drop: the target, what the drop came to, and the
way to start again.
"""

from datetime import datetime
from typing import List

from nicegui import ui

from features.ndt import (answer, dropzone, layout, markup, pieces, report,
                          roster)
from features.ndt import edits as corrections
from features.ndt.pagestate import Page


def card(state: Page, step: str, name: str, key: str, done: bool = False):
    """
    One step in the rail: its number, its name, and what it has been told.

    The note is kept as its own element rather than written into the heading,
    because the rail is built once and the page redraws around it. Written in,
    it would say "none chosen" for the rest of the session.
    """
    with ui.element('div').classes('ndt-card').props(f'data-tour=ndt-{key}'):
        with ui.element('div').classes('ndt-card-head'):
            # The step number is kept as its own element for the same
            # reason the note is: the rail is built once and the page redraws
            # around it, so a number written in stays grey however far
            # somebody gets.
            state.step_marks[key] = ui.html(
                f'<span class="ndt-step{"" if done else " todo"}">'
                f'{markup.escape(step)}</span>')
            ui.html(f'<span class="ndt-card-name">'
                    f'{markup.escape(name)}</span>')
            state.step_notes[key] = ui.label('').classes('ndt-card-note')
        return ui.element('div').classes('ndt-card-body')


def rail_notes(state: Page):
    """Bring the rail up to date. Cheap, and called on every draw."""
    for key, said, done in (('rigs', rig_note(state), bool(state.work.sites)),
                           ('files', files_note(state),
                            bool(state.work.filenames))):
        spot = state.step_notes.get(key)
        if pieces.alive(spot):
            spot.text = said
        step = state.step_marks.get(key)
        if pieces.alive(step):
            step.content = (f'<span class="ndt-step{"" if done else " todo"}">'
                            f'{"1" if key == "rigs" else "2"}</span>')

    read = state.work.filenames
    spot = state.drop_zone
    if pieces.alive(spot):
        spot.set_visibility(not read)
    done = state.file_done
    if pieces.alive(done):
        done.clear()
        if read:
            with done:
                _what_was_read(state)


def _what_was_read(state: Page):
    """
    What the drop came to, where the drop target was.

    The size and the folder count are what somebody checks the drop against:
    a campaign that should be a gigabyte and reads as forty megabytes was half
    copied, and no other number on this page would say so.
    """
    total = sum(state.work.sizes.get(f, 0) for f in state.work.filenames)
    # Every folder, not just the top one. "1 top folder" is true of almost
    # every drop and so says nothing; twenty six folders against a campaign
    # somebody remembers as three days of work is worth a second look.
    seen = set()
    for one in state.work.filenames:
        parts = layout.folders(one)
        for depth in range(len(parts)):
            seen.add('/'.join(parts[:depth + 1]))
    said = [report.file_size({'x': total}, 'x')] if total else []
    said.append(f'{len(seen)} folder{"" if len(seen) == 1 else "s"}')
    said.append(f'read {state.work.read_at or ""}'.strip())
    # A campaign often arrives in several drops. Saying how many of the last
    # one had already been read is the difference between a drop that did
    # nothing and a drop that was the wrong folder.
    again = state.work.again or 0
    if again:
        said.append(f'{again} already seen')
    with ui.element('div').classes('ndt-read'):
        ui.html(f'<div><div class="ndt-read-n">'
                f'{len(state.work.filenames)} files read</div>'
                f'<div class="ndt-read-l">'
                f'{markup.escape(" · ".join(x for x in said if x))}</div>'
                f'</div>')
        # Markup rather than a ui.button. A Quasar button arrives with its own
        # weight and accent colour and became the loudest thing on a card
        # whose whole job is to be finished with.
        ui.html('<button type="button" data-ndt-forget>Start again</button>')


def rig_note(state: Page) -> str:
    """
    How many rigs of how many, on the card's own heading.

    "0 of 52" rather than nothing, because a step that has not been done yet
    still has to say what it is waiting for, and how much there is to choose
    from is the thing somebody wants to know before opening the list.
    """
    chosen = len(state.work.sites)
    available = len(roster.rig_names(state))
    return f'{chosen} of {available}' if available else f'{chosen} chosen'


def files_note(state: Page) -> str:
    return f'{len(state.work.filenames)} read' if state.work.filenames \
        else 'nothing yet'


def file_fields(state: Page):
    """
    The drop target, and what has been dropped on it so far.

    No upload widget. Nothing here needs a byte of a .scn file, so asking the
    browser for the names and stopping there is both the honest thing and the
    fast one. It is also the only thing that works: a file input cannot take a
    folder, which is why dropping one on the old uploader did nothing at all.
    """
    # The target stands down once there are files. It is the biggest thing
    # in the rail and has nothing left to say after the drop; what somebody
    # wants there afterwards is what was read and a way to start over.
    state.drop_zone = ui.element('div').classes('w-full')
    with state.drop_zone:
        dropzone.draw()
    state.file_done = ui.element('div').classes('w-full')


def take(state: Page, arrived: List[tuple]) -> None:
    """
    Add what was just dropped to what is already there.

    A campaign often arrives in several drops, so they accumulate. The same
    path twice is the same file twice, and counting it twice would put a
    second scan against a tube that only had one, so duplicates are dropped
    and said out loud rather than silently.

    Sizes are kept beside the paths rather than in them. The path is the
    identity of a file and the size is a fact about it; put in the same
    string, a file that was dropped twice while somebody was still copying it
    would be two files.
    """
    already = set(state.work.filenames)
    sizes = state.work.sizes
    fresh = []
    for path, size in arrived:
        if size is not None:
            sizes[path] = size
        if path not in already:
            fresh.append(path)
            already.add(path)
    state.work.again = len(arrived) - len(fresh)
    state.work.filenames.extend(fresh)
    if fresh:
        state.work.read_at = datetime.now().strftime('%H:%M')
    answer.rematch(state)


def forget(state: Page):
    state.work.filenames = []
    state.work.sizes = {}
    state.work.edits = corrections.Edits()
    answer.rematch(state)
