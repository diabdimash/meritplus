"""
The questions the dashboard asks, and what it costs to ask them.

Merit was asked directly what it can answer, from inside the app, and gave
three answers that between them settled the design:

  1. Every riser carries certificateIssueDate and certificateExpirationDate as
     epoch seconds. So one request per rig brings back everything the whole
     dashboard needs, and every count below is worked out here from those rows
     rather than asked for again.

  2. Merit's expired, overdue and valid filters are ignored -- each returned
     the entire rig, 113 of 113. Built on those, a dashboard would have
     reported every joint on every rig as expired and overdue, which looks like
     a fleet emergency and is a bug. They are not used.

  3. Merit reports a total beside the page, which no longer matters now that
     the rows are wanted anyway.

That makes the fleet 52 requests rather than the 936 the first design would
have cost. Everything after `read_rigs` is a pure function of what it returned,
so it is tested without a network at all.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Callable, Dict, List, Optional, Sequence

from core.api_client import MeritAPIClient
from core.logger import logger

#: How far ahead the wall looks.
MONTHS_AHEAD = 12

#: What counts as "soon" for a certificate that has not lapsed yet: long enough
#: to plan an inspection around, short enough to still be a warning.
EXPIRING_SOON = timedelta(days=60)

#: What a joint's certificate can be. Ordered worst first, which is the order
#: they are worth reading in.
STATES = ('expired', 'expiring', 'valid', 'unknown')

STATE_COLOURS = {
    'expired': '#b4453c',
    'expiring': '#c9862f',
    'valid': '#3f7a5f',
    'unknown': '#9aa0a6',
}

STATE_WORDS = {
    'expired': 'Expired',
    'expiring': 'Expiring soon',
    'valid': 'In certificate',
    'unknown': 'No certificate date',
}


def _moment(value) -> Optional[datetime]:
    """Merit sends epoch seconds; some endpoints send milliseconds."""
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return None
    if value <= 0:
        return None
    try:
        return datetime.fromtimestamp(value / 1000 if value > 1e10 else value)
    except (ValueError, OSError, OverflowError):
        return None


@dataclass(frozen=True)
class Joint:
    """One riser, and where its certificate stands."""
    riser_id: str
    joint_number: str
    serial: str
    issued: Optional[datetime]
    expires: Optional[datetime]

    def state(self, now: datetime, soon: timedelta = EXPIRING_SOON) -> str:
        if self.expires is None:
            return 'unknown'
        if self.expires < now:
            return 'expired'
        return 'expiring' if self.expires <= now + soon else 'valid'

    def days_left(self, now: datetime) -> Optional[int]:
        return None if self.expires is None else (self.expires - now).days

    @property
    def label(self) -> str:
        return self.joint_number or self.serial or self.riser_id


@dataclass
class RigStanding:
    """A rig, its joints, and what that adds up to."""
    site_id: str
    name: str
    account: str = ''
    joints: List[Joint] = field(default_factory=list)
    #: Set when Merit could not be read, so the page says "not known" rather
    #: than drawing a zero that looks like good news.
    error: str = ''

    def counts(self, now: datetime) -> Dict[str, int]:
        tally = {state: 0 for state in STATES}
        for joint in self.joints:
            tally[joint.state(now)] += 1
        return tally

    def needing_attention(self, now: datetime) -> List[Joint]:
        """Worst first, then soonest, which is the order to work through."""
        wanted = [j for j in self.joints if j.state(now) in ('expired', 'expiring')]
        return sorted(wanted, key=lambda j: (j.expires or datetime.max))

    @property
    def total(self) -> int:
        return len(self.joints)


@dataclass
class ExpiryWall:
    """How many certificates fall due each month, per rig."""
    months: List[str] = field(default_factory=list)
    rows: Dict[str, List[int]] = field(default_factory=dict)
    #: Already lapsed, which belongs to no future month.
    already: Dict[str, int] = field(default_factory=dict)

    def total_in(self, month: str) -> int:
        if month not in self.months:
            return 0
        index = self.months.index(month)
        return sum(row[index] for row in self.rows.values())

    @property
    def busiest(self) -> Optional[str]:
        totals = [self.total_in(month) for month in self.months]
        return self.months[totals.index(max(totals))] if any(totals) else None

    @property
    def expired_total(self) -> int:
        return sum(self.already.values())


# -- the one thing that talks to Merit -------------------------------------

def sample_rows(auth, site_id: str, count: int = 3) -> List[Dict]:
    """
    A few riser rows exactly as Merit sends them, for looking inside.

    The riser row carries account, assessment, rig and status as nested
    objects, and what is in them decides how much of the dashboard needs a
    second endpoint at all. Reported rather than assumed, as the certificate
    dates were.
    """
    return MeritAPIClient(auth).search_risers([site_id], count=count)


def read_rigs(auth, sites: Sequence[Dict],
              progress: Optional[Callable[[int, int, str], None]] = None
              ) -> List[RigStanding]:
    """
    Every joint on the given rigs, with its certificate dates.

    One request per rig, and the only request the dashboard makes. Merit's
    expired and overdue filters are deliberately not used: asked directly, each
    returned the whole rig, so a dashboard built on them would have called
    every joint expired.
    """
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
            for riser in api.search_risers([site_id]):
                identifier = riser.get('id')
                if not identifier:
                    continue
                rig.joints.append(Joint(
                    riser_id=str(identifier),
                    joint_number=str(riser.get('jointNumber') or '').strip(),
                    serial=str(riser.get('serialNumber') or '').strip(),
                    issued=_moment(riser.get('certificateIssueDate')),
                    expires=_moment(riser.get('certificateExpirationDate')),
                ))
        except Exception as exc:
            logger.error(f"Could not read {name}: {exc}")
            rig.error = str(exc)
        found.append(rig)

    return found


def requests_for(sites: Sequence[Dict]) -> int:
    """
    What reading these rigs costs: one request each.

    Worth stating. The first design of this asked Merit a question per month
    per rig and would have cost 936 for the fleet, which is the same shape of
    mistake that once made filling four rows of a COS sheet read two hundred
    joints one at a time.
    """
    return len(sites)


# -- everything else is arithmetic on what came back -----------------------

def _month_starts(now: datetime, count: int) -> List[datetime]:
    starts, year, month = [], now.year, now.month
    for _ in range(count):
        starts.append(datetime(year, month, 1))
        month += 1
        if month > 12:
            month, year = 1, year + 1
    return starts


def expiry_wall(rigs: Sequence[RigStanding], months: int = MONTHS_AHEAD,
                now: Optional[datetime] = None) -> ExpiryWall:
    """
    When each rig's certificates fall due, month by month.

    A rig is usually certified in one campaign, so its whole string comes due
    together: this is a wall with spikes in it, not a smooth slope, and the
    spike is the month somebody has to plan for.
    """
    now = now or datetime.now()
    starts = _month_starts(now, months)
    wall = ExpiryWall(months=[start.strftime('%b %y') for start in starts])

    for rig in rigs:
        row = [0] * months
        already = 0
        for joint in rig.joints:
            if joint.expires is None:
                continue
            if joint.expires < starts[0]:
                already += 1
                continue
            for index, start in enumerate(starts):
                end = (starts[index + 1] if index + 1 < months
                       else datetime(start.year + (start.month == 12),
                                     start.month % 12 + 1, 1))
                if start <= joint.expires < end:
                    row[index] += 1
                    break
        wall.rows[rig.name] = row
        wall.already[rig.name] = already

    return wall


def fleet_counts(rigs: Sequence[RigStanding],
                 now: Optional[datetime] = None) -> Dict[str, int]:
    """One tally across every rig read."""
    now = now or datetime.now()
    tally = {state: 0 for state in STATES}
    for rig in rigs:
        for state, count in rig.counts(now).items():
            tally[state] += count
    return tally


def attention_list(rigs: Sequence[RigStanding],
                   now: Optional[datetime] = None,
                   limit: Optional[int] = None) -> List[tuple]:
    """
    Every joint needing something, worst first, as (rig, joint) pairs.

    The list under the charts. A count tells you there is a problem; this tells
    you which joint it is, which is the part somebody can act on.
    """
    now = now or datetime.now()
    found = []
    for rig in rigs:
        for joint in rig.needing_attention(now):
            found.append((rig, joint))
    found.sort(key=lambda pair: (pair[1].expires or datetime.max))
    return found[:limit] if limit else found


def certificate_life(rigs: Sequence[RigStanding]) -> Optional[int]:
    """
    The usual gap between a certificate being issued and expiring, in days.

    Reported rather than assumed. The COS generator writes an expiry exactly a
    year after the inspection, and the first real riser read here carried 422
    days, so the two do not agree and it is worth being able to see which.
    """
    spans = sorted(
        (joint.expires - joint.issued).days
        for rig in rigs for joint in rig.joints
        if joint.issued and joint.expires and joint.expires > joint.issued)
    return spans[len(spans) // 2] if spans else None
