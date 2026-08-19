"""
Overview: what is available, and what is coming.

Drawn from features/registry.py, which is also what main.py uses to register
routes, so a card cannot point at a route that does not exist.

The sidebar carries navigation. This page does not repeat it as a second list of
the same names: built tools get a card with room for a description, and the
unbuilt ones sit underneath as a quiet line each rather than as six cards
competing for the same attention.
"""

from nicegui import ui

from core import session
from features import registry
from ui.layout import app_shell


def create_home_page():
    """The overview screen."""
    signed_in = session.get_auth().is_authenticated()

    app_shell('Overview',
              'Tools for riser inspection reporting and certification',
              current='/')

    if not signed_in:
        _sign_in_prompt()

    available = registry.built()
    upcoming = [f for f in registry.FEATURES if not f.is_built]

    with ui.grid(columns=3).classes('w-full gap-4 items-stretch'):
        for feature in available:
            _tool_card(feature, signed_in)

    if upcoming:
        ui.label('In development').classes('app-nav-label').style('margin-top: 28px;')
        with ui.element('div').classes('panel w-full'):
            for index, feature in enumerate(upcoming):
                _upcoming_row(feature, first=index == 0)


def _sign_in_prompt():
    """Shown until someone signs in, since every tool needs Merit."""
    with ui.element('div').classes('panel w-full mb-6'):
        with ui.element('div').classes('panel-body'):
            with ui.row().classes('items-center justify-between w-full no-wrap gap-4'):
                with ui.column().classes('gap-0'):
                    ui.label('Sign in to continue') \
                        .style('font-weight: 560; font-size: 0.92rem;')
                    ui.label('These tools read and write your Merit account, '
                             'so they need your Merit credentials.') \
                        .style('font-size: 0.82rem; color: var(--text-muted);')
                ui.button('Sign in', on_click=lambda: ui.navigate.to('/login')) \
                    .props('unelevated no-caps')


def _tool_card(feature, signed_in: bool):
    """
    One available tool.

    Laid out as a column with the action pinned to the bottom, so cards in a row
    end level regardless of how long their descriptions run.
    """
    card = ui.element('div').classes('panel w-full') \
        .style('display: flex; flex-direction: column; height: 100%;')
    if signed_in:
        card.style('cursor: pointer;')
        card.on('click', lambda r=feature.route: ui.navigate.to(r))

    with card:
        with ui.element('div').classes('panel-body') \
                .style('display: flex; flex-direction: column; flex: 1; gap: 14px;'):

            # A tinted square rather than a bare icon, so the tool's colour
            # registers without colouring the whole card.
            with ui.element('div').style(
                f'width: 38px; height: 38px; border-radius: 8px; flex-shrink: 0;'
                f'background: {feature.colour}14; display: flex;'
                f'align-items: center; justify-content: center;'
            ):
                ui.icon(feature.icon).classes('text-xl').style(f'color: {feature.colour};')

            with ui.column().classes('gap-1').style('flex: 1;'):
                ui.label(feature.title).style('font-weight: 580; font-size: 0.95rem;')
                ui.label(feature.description).style(
                    'font-size: 0.8rem; color: var(--text-muted); line-height: 1.5;')

            with ui.row().classes('items-center gap-1').style('margin-top: auto;'):
                if signed_in:
                    ui.label('Open').style(
                        f'font-size: 0.8rem; font-weight: 550; color: {feature.colour};')
                    ui.icon('arrow_forward').classes('text-sm') \
                        .style(f'color: {feature.colour};')
                else:
                    ui.label('Sign in to open').style(
                        'font-size: 0.8rem; color: var(--text-faint);')


def _upcoming_row(feature, first: bool):
    """A tool that does not exist yet. One line, not a card."""
    row = ui.row().classes('items-center gap-3 w-full no-wrap') \
        .style('padding: 13px 18px;' + ('' if first else ' border-top: 1px solid var(--border);'))
    with row:
        ui.icon(feature.icon).classes('text-lg').style(f'color: {feature.colour};')
        with ui.column().classes('gap-0 min-w-0').style('flex: 1;'):
            ui.label(feature.title).style('font-size: 0.87rem; font-weight: 540;')
            ui.label(feature.description).style(
                'font-size: 0.78rem; color: var(--text-muted);')
        ui.label('In development' if feature.status == 'coming_soon' else 'Planned') \
            .style('font-size: 0.7rem; letter-spacing: 0.05em; text-transform: uppercase;'
                   'color: var(--text-faint); white-space: nowrap;')
