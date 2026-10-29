"""
What every part of the COS page shares: its names, and its footer's voice.

The page is drawn by several modules, one per panel, and each of them has to
be able to say something in the footer and to ask for a redraw once it has
changed what there is to draw. Those redraws are the page's own, so the page
hands them to the state when it composes itself (`_draw_actions`,
`_draw_mode`) and everything below it asks through the state rather than
importing the page that imports it.
"""

#: What this page's jobs are tagged with, so its list is its own work and
#: not everything this person has run elsewhere in the app.
KIND = 'cos'

#: This tool's accent. features/registry.py reads it from features.cos.page
#: for the tool's card and sidebar entry, so the page and its card cannot
#: disagree. The card's green, which is the one the home page and sidebar
#: always showed; this page had its own slightly different one (#3f7a5f).
ACCENT = '#2f7d5f'

FROM_SHEET = 'From a spreadsheet'
EXISTING = 'Existing certificates'


def _redraw_actions(state: dict, panels: dict):
    """The footer, drawn again by the page that owns it."""
    state['_draw_actions'](state, panels)


def _redraw_mode(state: dict, panels: dict):
    """Everything the mode in hand shows, drawn again by the page."""
    state['_draw_mode'](state, panels)


def _say(state: dict, message: str, tone: str = 'neutral'):
    """
    Say something in the footer.

    Held as state rather than written into an element, because the footer is
    rebuilt whenever what is running changes, and a reference to the element
    that was there before the rebuild writes into a div nobody can see.
    """
    state['message'] = message
    state['tone'] = tone
    panels = state.get('_panels')
    if panels:
        _redraw_actions(state, panels)


def _busy(state: dict, what: str):
    """Say what is running, in place of the buttons that started it."""
    state['busy'] = what
    state['message'] = what
    state['tone'] = 'neutral'
    panels = state.get('_panels')
    if panels:
        _redraw_actions(state, panels)


def _after_change(state: dict):
    """Redraw whatever the last action could have changed."""
    panels = state.get('_panels')
    if panels:
        _redraw_mode(state, panels)
