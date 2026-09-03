"""
Merit's own numbers, asked for rather than worked out.

The dashboard used to re-derive "assessment due" and "inspection due" from the
riser rows, and it never agreed with Merit. It could not: agreement would mean
reimplementing somebody else's rules exactly and keeping them exact through
every change they make. Two of the three faults found doing that were rules
subtly different from Merit's, and the third was two of my own numbers
disagreeing with each other.

Merit already computes all six figures behind six filtered searches. Each is
one request for every selected rig at once, so the whole set costs six requests
however many rigs are chosen. Asking is cheaper than deriving *and* it is
right by construction.

    New and draft assessments   searchAssessments   status 0, 1
    Pending assessments         searchAssessments   status 2
    Assessments due             searchRisers        assessmentDue
    Draft inspections           searchInspections   status 1
    Pending inspections         searchInspections   status 2
    Inspections due             searchRisers        overdue, inspectionBefore

`rules.py` still exists and still places each joint at a stage, because Merit
answers "how many" and not "which joint is at which point in its round". Where
the two disagree the number shown is Merit's, and the difference is worth
looking at rather than hiding.

Nothing here turns a failed request into a nought. A nought reads as good news,
and "no assessments are due" is the most expensive wrong answer this page can
give.
"""

from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Dict, List, Optional, Sequence, Tuple

from core.api_client import MeritAPIClient
from core.logger import logger

# -- Merit's codes ---------------------------------------------------------

#: Workflow status. 0 is NEW: it is in Merit's own dashboard filters and not in
#: its catalogue, which holds only 1..4. Merit asks for [0, 1] to count new and
#: draft together, so a record in it plainly exists.
NEW, DRAFT, PENDING, CONFIRMED, REJECTED = 0, 1, 2, 3, 4

STATUS_WORDS = {NEW: 'New', DRAFT: 'Draft', PENDING: 'Pending',
                CONFIRMED: 'Confirmed', REJECTED: 'Rejected'}

#: Riser lifecycle state.
STATE_WORDS = {0: 'Unknown', 1: 'Preserved', 2: 'In Repair', 3: 'Active',
               4: 'Scrapped', 5: 'Not in Program'}

#: The states Merit counts on its dashboard: everything bar Scrapped and Not in
#: Program. A joint can hold a valid certificate while preserved or in repair.
COUNTED_STATES = (3, 1, 2, 0)

#: Damage severity, which is a different scale from state.
CONDITION_WORDS = {
    0: '0 - Access not permitted',
    1: '1 - No damage',
    2: '2 - Slight',
    3: '3 - Moderate',
    4: '4 - Significant',
    5: '5 - Severe',
}


@dataclass(frozen=True)
class Filters:
    """
    What the person reading gets to change.

    The defaults are Merit's own, so untouched this page asks Merit exactly
    what Merit's dashboard asks itself. Every field is here because Merit's
    payloads carry it; nothing is invented, and nothing Merit sends is left
    out and quietly fixed at a default nobody can see.
    """
    #: Lifecycle states to count. Merit's dashboard uses COUNTED_STATES.
    states: Tuple[int, ...] = COUNTED_STATES
    #: Damage conditions, empty meaning every one.
    conditions: Tuple[int, ...] = ()
    #: Merit sends this false on all six. True narrows assessments to the one
    #: currently in force on each riser.
    current_assessments: bool = False
    #: Only records submitted after this moment.
    submitted_after: Optional[datetime] = None
    #: Inspection types to count, empty meaning every one.
    inspection_types: Tuple[int, ...] = ()
    #: Certificates expiring before this moment, for the certificate asks.
    cert_before: Optional[datetime] = None
    #: The moment "overdue" is measured against. None means when the page ran,
    #: which is what Merit does.
    now: Optional[datetime] = None
    #: Rows per page, not rows in total. Paging walks to Merit's own total,
    #: so every row behind a figure comes back however many pages that takes
    #: -- this only decides how big each page is. It used to be a hard cap,
    #: which is why a figure of 340 opened a list of 200.
    rows: int = 200


