"""
Where work is stuck, rather than where it is due.

Inspections and assessments share a state machine -- DRAFT, PENDING, CONFIRMED,
with REJECTED looping back -- and two people: one submits, one confirms. So one
model serves both, and the interesting question is not how many are in each
state but how long the ones that are not finished have been sitting there.

Merit answers that with "colour red if any riser in this state more than 14
days". A red tile tells you something is wrong and nothing else. What is here
instead is the age of every unfinished record, oldest named, so the answer is
"this one, started forty days ago, by this person".

One honest limit, and it decides the wording. Neither row carries when a record
entered its current state; an inspection row carries only `dateCreated` and an
assessment only `assessedDate`. So age is measured from when the record was
made, and the page says "started N days ago and not confirmed" rather than "N
days in this state", which is a thing this cannot know.
"""

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable, Dict, List, Optional, Sequence

from core.api_client import MeritAPIClient
from core.logger import logger
from features.analytics import palette

#: The states a record moves through, in the order the diagrams draw them.
#: NEW is in the workflow diagrams but not in Merit's catalogue, which holds
#: only 1..4 -- it is the state before a first save, so nothing persisted ever
#: carries it. It is listed anyway because a record in it is not finished.
FLOW = ('NEW', 'DRAFT', 'PENDING', 'CONFIRMED', 'REJECTED')

#: The one state that means somebody is done with it.
FINISHED = 'CONFIRMED'


def unfinished(state: str) -> bool:
    """
    Whether a record still owes somebody something.

    Anything that is not confirmed, rather than a list of the states that are
    not. Listed, a state Merit adds -- or NEW, which the diagrams have and the
    catalogue does not -- would fall through and be counted as neither done nor
    outstanding, which is the one answer that is certainly wrong.
    """
    return str(state or '').strip().upper() != FINISHED


#: Kept for the places that read it as a set. Derived, so it cannot drift.
UNFINISHED = tuple(state for state in FLOW if state != FINISHED)

#: How long a record can sit unfinished before it is worth naming. Merit's own
#: threshold, kept so the two agree about what "too long" means.
STALE_DAYS = 14

#: From palette.py, where the same five states are already named.
FLOW_COLOURS = dict(palette.WORKFLOW)

INSPECTIONS, ASSESSMENTS = 'inspections', 'assessments'


def _moment(value) -> Optional[datetime]:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return None
    if value <= 0:
        return None
    try:
        return datetime.fromtimestamp(value / 1000 if value > 1e10 else value)
    except (ValueError, OSError, OverflowError):
        return None


@dataclass(frozen=True)
class Record:
    """One inspection or assessment, and where it has got to."""
    kind: str
    record_id: str
    state: str
    started: Optional[datetime]
    #: The riser this is about. Needed to answer whether a joint that looks
    #: overdue has in fact just been inspected.
    riser_id: str = ''
    joint: str = ''
    serial: str = ''
    rig: str = ''
    account: str = ''
    type_name: str = ''
    raised_by: str = ''
    finished_by: str = ''

    def age(self, now: datetime) -> Optional[int]:
        return None if self.started is None else (now - self.started).days

    def stale(self, now: datetime, days: int = STALE_DAYS) -> bool:
        """Unfinished and old enough to be worth naming."""
        age = self.age(now)
        return unfinished(self.state) and age is not None and age >= days

    @property
    def is_open(self) -> bool:
        """Somebody is part way through this, however long ago they started."""
        return unfinished(self.state)

    @property
    def label(self) -> str:
        return self.joint or self.serial or self.record_id


def _state_of(row: Dict) -> str:
    status = row.get('status') or {}
    return str(status.get('name') or '').strip().upper() or 'UNKNOWN'


def inspection_record(row: Dict) -> Optional[Record]:
    riser = row.get('riser') or {}
    if not row.get('id'):
        return None
    return Record(
        kind=INSPECTIONS,
        record_id=str(row['id']),
        state=_state_of(row),
        # Only dateCreated is on the row; there is no inspection date here.
        started=_moment(row.get('dateCreated')),
        riser_id=str(riser.get('id') or '').strip(),
        joint=str(riser.get('jointNumber') or '').strip(),
        serial=str(riser.get('serialNumber') or '').strip(),
        rig=str((riser.get('site') or {}).get('name') or '').strip(),
        account=str((riser.get('account') or {}).get('name') or '').strip(),
        type_name=str((row.get('type') or {}).get('name') or '').strip(),
        raised_by=str(row.get('createdBy') or '').strip(),
        finished_by=str(row.get('confirmedBy') or '').strip(),
    )


def assessment_record(row: Dict) -> Optional[Record]:
    riser = row.get('riser') or {}
    if not row.get('id'):
        return None
    return Record(
        kind=ASSESSMENTS,
        record_id=str(row['id']),
        state=_state_of(row),
        started=_moment(row.get('assessedDate')),
        riser_id=str(riser.get('id') or '').strip(),
        joint=str(riser.get('jointNumber') or '').strip(),
        serial=str(riser.get('serialNumber') or '').strip(),
        rig=str((riser.get('site') or {}).get('name') or '').strip(),
        account=str((riser.get('account') or {}).get('name') or '').strip(),
        type_name=str(((riser.get('inspection') or {}).get('type') or {})
                      .get('name') or '').strip(),
        raised_by=str(row.get('assessor') or '').strip(),
        finished_by=str(row.get('approver') or '').strip(),
    )


