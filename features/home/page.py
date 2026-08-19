"""
Overview: what the app can do, and where to start.

Draws its cards from features/registry.py, which is also what main.py uses to
register routes, so a card cannot point at a route that does not exist and a new
tool appears here by being declared once.
"""

from nicegui import ui

from core import session
from features import registry
from ui.layout import app_shell

#: How a card reads for each state a tool can be in.
_STATE = {
    'active': ('Open', 'var(--accent)'),
    'coming_soon': ('In development', 'var(--text-faint)'),
    'planned': ('Planned', 'var(--text-faint)'),
}


def create_home_page():
    """The overview screen."""
    signed_in = session.get_auth().is_authenticated()

    app_shell('Overview',
              'Tools for riser inspection reporting and certification',
              current='/')

    if not signed_in:
        _sign_in_prompt()

    with ui.grid(columns=3).classes('w-full gap-4'):
        for feature in registry.FEATURES:
            _module_card(feature, signed_in)


def _sign_in_prompt():
    """Shown until someone signs in, since every tool needs Merit."""
    with ui.element('div').classes('panel w-full mb-6'):
        with ui.element('div').classes('panel-body'):
            with ui.row().classes('items-center justify-between w-full no-wrap'):
                with ui.column().classes('gap-0'):
                    ui.label('Sign in to continue') \
                        .style('font-weight: 560; font-size: 0.92rem;')
                    ui.label('These tools read and write your Merit account, '
                             'so they need your Merit credentials.') \
                        .style('font-size: 0.82rem; color: var(--text-muted);')
                ui.button('Sign in', on_click=lambda: ui.navigate.to('/login')) \
                    .props('unelevated no-caps')


def _module_card(feature, signed_in: bool):
    """One tool."""
    action, action_colour = _STATE.get(feature.status, _STATE['planned'])
    available = feature.is_built and signed_in

    card = ui.element('div').classes('panel w-full')
    if feature.is_built:
        card.style('cursor: pointer;' if signed_in else 'cursor: default;')
        if available:
            card.on('click', lambda r=feature.route: ui.navigate.to(r))

    with card:
        with ui.element('div').classes('panel-body'):
            with ui.column().classes('gap-3 w-full'):

                with ui.row().classes('items-center justify-between w-full no-wrap'):
                    ui.icon(feature.icon).classes('text-2xl').style(
                        f"color: {'var(--accent)' if feature.is_built else 'var(--text-faint)'};")
                    if not feature.is_built:
                        ui.label(action).style(
                            'font-size: 0.7rem; letter-spacing: 0.06em; '
                            'text-transform: uppercase; color: var(--text-faint);')

                with ui.column().classes('gap-1'):
                    ui.label(feature.title).style(
                        'font-weight: 580; font-size: 0.95rem;')
                    ui.label(feature.description).style(
                        'font-size: 0.8rem; color: var(--text-muted); line-height: 1.45;')

                if feature.is_built:
                    label = action if signed_in else 'Sign in to open'
                    colour = action_colour if signed_in else 'var(--text-faint)'
                    with ui.row().classes('items-center gap-1'):
                        ui.label(label).style(
                            f'font-size: 0.8rem; font-weight: 550; color: {colour};')
                        if signed_in:
                            ui.icon('chevron_right').classes('text-base') \
                                .style(f'color: {colour};')
