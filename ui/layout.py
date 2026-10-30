"""
The app shell: one sidebar, one content area, on every page.

Each page used to draw its own header, with its own gradient and its own copy of
the sign in controls. Navigation lived only on the overview, so moving between
tools meant going back first. This puts navigation and identity in one place.

A page calls ``app_shell(...)`` once and then builds its content as before::

    def create_disposition_page():
        app_shell('Disposition Report', 'Generate reports from inspections')
        ...page content...

The sidebar is a NiceGUI drawer, which renders outside the page's content slot,
so adopting the shell does not mean re indenting a page.

Navigation comes from features/registry.py, so a new tool appears in the sidebar
by being declared, exactly as it already appears on the overview.
"""

import html
from contextlib import contextmanager
from typing import Optional, Sequence

from nicegui import ui

from core import session
from ui import theme
from ui import tour as tour_ui

# features.registry is imported inside _nav() rather than here. The registry
# imports every page, and the pages import this module, so importing it at the
# top makes ui.layout unimportable except in the exact order main.py happens to
# use -- a cycle that stays hidden until something imports a page directly.


def app_shell(title: str = '', subtitle: str = '', current: Optional[str] = None,
              tour: Sequence[tour_ui.Step] = ()):
    """
    Draw the sidebar, and the page heading if one is given.

    `current` marks the active navigation entry, defaulting to the browser's
    path so a page rarely passes it. `tour` is the page's guided tour, from
    its own tour.py; see ui/tour.py.

    The heading is laid out in `.page-width`, the same block a page wraps its
    body in. It used to be laid out against the full content area while every
    page centred its body inside it, so on a wide screen the title floated
    left of the card it named -- 204px of it on disposition. Sharing the class
    rather than passing a number is what stops that happening again: there is
    no second place to write a width and get it wrong.
    """
    theme.apply()

    if current is None:
        try:
            current = ui.context.client.page.path
        except Exception:
            current = None

    # `value=False`, not the default `None`. Left as None, NiceGUI treats
    # the drawer's open state as unknown and asks the browser for it the
    # moment the websocket connects -- run_javascript, with a hardcoded
    # one second to answer. A reply that arrives late raises TimeoutError
    # inside a task nobody awaits, and NiceGUI prints the traceback:
    #
    #     TimeoutError: JavaScript did not respond within 1.0 s
    #       ... nicegui/elements/drawer.py, line 59, in _request_value
    #
    # Late is easy in production. The probe fires again on every
    # reconnect, and a reconnect is when the browser is busiest: restoring
    # a page, or sitting behind a long read of Merit's.
    #
    # Nothing here toggles the drawer, so its state is not worth a round
    # trip. `show-if-above` below is what decides whether it shows: open
    # above Quasar's 1024px breakpoint, closed under it. That is what the
    # browser would have answered anyway, so saying it here changes
    # nothing on screen and removes the question.
    with ui.left_drawer(value=False, fixed=True, bordered=False,
                        elevated=False) \
            .props('width=248 :mini=false persistent show-if-above') \
            .classes('app-sidebar').style('padding: 0;'):
        with ui.element('div').classes('app-brand'):
            with ui.row().classes('items-center gap-2 no-wrap'):
                theme.logo(22)
                ui.label('Merit +').classes('app-brand-name')
        _nav(current)
        _profile()

    if title:
        # An <h1>, not a styled div. This is the page's heading and until now
        # nothing said so: the only real one on the analytics page lived inside
        # a card, which is the wrong place for it and has since gone. A label
        # renders a div, so every page had a title that reads as a title and
        # announces as nothing.
        with ui.element('div').classes('page-head mb-6 w-full page-width'):
            with ui.column().classes('gap-0 page-head-words'):
                ui.html(f'<h1 class="page-title">{html.escape(title)}</h1>')
                if subtitle:
                    ui.label(subtitle).classes('page-subtitle')
            if tour:
                # The tour's button is by the title, in the same place on
                # every page, and the card takes the tool's own colour.
                tour_ui.offer(tour, current or '/', _colour_of(current))


