"""
The questions the dashboard asks, and who answers them.

Merit already knows which joints are expired, overdue or due assessment, and it
is the authority on all three -- those are the words the customer sees in
Merit's own screens. So the operations view asks Merit with Merit's filters and
counts what comes back, one request per question. Working the same answers out
here would mean fetching every riser on every rig, and would produce a second
opinion that could quietly disagree with the first.

The fleet view is different. Condition is not a filter Merit offers; it lives
inside inspection records, so those are read and counted here. That counting
already exists for one rig in features/disposition/statistics.py and is reused
rather than written twice.

Nothing in this module draws anything. It answers questions, and the page
decides what a bar chart makes of them.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Callable, Dict, List, Optional, Sequence

from core.api_client import MeritAPIClient
from core.logger import logger

#: How far ahead the expiry wall looks. A year is the life of a certificate, so
#: twelve months is exactly one full turn of the fleet.
MONTHS_AHEAD = 12

#: What counts as "soon" for a certificate that has not expired yet. Long
#: enough to plan an inspection around, short enough to still be a warning.
EXPIRING_SOON = timedelta(days=60)


@dataclass
class RigStanding:
    """Where one rig stands, in Merit's own words."""
    site_id: str
    name: str
    account: str = ''
    joints: int = 0
    expired: int = 0
    expiring_soon: int = 0
    overdue: int = 0
    assessment_due: int = 0
    #: Set when Merit could not be reached for this rig, so the page can say
    #: "not known" rather than draw a zero that looks like good news.
    error: str = ''

    @property
    def needs_attention(self) -> int:
        return self.expired + self.overdue + self.assessment_due

    @property
    def certified(self) -> int:
        """Joints with nothing wrong that this can see."""
        return max(0, self.joints - self.expired)


@dataclass
class ExpiryWall:
    """How many certificates fall due, per rig per month."""
    months: List[str] = field(default_factory=list)
    #: rig name -> a count for each month, in the same order as `months`
    rows: Dict[str, List[int]] = field(default_factory=dict)
    #: rig name -> how many are already expired, which no future month holds
    already: Dict[str, int] = field(default_factory=dict)

    @property
    def busiest_month(self) -> Optional[str]:
        if not self.months:
            return None
        totals = [sum(row[index] for row in self.rows.values())
                  for index in range(len(self.months))]
        return self.months[totals.index(max(totals))] if any(totals) else None

    def total_in(self, month: str) -> int:
        if month not in self.months:
            return 0
        index = self.months.index(month)
        return sum(row[index] for row in self.rows.values())


def _month_ends(from_when: datetime, count: int) -> List[datetime]:
    """The last moment of each of the next `count` months."""
    ends = []
    year, month = from_when.year, from_when.month
    for _ in range(count):
        month += 1
        if month > 12:
            month, year = 1, year + 1
        ends.append(datetime(year, month, 1))
    return ends


def _label(moment: datetime) -> str:
    return moment.strftime('%b %y')


def standing(auth, sites: Sequence[Dict], now: Optional[datetime] = None,
             progress: Optional[Callable[[int, int, str], None]] = None
             ) -> List[RigStanding]:
    """
    Where every rig stands: how many joints, and how many need something.

    Four questions per rig, each one request, each answered by Merit. A rig
    that cannot be reached is returned carrying the reason rather than left out,
    because a rig missing from a dashboard reads as a rig with nothing wrong.
    """
    now = now or datetime.now()
    api = MeritAPIClient(auth)
    found = []

    for index, site in enumerate(sites, start=1):
        site_id = str(site.get('id') or '')
        name = str(site.get('name') or site_id)
        if progress:
            progress(index, len(sites), name)
        if not site_id:
            continue

        rig = RigStanding(site_id=site_id, name=name,
                          account=str(site.get('account') or ''))
        try:
            rig.joints = api.count_risers([site_id])
            rig.expired = api.count_risers([site_id], expired=True)
            rig.overdue = api.count_risers([site_id], overdue=True)
            rig.assessment_due = api.count_risers([site_id], assessment_due=True)
            # Everything expiring inside the window, less what has already gone,
            # which Merit counts under certBefore as well.
            soon = api.count_risers([site_id], cert_before=now + EXPIRING_SOON)
            rig.expiring_soon = max(0, soon - rig.expired)
        except Exception as exc:
            logger.error(f"Could not read standing for {name}: {exc}")
            rig.error = str(exc)
        found.append(rig)

    return found


def expiry_wall(auth, sites: Sequence[Dict], months: int = MONTHS_AHEAD,
                now: Optional[datetime] = None,
                progress: Optional[Callable[[int, int, str], None]] = None
                ) -> ExpiryWall:
    """
    How many certificates fall due each month, per rig.

    Merit answers "how many expire before this date", so each month is that
    count at the month's end less the count at the month before it. The already
    expired are asked for once and taken out of every month, so a rig with
    thirty lapsed certificates does not put thirty into January as well.
    """
    now = now or datetime.now()
    api = MeritAPIClient(auth)
    ends = _month_ends(now, months)
    wall = ExpiryWall(months=[_label(end) for end in ends])

    for index, site in enumerate(sites, start=1):
        site_id = str(site.get('id') or '')
        name = str(site.get('name') or site_id)
        if progress:
            progress(index, len(sites), name)
        if not site_id:
            continue

        try:
            already = api.count_risers([site_id], expired=True)
            running = already
            row = []
            for end in ends:
                through = api.count_risers([site_id], cert_before=end)
                row.append(max(0, through - running))
                running = max(running, through)
            wall.rows[name] = row
            wall.already[name] = already
        except Exception as exc:
            logger.error(f"Could not read the expiry wall for {name}: {exc}")

    return wall


def requests_for(sites: Sequence[Dict], months: int = MONTHS_AHEAD,
                 wall: bool = True, merit_reports_totals: bool = True) -> int:
    """
    How many requests reading this costs, stated rather than discovered.

    Filling a COS sheet once read two hundred joints one at a time to answer a
    question Merit could have answered in one, and the way that was found was
    somebody waiting. So the cost is counted here, shown before a run, and the
    page asks about the rigs somebody picked rather than the whole fleet.

    A count is one request where Merit reports a total beside the page and two
    where it does not -- see tools/inspect_search_risers.py, which is what
    settles that against a real rig.
    """
    per_count = 1 if merit_reports_totals else 2
    per_rig = 5 * per_count                      # standing
    if wall:
        per_rig += (1 + months) * per_count      # already expired, then a month at a time
    return len(sites) * per_rig