@dataclass
class Tally:
    """One of Merit's figures, and the rows behind it."""
    key: str
    words: str
    #: What Merit says. None means the request failed -- not nought, which
    #: would read as good news and is the one wrong answer that costs money.
    total: Optional[int]
    rows: List[Dict] = field(default_factory=list)
    #: Merit's total exceeded the rows asked for, so the list is a page of it.
    partial: bool = False
    #: The figure came from Merit's status dashboard, which sends counts and
    #: no rows. So an empty `rows` here means "not fetched yet", not "none" --
    #: a distinction anything offering to open the figure has to make, or a
    #: count of forty-two opens nothing and looks broken.
    counted_only: bool = False
    #: Why it failed, if it did.
    trouble: str = ''

    @property
    def known(self) -> bool:
        return self.total is not None

    @property
    def openable(self) -> bool:
        """Whether there is a list to be had behind this figure."""
        return bool(self.rows) or bool(self.counted_only and self.total)

    @property
    def says(self) -> str:
        return '-' if self.total is None else str(self.total)


@dataclass(frozen=True)
class Ask:
    """One filtered search, named the way Merit's dashboard names it."""
    key: str
    words: str
    #: 'assessments', 'inspections' or 'risers'.
    source: str
    #: Workflow statuses, for the two record sources.
    statuses: Tuple[int, ...] = ()
    #: Which riser filter this is, for the riser source.
    riser_filter: str = ''
    #: What the tile means, in one line, for whoever is reading.
    means: str = ''


ASKS: Tuple[Ask, ...] = (
    Ask('assessments_new_draft', 'New and draft assessments', 'assessments',
        statuses=(NEW, DRAFT),
        means='started, not yet submitted for approval'),
    Ask('assessments_pending', 'Pending assessments', 'assessments',
        statuses=(PENDING,),
        means='submitted, waiting on somebody to approve'),
    Ask('assessments_due', 'Assessments due', 'risers',
        riser_filter='assessmentDue',
        means='no assessment on file, or the last one is over a year old'),
    Ask('inspections_draft', 'Draft inspections', 'inspections',
        statuses=(DRAFT,),
        means='started, not yet submitted for approval'),
    Ask('inspections_pending', 'Pending inspections', 'inspections',
        statuses=(PENDING,),
        means='submitted, waiting on somebody to approve'),
    Ask('inspections_due', 'Inspections due', 'risers',
        riser_filter='overdue',
        means='past the date the assessment set for the next one'),
)

BY_KEY = {ask.key: ask for ask in ASKS}

#: The two halves, for drawing them apart.
ASSESSMENT_KEYS = ('assessments_new_draft', 'assessments_pending',
                   'assessments_due')
INSPECTION_KEYS = ('inspections_draft', 'inspections_pending',
                   'inspections_due')


def _record_filters(ask: Ask, filters: Filters) -> Dict:
    """The filter block Merit's assessment and inspection searches take."""
    block: Dict = {
        'status': list(ask.statuses),
        'submittedAfter': (None if filters.submitted_after is None
                           else int(filters.submitted_after.timestamp())),
        'siteids': [],                      # filled in by the caller
    }
    if ask.source == 'assessments':
        block['riserCondition'] = list(filters.conditions)
        block['riserState'] = list(filters.states)
        block['currentAssessments'] = bool(filters.current_assessments)
    else:
        block['type'] = list(filters.inspection_types)
    return block


#: Where each of the six figures lives in Merit's own status dashboard.
#:
#: One request answers all six. The six filtered searches are still here and
#: still right -- they are what fetches the rows behind a figure somebody
#: clicks -- but nothing has to make all six to put a number on the screen.
#:
#: Read off a captured answer rather than guessed: the fields are counted per
#: site, `duecount` and `overduecount` matched the 42 and 59 rows the searches
#: returned for the same fleet, and the four that read nought were four
#: searches that came back empty.
DASHBOARD = {
    'assessments_new_draft': ('assessments', 'draftcount'),
    'assessments_pending': ('assessments', 'pendingcount'),
    'assessments_due': ('assessments', 'duecount'),
    'inspections_draft': ('inspections', 'draftcount'),
    'inspections_pending': ('inspections', 'pendingcount'),
    'inspections_due': ('inspections', 'overduecount'),
}