def _colour_of(route: Optional[str]) -> str:
    """The tool's accent, as its sidebar entry and its card carry it."""
    from features import registry  # deferred; see the note at the imports
    for feature in registry.built():
        if feature.route == route:
            return feature.colour
    return ''


def _profile():
    """Signed in identity, at the foot of the sidebar."""
    auth = session.get_auth()
    email = auth.get_user_email() or ''

    with ui.element('div').classes('app-profile'):
        if not auth.is_authenticated():
            with ui.row().classes('items-center gap-2 w-full no-wrap'):
                ui.icon('person_outline').classes('text-lg') \
                    .style('color: var(--text-faint);')
                ui.label('Not signed in').classes('app-profile-meta')
            ui.button('Sign in', on_click=lambda: ui.navigate.to('/login')) \
                .props('flat dense no-caps size=sm').classes('mt-1') \
                .style('color: var(--accent); padding-left: 0;')
            return

        with ui.row().classes('items-center gap-3 w-full no-wrap'):
            with ui.element('div').classes('app-avatar'):
                ui.label(theme.initials(email))
            with ui.column().classes('gap-0 min-w-0'):
                ui.label(email.split('@')[0]).classes('app-profile-name')
                ui.label(email.split('@')[-1]).classes('app-profile-meta')

        ui.button('Sign out', icon='logout', on_click=_sign_out) \
            .props('flat dense no-caps size=sm').classes('mt-2') \
            .style('color: var(--text-muted); padding-left: 0;')


def _sign_out():
    session.end_current()
    ui.navigate.to('/login')


def _nav(current: Optional[str]):
    """
    Navigation, drawn from the feature registry.

    Only tools that can actually be opened. Listing the unbuilt ones here as
    well as on the overview made the two read as duplicates of each other, and
    a navigation entry that cannot be navigated to is not navigation.
    """
    from features import registry  # deferred; see the note at the imports

    with ui.element('div').classes('app-nav'):
        overview = ui.element('div').classes('app-nav-item')
        with overview:
            ui.icon('dashboard').classes('text-lg')
            ui.label('Overview')
        if current == '/':
            overview.classes(add='active')
        else:
            overview.on('click', lambda: ui.navigate.to('/'))

        ui.label('Tools').classes('app-nav-label')

        for feature in registry.built():
            active = feature.route == current
            entry = ui.element('div').classes('app-nav-item')
            with entry:
                # The tool's own colour, so the sidebar carries the same coding
                # as its card and its page.
                ui.icon(feature.icon).classes('text-lg')                     .style(f'color: {feature.colour};')
                ui.label(feature.title)
            if active:
                entry.classes(add='active').style(
                    f'background: {feature.colour}14; color: {feature.colour};')
            else:
                entry.on('click', lambda r=feature.route: ui.navigate.to(r))


def require_sign_in() -> bool:
    """
    Send a signed out visitor to the sign in screen.

    Nothing here works without Merit, so there is no useful half state to show.
    Call this *before* drawing anything, so a signed out visitor never sees a
    shell flash past on the way to the sign in screen.

    The redirect is queued on connect rather than issued inline: while a page is
    still being built there is no client to send the command to, so an inline
    ui.navigate.to() here does nothing at all.
    """
    if session.get_auth().is_authenticated():
        return True

    try:
        ui.context.client.on_connect(lambda: ui.navigate.to('/login'))
    except Exception:
        ui.navigate.to('/login')
    return False


@contextmanager
def panel(heading: str = ''):
    """A bordered section. Replaces the ad hoc cards pages were drawing."""
    with ui.element('div').classes('panel w-full'):
        if heading:
            ui.label(heading).classes('panel-header')
        with ui.element('div').classes('panel-body'):
            yield


def status(container, text: str, tone: str = 'neutral'):
    """
    Set a status line: an icon and a sentence, never a symbol in the string.

    tone is neutral, positive, caution or critical.
    """
    icons = {'neutral': '', 'positive': 'check_circle',
             'caution': 'error_outline', 'critical': 'cancel'}
    container.clear()
    container.classes(replace=f'status status-{tone}')
    with container:
        if icons.get(tone):
            ui.icon(icons[tone]).classes('text-base')
        ui.label(text)
