"""
The window a record is shown in: the frame, not what is in it.

Two tools open an inspection -- the analytics record rail and Gap Analysis
on a joint whose condition moved -- and for one commit only one of them had
this, so the other grew a smaller window of its own. Two windows for one
record is two answers to "what does an inspection look like", which is the
thing this module exists to prevent.

It takes plain values rather than either tool's own record type, and the
body is a callback. That is what lets one frame hold a single inspection, a
pair of them side by side, and an assessment.

`Subject` is what the two panes of a pair share -- the joint, its serial,
the rig. `PaneFacts` in ui/inspection_form.py is what they do not, and it
belongs to a column rather than to the window; see the note there.
"""

import contextlib
from dataclasses import dataclass
from typing import Callable, Optional

from nicegui import ui

from ui import palette
from ui.inspection_form import (CONDITION_COLOURS, ONE_WIDE, PAIR_WIDE,
                                PaneFacts, condition_words, grade_chip,
                                inspection_page, paired_pages, state_words,
                                worst_of)


@dataclass(frozen=True)
class Subject:
    """
    The joint a window is about.

    What both panes of a pair share. Anything that differs between the two
    inspections belongs to a column, not here.
    """

    joint: str = ''
    serial: str = ''
    rig: str = ''
    #: 'Annual', 'Major'. The newer inspection's, where there are two.
    kind: str = ''
    #: CONFIRMED, PENDING, DRAFT, REJECTED.
    state: str = 'UNKNOWN'
    #: 'inspection' or 'assessment' -- the eyebrow and the bar read from it.
    what: str = 'inspection'

    @property
    def title(self) -> str:
        return f'Joint {self.joint or self.serial or "unnamed"}'


def page_root():
    """
    The page's own container, to hang a dialog on.

    Not whichever slot the click arrived from. A record opened from the rail
    comes from the page body and worked; one opened from a link inside
    another record came from the dialog that was just deleted, so the
    replacement was parented to a dead element and simply never appeared --
    no error, no window.
    """
    try:
        return ui.context.client.content
    except Exception:                                     # noqa: BLE001
        return contextlib.nullcontext()

def _overall_fact(held):
    """The worst grade on the inspection, said once, under the joint number."""
    worst, _carriers = worst_of(held)
    if not worst:
        return
    tint = CONDITION_COLOURS.get(worst, palette.FAINT)
    with ui.element('div').classes('rec-overall'):
        grade_chip(worst, big=True)
        ui.label(condition_words(worst) or '').style(
            f'font-size: .86rem; font-weight: 600; color: {tint};')
        ui.label('Overall condition').classes('rec-label')

def _record_bar(dialog, is_inspection: bool):
    """The strip along the top: what this window is, and a way out of it."""
    with ui.element('div').classes('rec-bar w-full'):
        ui.label('Inspection record' if is_inspection
                 else 'Assessment record').classes('rec-kind')
        ui.html('<button class="rec-shut" type="button" '
                'aria-label="Close">&times;</button>').on(
            'click', dialog.close)

def long_date(when) -> str:
    """
    A date with its century, for a record that is about dates.

    An inspection's date is incidental to it and reads fine as "23 Aug 26".
    An assessment sets a date five years out and is read against others, so
    the year is written in full.
    """
    return when.strftime('%d %b %Y') if when else '-'

def _waiting():
    with ui.column().classes('w-full items-center gap-2').style(
            'padding: 60px 0;'):
        ui.spinner(size='lg').props(f'color=primary')
        ui.label('Asking Merit for this record...').style(
            'font-size: 0.8rem; color: var(--text-muted);')


def _record_trouble(held: str):
    with ui.column().classes('w-full items-center gap-2').style(
            'padding: 50px 24px;'):
        ui.icon('cloud_off').style(
            f'font-size: 2rem; color: {palette.CONDITION[5]};')
        ui.label(held.replace('failed: ', 'Could not read it - ')).style(
            f'font-size: 0.8rem; color: {palette.CONDITION[5]};'
            'text-align: center; line-height: 1.5;')


