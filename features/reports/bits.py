"""
Pieces of drawing every part of the Report Builder uses: a menu entry that
says why not, a highlighted word that opens its choices, a remove button,
and the attributes that carry somebody's words.
"""

from html import escape
from typing import Callable, Sequence

from nicegui import ui

from features.reports.rules import Option


def option_item(option: Option, on: bool, on_pick: Callable[[str], None],
                show_why: bool = True, tip: str = ''):
    """A menu entry: what it is, what it gives, and why not if it cannot."""
    item = ui.menu_item(on_click=lambda: on_pick(option.value)) \
        .classes(f'rp-opt{" on" if on else ""}')
    if not option.enabled:
        item.props('disable')
    with item:
        with ui.element('div').classes('flex flex-col w-full'):
            with ui.element('div').classes('rp-opt-row'):
                ui.html(f'<span class="rp-opt-title">{escape(option.label)}'
                        f'</span>')
                if on:
                    ui.icon('check').classes('rp-tick')
            if option.hint:
                ui.html(f'<div class="rp-opt-means">{escape(option.hint)}'
                        f'</div>')
            if show_why and not option.enabled and option.why:
                ui.html(f'<div class="rp-opt-why">{escape(option.why)}'
                        f'</div>')
        if tip:
            ui.tooltip(tip).props('max-width=320px anchor="center right" '
                                  'self="center left" :offset="[8, 0]"')


def token(label: str, options: Sequence[Option], current: str,
          on_pick: Callable[[str], None], what: str, locked: bool,
          bad: bool = False):
    """A highlighted word that opens the choices for that word."""
    button = ui.button(label).props(
        'flat no-caps dense icon-right=expand_more aria-haspopup=menu') \
        .classes(f'rp-token{" bad" if bad else ""}')
    attrs(button, aria_label=f'{what}: {label}. Change')
    if locked:
        button.props(remove='icon-right')
        button.disable()
        return
    with button, ui.menu().classes('rp-menu'):
        for option in options:
            option_item(option, option.value == current,
                        lambda v: None if v == current else on_pick(v))


def add_menu(label: str, options: Sequence[Option], current,
             on_pick: Callable[[str], None], disabled: bool):
    button = ui.button(label, icon='add').props('flat no-caps dense') \
        .classes('rp-add')
    if disabled:
        button.disable()
        return
    with button, ui.menu().classes('rp-menu'):
        for option in options:
            option_item(option, option.value == current, on_pick)


def remove_button(label: str, on_click: Callable[[], None]):
    attrs(ui.button(icon='close', on_click=on_click)
          .props('flat round dense size=sm').classes('rp-x').tooltip(label),
          aria_label=label)


def why(text: str, quiet: bool = False):
    with ui.element('span').classes('rp-why-quiet' if quiet else 'rp-why'):
        ui.icon('info_outline' if quiet else 'error_outline')
        ui.html(escape(text), tag='span')


def attrs(element, **said: str):
    """
    Attributes that carry words -- a report's name, a condition's values,
    a field's description -- set as values on the element, never written
    into a props string. `aria_label` is the attribute aria-label.

    NiceGUI parses a props string, backslashes and quotes included: a
    report whose name held a backslash and an N made the parse raise, and
    the list of reports could not be drawn for anybody on the deployment;
    a name ending in a backslash came apart into attributes of its own. A
    value set here is never parsed, and the browser escapes it itself.
    """
    for name, value in said.items():
        element.props[name.replace('_', '-')] = str(value)
    element.update()
    return element


def alive(element) -> bool:
    if element is None:
        return False
    try:
        return element.client is not None
    except RuntimeError:
        return False
