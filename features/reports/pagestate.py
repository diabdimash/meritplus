"""
What one open Report Builder page holds, and the questions every part of
it asks of that: whether the report in hand is a template, and whether the
last run's answer is this report's.

The page's state is one PageState, made by create_reports_page and handed
to every part. It was a dict, where a key misspelt -- `made_fro` for
`made_for` -- read as nothing and wrote a key nobody read, and the page
went on quietly wrong. A field misspelt is an AttributeError, read or
written.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from nicegui import ui

from domain.reporting import Report
from features.reports import saved
from ui import sitepicker

KIND = 'report'


@dataclass(slots=True, eq=False)
class PageState:
    """One open Report Builder page."""

    # -- what it shows
    reports: List[Report] = field(default_factory=list)  # as saved.mine()
    chosen: Optional[Report] = None     # the report in hand, None for new
    view: str = 'edit'                  # 'edit', or 'start' for a new one
    find: str = ''                      # what the library is searched for
    sites: List[str] = field(default_factory=list)   # the rigs to run on
    owner: str = ''                     # whose runs these are: the session
    editing: bool = False               # the builder open after a run
    renaming: bool = False              # the name a box
    tab: str = ''                       # the sheet shown after a run
    note: Tuple[str, str] = ('saved', 'Saved')   # beside the name

    # -- the run in hand, and what the last one left
    job: Optional[str] = None           # the job id while one runs
    seen: Optional[tuple] = None        # the job as the last tick saw it
    made: Optional[Dict] = None         # the last run's, for made_for
    made_for: str = ''                  # which report: saved.identity
    made_as: str = ''                   # what it asked then: definition
    failed: str = ''                    # why it did not finish
    cancelled: bool = False
    stale: bool = False                 # finished, but the report changed

    # -- where each part is drawn, None until the page is laid out
    library: Optional[ui.element] = None
    shelves: Optional[ui.element] = None
    head: Optional[ui.element] = None
    title: Optional[ui.input] = None    # the name, while it is renamed
    start: Optional[ui.element] = None
    builder: Optional[ui.element] = None
    status: Optional[ui.element] = None
    sheet: Optional[ui.element] = None
    sheets_line: Optional[ui.html] = None
    runbar: Optional[ui.element] = None
    picker: Optional[sitepicker.Picker] = None
    run: Optional[ui.element] = None
    blockers: Optional[ui.element] = None
    dialogs: Optional[ui.element] = None


def report_of(state: PageState, payload: Dict) -> Optional[Report]:
    """
    The report a run was of, by which report it is rather than its name:
    renamed while it ran, it is still that report's run. A run from before
    reports had ids is found by its name.
    """
    wanted = payload.get('id', '')
    found = next((r for r in state.reports
                  if wanted and saved.identity(r) == wanted), None)
    if found is None and not wanted:
        found = next((r for r in state.reports
                      if r.name == payload.get('report', '')), None)
    return found


def is_locked(state: PageState) -> bool:
    report = state.chosen
    return report is not None and saved.is_built_in(report.name)


def is_mine(state: PageState) -> bool:
    """Whether what the last run left -- rows, a failure -- is this report's."""
    report = state.chosen
    return report is not None and state.made_for == saved.identity(report)


def current_result(state: PageState) -> Optional[Dict]:
    """
    The last run's rows, if they answer the report as it stands: of this
    report, and of this definition of it -- an edit since means they are
    the answer to something else.
    """
    if not is_mine(state) or state.made is None \
            or state.made_as != saved.definition(state.chosen):
        return None
    return state.made