def from_dashboard(answer: Dict) -> Dict[str, Tally]:
    """
    Merit's six figures, read off its own dashboard.

    Summed across whatever `sitesWithStatusInfo` holds. Merit answered three
    site ids with one entry, so it may already be aggregating; summing is
    right either way and is the only reading that stays right if it starts
    sending one entry per site.

    A figure Merit did not send is left unknown rather than nought. Nought
    reads as good news -- "no assessments are due" -- and is the most
    expensive wrong answer this page can give.
    """
    sites = (answer or {}).get('sites') or []
    if not sites:
        return {}

    found: Dict[str, Tally] = {}
    for key, (group, field) in DASHBOARD.items():
        ask = BY_KEY[key]
        total = None
        for site in sites:
            said = (site.get(group) or {}).get(field)
            if isinstance(said, int):
                total = said if total is None else total + said
        found[key] = Tally(key, ask.words, total, [], counted_only=True)
    return found


def _endpoint(ask: Ask) -> str:
    """Which of Merit's searches one ask goes to."""
    return {'risers': 'searchRisers', 'assessments': 'searchAssessments',
            'inspections': 'searchInspections'}.get(ask.source, ask.source)


def ask_merit(api: MeritAPIClient, ask: Ask, site_ids: Sequence[str],
              filters: Optional[Filters] = None) -> Tally:
    """
    One figure, from Merit.

    Every rig at once: Merit's searches take a list of site ids, so six asks
    cover the whole selection rather than six per rig.
    """
    filters = filters or Filters()
    sites = [str(one) for one in site_ids if one]
    if not sites:
        return Tally(ask.key, ask.words, 0)

    now = filters.now or datetime.now()

    try:
        if ask.source == 'risers':
            rows = api.search_risers(
                sites, count=filters.rows,
                state=[str(one) for one in filters.states],
                assessment_due=ask.riser_filter == 'assessmentDue',
                overdue=ask.riser_filter == 'overdue',
                cert_before=filters.cert_before,
                # Merit sets this to the same moment as `now` when it asks for
                # overdue, and leaves it null otherwise. Left null it came back
                # unfiltered, which is why this filter looked like one Merit
                # ignores -- it was being asked wrongly, not ignored.
                inspection_before=(now if ask.riser_filter == 'overdue'
                                   else filters.cert_before),
                now=now)
        else:
            block = _record_filters(ask, filters)
            block['siteids'] = sites
            if ask.source == 'assessments':
                rows = api.search_assessments(sites, count=filters.rows,
                                              **_without_sites(block))
            else:
                rows = api.inspection_rows(sites, count=filters.rows,
                                           **_without_sites(block))
    except Exception as exc:
        logger.error(f"Could not ask Merit for {ask.words}: {exc}")
        return Tally(ask.key, ask.words, None, trouble=str(exc))

    total = api.last_total
    if total is None:
        total = len(rows)
    return Tally(ask.key, ask.words, total, list(rows),
                 partial=total > len(rows))


def _without_sites(block: Dict) -> Dict:
    """
    The filter block minus siteids, which the client puts in itself.

    Kept explicit rather than never adding it: the block is built to match
    Merit's payload exactly, so it can be compared against a captured one.
    """
    return {key: value for key, value in block.items() if key != 'siteids'}


def read(auth, site_ids: Sequence[str], filters: Optional[Filters] = None,
         progress=None, wanted: Optional[Sequence[str]] = None, api=None
         ) -> Dict[str, Tally]:
    """
    All six of Merit's figures, in one request where Merit will give them.

    `searchStatusDashboard` is where Merit's own screens get these numbers
    and it answers for every chosen site at once. Six filtered searches were
    being made to arrive at the same six figures, and measured on a real
    fleet they were 4.8 seconds of a 5.7 second read -- one of them 3.98
    seconds by itself, to count fifty-nine joints.

    The searches are kept and still used two ways: to fetch the rows behind
    a figure somebody opens, and as the answer when the dashboard cannot be
    had. Falling back rather than failing, because six slow right answers
    beat one fast absent one.

    Narrowed filters force the fallback. The dashboard takes site ids and
    nothing else, so it cannot answer "assessments due on condition 5" -- and
    quietly returning the unnarrowed number for a question somebody narrowed
    is worse than taking longer over it.
    """
    api = api or MeritAPIClient(auth)
    filters = filters or Filters()
    sites = [str(one) for one in site_ids if one]
    if not sites:
        return {}

    if wanted is None and not narrowed(filters):
        if progress:
            progress(1, 1, 'the status dashboard')
        try:
            found = from_dashboard(api.status_dashboard(sites))
        except Exception as exc:
            logger.error(f"Could not read Merit's status dashboard: {exc}")
            found = {}
        # Every figure, and every one of them a number. A dashboard that
        # answered for four of six is not one this can build a page on, so
        # the searches are made instead of guessing at the other two.
        if len(found) == len(ASKS) and all(one.known for one in found.values()):
            return found
        logger.warning("Merit's status dashboard did not answer for all six "
                       "figures; asking for each of them instead.")

    return read_by_searching(api, sites, filters, progress, wanted)


