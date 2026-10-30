"""
Overview: every tool, in one uniform grid.

Drawn from features/registry.py, which is also what main.py uses to register
routes, so a card cannot point at a route that does not exist.

Every tool gets the same card whether or not it is built. A tool that does not
exist yet reads as unavailable through its wording and a muted treatment, not
through a different shape, so the grid stays a grid.
"""

from nicegui import ui

from features import registry
from features.home import tour
from ui.layout import app_shell, require_sign_in


def create_home_page():
    """The overview screen. Requires a Merit session, like every tool."""
    if not require_sign_in():
        return

    app_shell('Overview',
              'Tools for riser inspection reporting and certification',
              current='/', tour=tour.STEPS)

    # A responsive grid rather than a fixed three columns: cards keep a readable
    # width and a wide screen gains a column instead of stretching three cards
    # across it, which left most of the space doing nothing.
    with ui.element('div').classes('tool-grid page-width'):
        for feature in registry.FEATURES:
            _tool_card(feature)


def _tool_card(feature):
    """
    One tool.

    A flex column with the action pinned to the bottom, so every card in a row
    ends level however long its description runs.
    """
    available = feature.is_built
    card = ui.element('div').classes('panel w-full') \
        .style('display: flex; flex-direction: column; height: 100%;') \
        .props(f'data-tour={"home-tool" if available else "home-later"}')

    if available:
        card.style('cursor: pointer;')
        card.on('click', lambda r=feature.route: ui.navigate.to(r))

    with card:
        with ui.element('div').classes('panel-body') \
                .style('display: flex; flex-direction: column; flex: 1; gap: 14px;'):

            # A tinted square rather than a bare icon, so the tool's colour
            # registers without colouring the whole card.
            tint = f'{feature.colour}14' if available else 'var(--surface-sunken)'
            ink = feature.colour if available else 'var(--text-faint)'
            with ui.element('div').style(
                f'width: 38px; height: 38px; border-radius: 8px; flex-shrink: 0;'
                f'background: {tint}; display: flex;'
                f'align-items: center; justify-content: center;'
            ):
                ui.icon(feature.icon).classes('text-xl').style(f'color: {ink};')

            with ui.column().classes('gap-1').style('flex: 1;'):
                ui.label(feature.title).style(
                    'font-weight: 580; font-size: 0.95rem;'
                    + ('' if available else ' color: var(--text-muted);'))
                ui.label(feature.description).style(
                    'font-size: 0.8rem; color: var(--text-muted); line-height: 1.5;')

            # A fixed height, because "Open" with its arrow and the smaller
            # uppercase "Planned" do not occupy the same line box, and that
            # two pixel difference propagates to the whole row of cards.
            with ui.row().classes('items-center gap-1') \
                    .style('margin-top: auto; min-height: 22px;'):
                if available:
                    ui.label('Open').style(
                        f'font-size: 0.8rem; font-weight: 550; color: {feature.colour};')
                    ui.icon('arrow_forward').classes('text-sm') \
                        .style(f'color: {feature.colour};')
                else:
                    ui.label('In development' if feature.status == 'coming_soon'
                             else 'Planned').style(
                        'font-size: 0.7rem; letter-spacing: 0.06em;'
                        'text-transform: uppercase; color: var(--text-faint);')
