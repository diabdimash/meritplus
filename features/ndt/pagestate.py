"""
Where the NDT page keeps its work, and where it keeps itself.

Two halves, because they live for different lengths of time.

    Work   the campaign: filenames, rigs, corrections, what Merit said, how far
           a run has got. Held on the browser's session, so a reconnect -- a
           page NiceGUI rebuilds from scratch -- finds it again. Data only.
    Page   one page's view of that work: its elements, and everything worked
           out from the filenames on every draw. Made with the page, and gone
           with it.

They were one dict once, held on the session, and the page's elements went
into it with the work: the rail, the answer column, dialogs, every label a
redraw writes to. NiceGUI 2.22 does not clear a deleted element's children,
so each kept its whole subtree alive, and the session keeps notes for up to
twelve hours. Every reload left another page's worth of elements behind it.
So `Work` refuses an element outright, rather than relying on every caller
to remember which half a value belongs in.

Both are slotted dataclasses: a name misspelt, read or written, is an
AttributeError where the dict answered None and carried on.
"""

from dataclasses import dataclass, field, fields
from typing import Any, Dict, List, Optional, Set

from nicegui.element import Element

from features.ndt import edits as corrections
from features.ndt import filing, gather, layout


@dataclass(slots=True)
class Work:
    """The campaign as the session keeps it between pages."""

    # -- steps one and two: the rigs and the drop
    filenames: List[str] = field(default_factory=list)  # in the order dropped
    sizes: Dict[str, int] = field(default_factory=dict)  # beside the paths
    read_at: str = ''           # when the last new file arrived, HH:MM
    again: int = 0              # duplicates ignored on the last drop
    from_sheet: bool = False    # the names came from a workbook, not a drop
    sites: List[str] = field(default_factory=list)       # every rig chosen
    risers: List[dict] = field(default_factory=list)     # their joints
    rig_joints: Dict[str, int] = field(default_factory=dict)  # counts learned
    owner: str = ''             # the session this work belongs to

    # -- step three, and the corrections
    plan: layout.Plan = field(default_factory=layout.Plan)
    edits: corrections.Edits = field(default_factory=corrections.Edits)

    # -- how the answer is shown
    order: str = 'joint'        # which column the table is by
    down: bool = False          # and which way round
    look: str = ''              # what the search box holds
    hide_done: bool = False     # "only unfinished"
    open: Dict[str, bool] = field(default_factory=dict)  # sections unfolded
    opened: Set[str] = field(default_factory=set)        # joints expanded
    tab: Optional[str] = None   # which did-not-count list is showing

    # -- what a form is in the middle of
    picking: Dict[str, str] = field(default_factory=dict)  # chips lit, by field
    fixing: Optional[gather.Aside] = None   # the file being put right
    riser_for: str = ''         # the joint being placed on a riser
    where_for: str = ''         # the joint whose inspections are shown

    # -- step four: what Merit has, and what was asked of it
    window: str = ''            # 'latest' or 'range'; empty is 'latest'
    date_from: str = ''         # the range typed, as the date inputs send it
    date_to: str = ''
    asked_merit: bool = False   # the inspections were asked for
    inspections: List[dict] = field(default_factory=list)
    detail: Dict[str, dict] = field(default_factory=dict)  # bodies read
    pick: Dict[str, str] = field(default_factory=dict)     # joint: inspection
    ticked: Set[str] = field(default_factory=set)

    # -- step four: what this session wrote
    ready: Dict[str, filing.Ready] = field(default_factory=dict)
    filed: Dict[str, filing.Outcome] = field(default_factory=dict)
    removed: Dict[str, filing.Outcome] = field(default_factory=dict)
    removing: List[dict] = field(default_factory=list)  # a removal offered
    remove_wide: bool = False

    # -- step four: what is happening now
    busy: str = ''              # 'inspections', 'send', 'removing', 'confirm'
    reading: bool = False       # the background reader is running
    running: Optional[dict] = None  # the run line: {'at': %, 'said': words}
    stopping: bool = False
    bar_at: float = 0.0         # when the bar last moved, monotonic
    writing: Set[Any] = field(default_factory=set)  # record writes in flight
    file_note: str = ''         # the hint under the panel's heading
    result: str = ''            # what just happened, where it happened
    result_bad: bool = False

    def __setattr__(self, name, value):
        if isinstance(value, Element):
            raise TypeError(
                f'Work.{name}: an element belongs to the page that drew it, '
                'not to the work the session keeps')
        object.__setattr__(self, name, value)


@dataclass(slots=True)
class Page:
    """One page's elements, and what it works out from the work."""

    work: Work = field(default_factory=Work)

    # -- worked out from the filenames on every draw
    gathering: Optional[gather.Gathering] = None
    survey: Optional[layout.Survey] = None    # over what is kept
    shape: Optional[layout.Survey] = None     # over everything dropped
    tree: Optional[layout.Node] = None
    matches: List[Any] = field(default_factory=list)
    shown: List[Any] = field(default_factory=list)  # the joints as drawn
    asides: List[gather.Aside] = field(default_factory=list)  # fix buttons
    # tofile.suggest's answer, and what it was worked out from.
    suggestions: Optional[Dict[str, List[filing.Candidate]]] = None
    suggestions_at: Optional[tuple] = None

    # -- the elements a redraw writes into
    picker: Any = None                        # the rig picker
    step_marks: Dict[str, Element] = field(default_factory=dict)  # by step
    step_notes: Dict[str, Element] = field(default_factory=dict)
    site_note: Optional[Element] = None
    drop_zone: Optional[Element] = None
    file_done: Optional[Element] = None
    setup: Optional[Element] = None
    answer: Optional[Element] = None
    file_body: Optional[Element] = None

    # -- the dialogs, while open
    fix_dialog: Optional[Element] = None
    riser_dialog: Optional[Element] = None
    weld_dialog: Optional[Element] = None
    approve_dialog: Optional[Element] = None
    approve_told: Optional[Element] = None

    @classmethod
    def of(cls, **values) -> 'Page':
        """
        A page holding these values, each in whichever half has it.

        For building one by hand, as the tests do. A name neither half has
        is a TypeError, the same as a misspelt keyword anywhere else.
        """
        kept = {f.name for f in fields(Work)}
        here = {f.name for f in fields(cls)} - {'work'}
        work = values.pop('work', None)
        odd = set(values) - kept - here
        if odd:
            raise TypeError(f'Neither half of the page has {sorted(odd)}')
        if work is None:
            work = Work(**{k: v for k, v in values.items() if k in kept})
        elif set(values) & kept:
            raise TypeError('Give the work whole or by its fields, not both')
        return cls(work=work, **{k: v for k, v in values.items() if k in here})