def read(auth, sites: Sequence[Dict],
         progress: Optional[Callable[[int, int, str], None]] = None,
         api=None) -> List[Record]:
    """
    Every inspection and assessment on the given rigs.

    Two requests for the whole selection rather than two per rig. Both
    endpoints take a list of site ids -- Merit's own dashboard sends one --
    and, unlike the library, both rows say which rig they are on: the record
    readers above take it from `riser.site` and have never used the site id
    the request was made with. So asking for ten rigs at once changes nothing
    about where a record lands, only how many round trips it took to get it.

    Paged underneath, so this is every record and not the first page of them.
    """
    api = api or MeritAPIClient(auth)
    wanted = [str(site.get('id') or '') for site in sites
              if str(site.get('id') or '')]
    if not wanted:
        return []

    found: List[Record] = []
    for step, (words, fetch, build) in enumerate((
            ('inspections', api.inspection_rows, inspection_record),
            ('assessments', api.search_assessments, assessment_record)),
            start=1):
        if progress:
            progress(step, 2, f'{words} on {len(wanted)} rig'
                              f'{"" if len(wanted) == 1 else "s"}')
        try:
            found.extend(record for record in
                         (build(row) for row in fetch(wanted)) if record)
        except Exception as exc:
            # One endpoint failing leaves the other's records usable. What is
            # not acceptable is carrying on as though the missing half were
            # empty, so it is raised where the reader can see it.
            logger.error(f"Could not read {words} for "
                         f"{len(wanted)} rig(s): {exc}")

    return found


def requests_for(sites: Sequence[Dict]) -> int:
    """
    Two for the lot: one for inspections, one for assessments.

    Not two each any more. Both searches take every site id at once, so the
    cost stopped scaling with how many rigs were picked -- it scales with how
    many records there are, through paging, which is the honest thing for it
    to scale with.
    """
    return 2 if sites else 0


# -- what it adds up to ----------------------------------------------------

def by_state(records: Sequence[Record], kind: Optional[str] = None
             ) -> Dict[str, int]:
    """How many sit at each step of the flow."""
    counts = {state: 0 for state in FLOW}
    for record in records:
        if kind and record.kind != kind:
            continue
        counts[record.state] = counts.get(record.state, 0) + 1
    return counts


def ages(records: Sequence[Record], now: datetime,
         kind: Optional[str] = None) -> Dict[str, List[int]]:
    """
    How long each unfinished record has been going, per state.

    The distribution rather than a threshold: a state holding one thing from
    last week and one from last March is not the same as one holding two from
    Tuesday, and a red light says the same thing about both.
    """
    found: Dict[str, List[int]] = {state: [] for state in UNFINISHED}
    for record in records:
        if kind and record.kind != kind:
            continue
        if not unfinished(record.state):
            continue
        found.setdefault(record.state, [])
        age = record.age(now)
        if age is not None:
            found[record.state].append(age)
    return {state: sorted(days) for state, days in found.items()}


def stuck(records: Sequence[Record], now: datetime,
          days: int = STALE_DAYS, kind: Optional[str] = None) -> List[Record]:
    """Unfinished and old, oldest first. The list under the chart."""
    found = [record for record in records
             if record.stale(now, days) and (not kind or record.kind == kind)]
    return sorted(found, key=lambda record: record.started or datetime.max)


def waiting_on(records: Sequence[Record], now: datetime,
               days: int = STALE_DAYS) -> Dict[str, int]:
    """
    Whose unfinished work it is, most first.

    Both rows name two people -- one who raised it, one who confirms it -- and
    an unfinished record is waiting on whoever raised it. Merit charts nobody.
    """
    counts: Counter = Counter()
    for record in stuck(records, now, days):
        counts[record.raised_by or 'Unattributed'] += 1
    return dict(counts.most_common())


def throughput(records: Sequence[Record], now: datetime,
               months: int = 6) -> Dict[str, List[int]]:
    """
    Confirmed work per month, by kind. What actually got finished.

    Counts by when the record was started, which is the only date either row
    carries; for work that is confirmed quickly the two are near enough.
    """
    labels, starts = [], []
    year, month = now.year, now.month
    for _ in range(months):
        month -= 1
        if month < 1:
            month, year = 12, year - 1
        starts.append(datetime(year, month, 1))
    starts.reverse()
    labels = [start.strftime('%b %y') for start in starts]

    rows = {INSPECTIONS: [0] * months, ASSESSMENTS: [0] * months}
    for record in records:
        if record.state != 'CONFIRMED' or record.started is None:
            continue
        for index, start in enumerate(starts):
            end = (starts[index + 1] if index + 1 < months
                   else datetime(now.year, now.month, 1))
            if start <= record.started < end or (
                    index == months - 1 and record.started >= start):
                rows[record.kind][index] += 1
                break
    return {'months': labels, **rows}
