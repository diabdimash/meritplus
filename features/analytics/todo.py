"""
Everything owed, in one list.

A certificate expiring, an inspection falling due, an assessment nobody has
written and a draft somebody abandoned are four different records in Merit and
one thing to whoever plans the week: work with a date on it. Split across three
views they had to be gathered by hand and no page could answer "what do I do
next".

So they become one shape. Each item says what to do, which joint, when it was
or is due, and how late that makes it -- and sorts with the latest first,
because that is the order somebody works through.

The counting lives here and nothing here draws. Everything it needs has already
been read for the other views; this asks Merit for nothing.
"""

from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Optional, Sequence

from features.analytics import questions, workflow

#: What a piece of work can be. Ordered by who does it rather than by urgency,
#: since urgency is the date's job.
RENEW = 'Renew certificate'
INSPECT = 'Book inspection'
ASSESS = 'Write assessment'
FINISH = 'Finish draft'

KINDS = (RENEW, INSPECT, ASSESS, FINISH)

KIND_COLOURS = {
    RENEW: '#8a4a5f',
    INSPECT: '#2c5f8a',
    ASSESS: '#3f7a5f',
    FINISH: '#c9862f',
}

#: Said on the row so the date is never bare. "Due" and "overdue" mean
#: different things to somebody reading a list of forty.
LATE, SOON, AHEAD = 'late', 'soon', 'ahead'


@dataclass(frozen=True)
class Item:
    """One thing somebody owes."""
    kind: str
    rig: str
    joint: str
    serial: str
    riser_id: str
    #: When it was due, or when the clock started for a draft.
    when: Optional[datetime]
    #: Negative is late.
    days: Optional[int]
    account: str = ''
    detail: str = ''

    @property
    def urgency(self) -> str:
        if self.days is None:
            return SOON
        if self.days < 0:
            return LATE
        return SOON if self.days <= 30 else AHEAD

    @property
    def says(self) -> str:
        """How late this is, in words, because a bare date says nothing."""
        if self.days is None:
            return self.detail or ''
        if self.days < 0:
            return f'{abs(self.days)}d overdue'
        if self.days == 0:
            return 'today'
        return f'in {self.days}d'

    @property
    def label(self) -> str:
        return self.joint or self.serial or self.riser_id


def _item(kind, rig_name, joint, when, now, detail=''):
    return Item(
        kind=kind, rig=rig_name, joint=joint.joint_number,
        serial=joint.serial, riser_id=joint.riser_id, account=joint.account,
        when=when, days=None if when is None else (when - now).days,
        detail=detail,
    )


def gather(rigs: Sequence, records: Sequence = (),
           now: Optional[datetime] = None,
           kinds: Sequence[str] = KINDS) -> List[Item]:
    """
    Everything owed across the rigs given, latest first.

    Nothing is asked of Merit: the certificates and inspection dates came off
    the riser row, and the drafts came from the records already read for the
    workflow. This is arithmetic on both.
    """
    now = now or datetime.now()
    found: List[Item] = []

    for rig in rigs:
        for joint in rig.counted():
            if RENEW in kinds:
                standing = joint.certificate_state(now)
                if standing in ('expired', 'expiring'):
                    found.append(_item(RENEW, rig.name, joint, joint.expires, now))

            if INSPECT in kinds:
                standing = joint.inspection_state(now)
                if standing in ('expired', 'expiring'):
                    found.append(_item(INSPECT, rig.name, joint,
                                       joint.next_inspection, now,
                                       joint.inspection_type))
                elif standing == 'done':
                    # Inspected, and nothing says when the next one is until
                    # somebody writes the assessment. That is the work.
                    if ASSESS in kinds:
                        found.append(_item(
                            ASSESS, rig.name, joint, joint.last_inspected, now,
                            'inspected, next date unset'))

    if FINISH in kinds:
        for record in workflow.stuck(records, now):
            found.append(Item(
                kind=FINISH, rig=record.rig, joint=record.joint,
                serial=record.serial, riser_id=record.riser_id,
                account=record.account, when=record.started,
                days=None if record.started is None else -(record.age(now) or 0),
                detail=f'{record.state.title()} '
                       f'{"inspection" if record.kind == workflow.INSPECTIONS else "assessment"}'
                       f' · {record.raised_by}' if record.raised_by else
                       record.state.title(),
            ))

    # Latest first. Anything without a date goes last rather than pretending
    # to be urgent.
    found.sort(key=lambda item: (item.days is None,
                                 item.days if item.days is not None else 0))
    return found


def _assess_days(joint, now: datetime) -> Optional[int]:
    """An assessment is owed from the day the inspection was confirmed."""
    if joint.last_inspected is None:
        return None
    return -(now - joint.last_inspected).days


def counts(items: Sequence[Item]) -> Dict[str, int]:
    """How much of each kind of work there is."""
    tally: Counter = Counter()
    for item in items:
        tally[item.kind] += 1
    return {kind: tally.get(kind, 0) for kind in KINDS}


def by_urgency(items: Sequence[Item]) -> Dict[str, int]:
    tally: Counter = Counter()
    for item in items:
        tally[item.urgency] += 1
    return {name: tally.get(name, 0) for name in (LATE, SOON, AHEAD)}


def by_rig(items: Sequence[Item]) -> Dict[str, int]:
    tally: Counter = Counter()
    for item in items:
        tally[item.rig or 'Unattributed'] += 1
    return dict(tally.most_common())


def overdue(items: Sequence[Item]) -> List[Item]:
    return [item for item in items if item.urgency == LATE]


def month_wall(items: Sequence[Item], months: int = 12,
               now: Optional[datetime] = None) -> Dict:
    """
    What lands each month, by kind of work.

    One chart for all four rather than one per view. A month where
    certificates, inspections and assessments all fall together is the month
    somebody has to plan around, and that is only visible when they are drawn
    on the same axis.
    """
    now = now or datetime.now()
    starts, year, month = [], now.year, now.month
    for _ in range(months):
        starts.append(datetime(year, month, 1))
        month += 1
        if month > 12:
            month, year = 1, year + 1

    rows = {kind: [0] * months for kind in KINDS}
    late = {kind: 0 for kind in KINDS}

    for item in items:
        if item.when is None:
            continue
        if item.when < starts[0]:
            late[item.kind] += 1
            continue
        for index, start in enumerate(starts):
            end = (starts[index + 1] if index + 1 < months
                   else datetime(start.year + (start.month == 12),
                                 start.month % 12 + 1, 1))
            if start <= item.when < end:
                rows[item.kind][index] += 1
                break

    return {
        'months': [start.strftime('%b %y') for start in starts],
        'rows': {kind: counts for kind, counts in rows.items() if any(counts)},
        'late': {kind: count for kind, count in late.items() if count},
    }