def read_by_searching(api: MeritAPIClient, sites: Sequence[str],
                      filters: Optional[Filters] = None, progress=None,
                      wanted: Optional[Sequence[str]] = None
                      ) -> Dict[str, Tally]:
    """
    The six figures, one filtered search each, with the rows behind them.

    Slower than the dashboard and able to answer things the dashboard cannot:
    narrowed filters, and which joints are actually behind a number.
    """
    asks = [ask for ask in ASKS if wanted is None or ask.key in wanted]
    found: Dict[str, Tally] = {}

    for index, ask in enumerate(asks, start=1):
        if progress:
            progress(index, len(asks), ask.words)
        # Named so the timings can tell the six apart. Two of them are the
        # same endpoint with different filters, and on a real fleet one cost
        # 3.98s while the other cost 431ms -- indistinguishable in a report
        # that only knew they were both searchRisers.
        with api.asking(f'{_endpoint(ask)} ({ask.key})'):
            found[ask.key] = ask_merit(api, ask, sites, filters)

    return found


def rows_behind(auth, key: str, site_ids: Sequence[str],
                filters: Optional[Filters] = None, api=None) -> Tally:
    """
    The joints behind one figure, fetched when somebody opens it.

    The dashboard gives counts and no rows, so this is the one search that
    still has to be made -- once, for the figure that was clicked, instead of
    six every read for figures nobody looked at.
    """
    ask = BY_KEY.get(key)
    if ask is None:
        return Tally(key, key, None)
    api = api or MeritAPIClient(auth)
    with api.asking(f'{_endpoint(ask)} ({ask.key})'):
        return ask_merit(api, ask, site_ids, filters)


def requests_for(wanted: Optional[Sequence[str]] = None) -> int:
    """One per ask, whatever the number of rigs."""
    return len(ASKS if wanted is None else list(wanted))


def unfinished(tallies: Dict[str, Tally]) -> Optional[int]:
    """
    Everything somebody has started and not confirmed.

    None if any part of it is unknown, because a sum missing one of its terms
    is not a smaller number, it is a wrong one.
    """
    parts = [tallies.get(key) for key in
             ('assessments_new_draft', 'assessments_pending',
              'inspections_draft', 'inspections_pending')]
    if any(part is None or not part.known for part in parts):
        return None
    return sum(part.total for part in parts)


def due(tallies: Dict[str, Tally]) -> Optional[int]:
    """Everything Merit says is owed. None if either half is unknown."""
    parts = [tallies.get('assessments_due'), tallies.get('inspections_due')]
    if any(part is None or not part.known for part in parts):
        return None
    return sum(part.total for part in parts)


def narrowed(filters: Filters) -> List[str]:
    """
    Which controls have been moved off Merit's own defaults, in words.

    Shown beside the figures: a number that does not match Merit because
    somebody set a filter is fine, and a number that does not match for no
    visible reason is the thing that started all this.
    """
    said: List[str] = []
    if tuple(filters.states) != COUNTED_STATES:
        said.append('states: ' + (', '.join(
            STATE_WORDS.get(one, str(one)) for one in filters.states)
            or 'none'))
    if filters.conditions:
        said.append('conditions: ' + ', '.join(
            CONDITION_WORDS.get(one, str(one)).split(' - ')[0]
            for one in filters.conditions))
    if filters.inspection_types:
        said.append(f'{len(filters.inspection_types)} inspection type(s)')
    if filters.current_assessments:
        said.append('current assessments only')
    if filters.submitted_after:
        said.append(f"submitted after {filters.submitted_after:%d %b %Y}")
    if filters.cert_before:
        said.append(f"certificates before {filters.cert_before:%d %b %Y}")
    if filters.now:
        said.append(f"as at {filters.now:%d %b %Y}")
    return said


def default_filters() -> Filters:
    """Merit's own, so untouched the page asks what Merit's dashboard asks."""
    return Filters()


def with_states(filters: Filters, states: Sequence[int]) -> Filters:
    return replace(filters, states=tuple(states))
