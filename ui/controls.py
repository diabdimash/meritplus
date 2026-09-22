"""
The form vocabulary the tool pages share.

These were written for the disposition page and are here because the COS page
needs the same ones. Two pages that ask a user to choose between two report
formats and a user to choose between two working modes should not be answering
that with two different looking controls.

Nothing here wraps a Quasar widget. Both pickers began as one -- a button toggle
for the grades, selectable chips for the types -- and both looked wrong for it:
the toggle rendered as bare digits with no group border, the chips came out
cramped around a check mark, and neither could be fixed without fighting
Quasar's own stylesheet from outside. Owning the markup is what makes them
consistent. The styling lives in ui/theme.py under Forms and Choice cards.
"""

from contextlib import contextmanager
from typing import Callable, Dict, List, Optional

from nicegui import ui


def step_html(number: int, done: bool) -> str:
    """A step's number, filled once its step has been answered, grey until."""
    return f'<span class="ndt-step{"" if done else " todo"}">{number}</span>'


def section(label: str, step=None, done: bool = False):
    """
    A band heading inside a panel, with its step number where it has one.

    The number is drawn rather than spelled: `section('1  Which rig')` put
    a digit in a string, where every other page draws it in a circle, and
    the two renderings of one idea are what made these pages look like a
    different generation of the app.

    `done` is the point of the circle. Filled means the band has been
    answered -- every choice in it selected or specified -- and grey means
    it has not, so the form read top to bottom shows how far somebody has
    got. Drawing it filled regardless, which is what the first version of
    this did, is the component saying the opposite of what is happening.

    Returns the element holding the number, so a page that learns later
    that a band is behind somebody can write the filled circle into it
    without redrawing the band. A heading drawn once with a number in it
    stays as drawn, which is the fault the NDT rail carries a note about.
    `None` when there is no number.
    """
    spot = None
    with ui.element('div').classes('section-label'):
        if step is not None:
            spot = ui.html(step_html(step, done))
        ui.label(label)
    return spot


@contextmanager
def group():
    """A band of related rows, ruled off from the band before it."""
    with ui.element('div').classes('form-group w-full'):
        yield


@contextmanager
def row(label: str):
    """One setting: its name on the left, its control and any hint on the right."""
    with ui.element('div').classes('form-row w-full') as element:
        ui.label(label).classes('form-label')
        with ui.column().classes('gap-1 w-full min-w-0'):
            yield element


def hint(text: str = ''):
    return ui.label(text).classes('form-hint')


class Segmented:
    """
    A band of options, one or several of which are on.

    Single choice exposes `.value` the way a NiceGUI toggle does; multiple
    choice exposes `is_on`.
    """

    def __init__(self, options: Dict, multiple: bool = False, value=None):
        self.multiple = multiple
        if multiple:
            self._on = set(options) if value is None else set(value)
        else:
            self._on = {value if value in options else next(iter(options))}
        self._cells = {}
        self._listeners: List[Callable] = []

        with ui.element('div').classes('pick-group'):
            for key, text in options.items():
                cell = ui.element('div').classes('pick')
                with cell:
                    ui.label(text)
                cell.on('click', lambda k=key: self._clicked(k))
                self._cells[key] = cell
        self._paint()

    @property
    def value(self):
        """The chosen key. Single choice only; ask `is_on` when multiple."""
        return next(iter(self._on))

    def is_on(self, key) -> bool:
        return key in self._on

    def on_change(self, listener: Callable):
        self._listeners.append(listener)

    def _clicked(self, key):
        if self.multiple:
            self._on.symmetric_difference_update({key})
        elif key in self._on:
            return
        else:
            self._on = {key}
        self._paint()
        for listener in self._listeners:
            listener()

    def _paint(self):
        for key, cell in self._cells.items():
            cell.classes(remove='on')
            if key in self._on:
                cell.classes(add='on')


class ChoiceCards:
    """
    A set of choices as cards, each saying what it does.

    A toggle with a sentence underneath makes you choose first and find out
    second. Every sentence is on screen before anything is picked.

    Presents `.value` like a NiceGUI toggle, so a form reads it the same way.
    """

    def __init__(self, options: Dict[str, str], value: Optional[str] = None):
        self.value = value if value in options else next(iter(options))
        self._cards = {}
        self._listeners: List[Callable] = []

        with ui.element('div').classes('choice-row'):
            for name, description in options.items():
                card = ui.element('div').classes('choice')
                with card:
                    ui.label(name).classes('choice-name')
                    ui.label(description).classes('choice-note')
                card.on('click', lambda n=name: self.select(n))
                self._cards[name] = card
        self._paint()

    def select(self, name: str):
        if name == self.value or name not in self._cards:
            return
        self.value = name
        self._paint()
        for listener in self._listeners:
            listener()

    def on_change(self, listener: Callable):
        self._listeners.append(listener)

    def _paint(self):
        for name, card in self._cards.items():
            card.classes(remove='selected')
            if name == self.value:
                card.classes(add='selected')