def show(*, subject: Subject, held=None, facts: Optional[PaneFacts] = None,
         older=None, older_facts: Optional[PaneFacts] = None, api=None,
         facts_rows=(), under_title: Optional[Callable] = None,
         body: Optional[Callable] = None,
         foot: Optional[Callable] = None, open_at=None):
    """
    Draw the window and open it. Returns the dialog, so a caller can keep it.

    `held` is the record: an Inspection, a string saying why it could not be
    read, or None while it is still being read. `older` and `older_facts`
    turn it into a pair. `body` overrides the inspection page, which is how
    an assessment uses the same frame.

    `facts_rows` are the label-and-value pairs down the right of the head,
    and they are drawn only when there is one record to describe. A window
    holding two showed the newer one's above both columns and the older
    one's above neither.

    Must be called where there is a slot to build in -- from an event
    handler NiceGUI awaits, not from a task started beside one. See
    `page_root`.
    """
    paired = older is not None
    wide = PAIR_WIDE if paired else ONE_WIDE
    with ui.dialog() as dialog, ui.card().classes('rec p-0').style(
            f'width: {wide}px; max-width: 96vw; max-height: 94vh;'
            'border: 1px solid var(--rec-edge); border-radius: 10px;'
            'box-shadow: 0 14px 38px rgba(26,29,33,.15),'
            ' 0 2px 6px rgba(26,29,33,.06); overflow: hidden;'):
        with ui.column().classes('w-full gap-0').style('max-height: 94vh;'):
            _record_bar(dialog, subject.what == 'inspection')
            _head(subject, held, facts_rows if not paired else (),
                  under_title, paired)

            if body is not None:
                body()
            elif held in (None, 'asking'):
                _waiting()
            elif isinstance(held, str):
                _record_trouble(held)
            elif paired:
                paired_pages(held, older if not isinstance(older, str)
                             else None, api, facts or PaneFacts(),
                             older_facts or PaneFacts())
            else:
                inspection_page(held, api, open_at=open_at)

            with ui.element('div').classes('rec-foot w-full'):
                if foot is not None:
                    foot(dialog)
                # `ui.html` wraps what it is given in a div, and the div
                # is the flex child -- so the margin that pushes the way
                # out to the right belongs on the element, not on the
                # button inside it. Written into the markup it did nothing,
                # and with one thing in the foot, Close sat on the left.
                ui.html('<button class="rec-btn go" type="button">Close'
                        '</button>').classes('rec-btn-out').on(
                    'click', dialog.close)

    dialog.open()
    return dialog


def _head(subject: Subject, held, facts_rows, under_title,
          paired: bool = False):
    """
    The joint, what was done to it, and how it came out.

    The overall condition sits here, under the joint number, because it is
    the one thing the whole record adds up to and everything below is the
    working.
    """
    name, tint = state_words(str(subject.state or 'UNKNOWN').upper())
    # Nothing on the right in a pair, so nothing to spread towards it.
    with ui.element('div').classes(
            'rec-head w-full' + (' rec-head-pair' if paired else '')):
        with ui.element('div'):
            # The eyebrow is the line above the joint number, and in a
            # pair the kind and state belonged to a column rather than to
            # the window -- each says its own. Left empty it was a band of
            # nothing above the title, so it holds the rig: the one fact
            # both columns share and neither has room for. Here rather
            # than off to the right, where it was a lone label facing a
            # hand's width of gap.
            with ui.element('div').classes('rec-eyebrow'):
                if paired:
                    ui.label('Rig').classes('rec-label')
                    ui.element('div').classes('rec-split')
                    ui.label(subject.rig or 'not named').classes('rec-label')
                else:
                    ui.label(f'{subject.kind or "Record"} '
                             f'{subject.what}').classes('rec-label')
                    ui.element('div').classes('rec-split')
                    ui.label(name).classes('rec-label').style(
                        f'color: {tint};')

            with ui.element('h1').classes('rec-title'):
                ui.label(subject.title)
                if subject.serial:
                    ui.label(subject.serial).classes('rec-serial')

            if under_title is not None:
                under_title()
            elif held is not None and not isinstance(held, str):
                _overall_fact(held)

        if facts_rows:
            with ui.element('div').classes('rec-facts'):
                for label, value in facts_rows:
                    with ui.element('div').classes('rec-fact'):
                        ui.label(label).classes('rec-label')
                        ui.label(str(value)).classes('rec-fact-v')
