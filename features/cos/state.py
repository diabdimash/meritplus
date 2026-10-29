"""
What every part of the COS page shares: its names, its state, and its
footer's voice.

The page is drawn by several modules, one per panel, and each of them has to
be able to say something in the footer and to ask for a redraw once it has
changed what there is to draw. Those redraws are the page's own, so the page
hands them to the state when it composes itself (`draw_actions`,
`draw_mode`) and everything below it asks through the state rather than
importing the page that imports it.

The state was a dictionary of some forty keys, written by whichever panel
drew the control and read by whichever needed it. A key spelt wrongly on
either side was a KeyError at best and, behind `.get`, a quiet None. It is a
dataclass with slots now, so a name that is not one of its fields fails
where it is written as well as where it is read.
"""

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Set

from nicegui import ui

from features.cos.reader import Certificate
from features.cos.sheet import Sheet
from ui.controls import ChoiceCards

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


@dataclass(slots=True)
class TablePanel:
    """The joints panel's parts that are written to after it is drawn."""
    heading: ui.label
    counts: ui.label
    body: ui.column


@dataclass(slots=True)
class ResultsPanel:
    """The output panel's body, which is cleared and redrawn."""
    body: ui.column


#: The page's two redraws, as it hands them to the state.
Redraw = Callable[['CosState', Dict[str, Any]], None]


@dataclass(slots=True)
class CosState:
    """
    One browser's COS page: what it holds, and the controls it reads.

    The controls are None until the panel that draws them has been drawn,
    which is what the checks for one being there ask.
    """

    # -- what the page holds -------------------------------------------------
    mode: str = FROM_SHEET
    sheet: Optional[Sheet] = None
    #: The working copy, which the table edits.
    rows: List[Dict[str, Any]] = field(default_factory=list)
    #: Row index -> what could not be filled.
    problems: Dict[int, List[str]] = field(default_factory=dict)
    #: Upload mode: read certificates.
    files: List[Certificate] = field(default_factory=list)
    #: Which of them this run will file, by index. Filing was all or nothing
    #: here while the generated run had been tickable for months, so a drop
    #: of forty with one that should not go could not be filed at all
    #: without taking that one out of the folder.
    files_picked: Set[int] = field(default_factory=set)
    #: Row indices the actions apply to.
    selected: Set[int] = field(default_factory=set)
    #: What is running, or None.
    busy: Optional[str] = None
    #: The session whose jobs this page lists.
    owner: str = ''
    #: What the footer says, and in which tone.
    message: str = ''
    tone: str = 'neutral'
    #: A fill is not a job, so the timer is told it is running here.
    fill_running: bool = False
    #: What the timer last drew, so it redraws only when that has moved.
    seen: Optional[tuple] = None

    # -- the page's own parts --------------------------------------------------
    #: Set once the page is drawn, so an upload handler, which has no
    #: reference to them, can ask for a redraw.
    panels: Optional[Dict[str, Any]] = None
    #: Each band's step number, by band.
    steps: Dict[str, Any] = field(default_factory=dict)
    draw_actions: Optional[Redraw] = None
    draw_mode: Optional[Redraw] = None
    footer: Optional[ui.element] = None
    actions: Optional[ui.row] = None
    table: Optional[TablePanel] = None
    results: Optional[ResultsPanel] = None
    #: Held so saving a code can ask for the number preview again.
    describe_number: Optional[Callable[[], None]] = None
    templates_dialog: Optional[ui.dialog] = None
    filing_dialog: Optional[ui.dialog] = None
    codes_dialog: Optional[ui.dialog] = None

    # -- the controls ----------------------------------------------------------
    mode_cards: Optional[ChoiceCards] = None
    # Common to every certificate
    customer: Optional[ui.select] = None
    customer_note: Optional[ui.label] = None
    rig: Optional[ui.select] = None
    rig_note: Optional[ui.label] = None
    riser_type: Optional[ui.input] = None
    project: Optional[ui.input] = None
    # The document
    template: Optional[ui.select] = None
    year: Optional[ui.number] = None
    revision: Optional[ui.number] = None
    number_note: Optional[ui.element] = None
    pdf: Optional[ui.checkbox] = None
    word: Optional[ui.checkbox] = None
    sheet_note: Optional[ui.label] = None
    # Existing certificates
    site: Optional[ui.select] = None
    files_note: Optional[ui.label] = None
    files_list: Optional[ui.column] = None


def _redraw_actions(state: CosState, panels: dict):
    """The footer, drawn again by the page that owns it."""
    state.draw_actions(state, panels)


def _redraw_mode(state: CosState, panels: dict):
    """Everything the mode in hand shows, drawn again by the page."""
    state.draw_mode(state, panels)


def _say(state: CosState, message: str, tone: str = 'neutral'):
    """
    Say something in the footer.

    Held as state rather than written into an element, because the footer is
    rebuilt whenever what is running changes, and a reference to the element
    that was there before the rebuild writes into a div nobody can see.
    """
    state.message = message
    state.tone = tone
    panels = state.panels
    if panels:
        _redraw_actions(state, panels)


def _busy(state: CosState, what: str):
    """Say what is running, in place of the buttons that started it."""
    state.busy = what
    state.message = what
    state.tone = 'neutral'
    panels = state.panels
    if panels:
        _redraw_actions(state, panels)


def _after_change(state: CosState):
    """Redraw whatever the last action could have changed."""
    panels = state.panels
    if panels:
        _redraw_mode(state, panels)
