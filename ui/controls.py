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


def section(label: str, step=None):
    """
    A band heading inside a panel, with its step number where it has one.

    The number is drawn rather than spelled: `section('1  Which rig')` put
    a digit in a string, where every other page draws it in a circle, and
    the two renderings of one idea are what made these pages look like a
    different generation of the app.

    `.section-step` and not `.ndt-step`. The second is filled when its step
    is done and grey until then, which is progress along a rail; a band
    here is a section of one form in the order it is meant to be read, and
    two of them arrive already answered because their choice has a
    default. Drawn with the filled circle they all said "done" from the
    moment the page opened.
    """
    with ui.element('div').classes('section-label'):
        if step is not None:
            ui.html(f'<span class="section-step">{step}</span>')
        ui.label(label)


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
