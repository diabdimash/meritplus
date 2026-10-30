"""
The reports somebody keeps, down the left of the Report Builder.

Their own and the templates, each on one line with what can be done with
it there; a box to find one by its name or what it says.
"""

from html import escape
from typing import List, Optional, Sequence

from nicegui import ui

from domain.reporting import Report
from features.reports import changes, head, look, saved, wording
from features.reports.bits import alive, attrs, option_item
from features.reports.pagestate import PageState
from features.reports.rules import Option


def shown(reports: Sequence[Report], find: str) -> List[Report]:
    """The reports a search leaves, matched on the name or the sentence."""
    wanted = (find or '').strip().casefold()
    if not wanted:
        return list(reports)
    return [r for r in reports
            if wanted in r.name.casefold()
            or wanted in wording.sentence(r).casefold()]


def draw(state: PageState):
    spot = state.library
    if not alive(spot):
        return
    spot.clear()
    with spot, ui.element('div').classes('rp-lib'):
        ui.button('New report', icon='add',
                  on_click=lambda: _new(state)) \
            .props('unelevated no-caps dense').classes('rp-new w-full')
        box = ui.input(placeholder='Find a report', value=state.find) \
            .props('outlined dense clearable hide-bottom-space '
                   'aria-label="Find a report"').classes('w-full rp-find')
        with box.add_slot('prepend'):
            ui.icon('search').classes('text-sm')
        box.on_value_change(lambda e: _find(state, e.value))
        state.shelves = ui.element('div') \
            .classes('flex flex-col gap-3 w-full')
        draw_shelves(state)


def draw_shelves(state: PageState):
    spot = state.shelves
    if not alive(spot):
        return
    spot.clear()
    found = shown(state.reports, state.find)
    theirs = [r for r in found if not saved.is_built_in(r.name)]
    built = [r for r in found if saved.is_built_in(r.name)]
    searching = bool(state.find.strip())
    with spot:
        for title, items in (('Your reports', theirs),
                             ('Templates', built)):
            with ui.element('div').classes('rp-shelf').props(
                    'data-tour=rp-own' if title == 'Your reports'
                    else 'data-tour=rp-templates'):
                ui.html(f'<div class="rp-shelf-head"><span class="rp-shelf-'
                        f'name">{title}</span><span class="rp-shelf-count">'
                        f'{len(items)}</span></div>')
                if title == 'Templates':
                    ui.html('<div class="rp-shelf-hint">Ship with the app. '
                            'Copy one to make it yours.</div>')
                if not items:
                    words = ('Nothing here matches.' if searching
                             else 'None yet. Use New report above, or copy '
                                  'a template below.')
                    ui.html(f'<div class="rp-none">{words}</div>')
                # Your own reports scroll past twenty rows, so the templates
                # under them stay in reach however many there are.
                with ui.element('div').classes(
                        'rp-shelf-list' + (' own' if title == 'Your reports'
                                           else '')):
                    for report in items:
                        _library_item(state, report)


def _library_item(state: PageState, report: Report):
    """
    One report in the list, on one line: its name -- the whole sentence on
    hover -- and what can be done with it, there, rather than only once it
    is open.
    """
    chosen = state.chosen
    on = chosen is not None and chosen.name == report.name \
        and state.view == 'edit'
    built = saved.is_built_in(report.name)
    colour = look.SOURCE_COLOURS.get(report.spine, '#5f6b7a')
    with ui.element('div').classes(f'rp-item{" on" if on else ""}'):
        pick = ui.element('button').classes('rp-item-pick').props(
            'type=button' + (' aria-current=true' if on else ''))
        attrs(pick, title=wording.sentence(report))
        pick.on('click', lambda r=report: choose(state, r))
        with pick:
            ui.html(f'<span class="rp-item-name"><span class="rp-dot" '
                    f'style="background:{colour}"></span><span class="rp-'
                    f'item-text">{escape(report.name)}</span></span>',
                    tag='span').classes('flex min-w-0')
        if built:
            copy = ui.button(icon='content_copy',
                             on_click=lambda r=report: head.duplicate(state,
                                                                      r)) \
                .props('flat round dense size=sm') \
                .classes('rp-item-act').tooltip('Copy to make it yours')
            attrs(copy, aria_label=f'Copy {report.name} to make it yours')
            return
        actions = ui.button(icon='more_vert') \
            .props('flat round dense size=sm').classes('rp-item-act')
        attrs(actions, aria_label=f'Actions for {report.name}')
        with actions:
            with ui.menu().classes('rp-menu'):
                option_item(Option('rename', 'Rename'), False,
                            lambda _, r=report: _rename_from_list(state, r))
                option_item(Option('copy', 'Duplicate'), False,
                            lambda _, r=report: head.duplicate(state, r))
                option_item(Option('delete', 'Delete…'), False,
                            lambda _, r=report: head.confirm_delete(state, r))


def _rename_from_list(state: PageState, report: Report):
    """Open the report, then put the cursor in its name."""
    chosen = state.chosen
    if chosen is None or chosen.name != report.name \
            or state.view != 'edit':
        choose(state, report)
    head.start_rename(state)


def _find(state: PageState, wanted: Optional[str]):
    state.find = wanted or ''
    draw_shelves(state)


def choose(state: PageState, report: Report):
    state.chosen = report
    state.view = 'edit'
    state.editing = False
    state.renaming = False
    state.tab = ''
    state.note = ('saved', 'Saved')
    changes.redraw(state)


def _new(state: PageState):
    state.chosen = None
    state.view = 'start'
    changes.redraw(state)
