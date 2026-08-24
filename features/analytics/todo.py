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

from features.analytics import questions, stages, workflow

#: What a piece of work can be, named the way Merit names things rather than
#: with an invented verb. "Book inspection" was asked about and fairly: Merit
#: has no booking, an inspection is performed and submitted, so the honest
#: label is the fact rather than an instruction nobody can follow.
RENEW = 'Certificate due'
INSPECT = 'Inspection due'
ASSESS = 'Assessment due'
FINISH = 'Unfinished record'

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

    Built from where each joint stands rather than from each fact separately,
    which is what stops one job being listed twice. A joint whose inspection is
    overdue and whose draft inspection is open owes one thing -- finish the
    draft -- not two, and an assessment somebody has started is not also an
    assessment nobody has written.

    A certificate is the exception and is asked separately: it expires whatever
    else is happening, so a joint can owe a certificate and something else at
    once, and those really are two jobs.

    Nothing is asked of Merit. The dates came off the riser row and the records
    were already read for the workflow view.
    """
    now = now or datetime.now()
    found: List[Item] = []

    for placed in stages.place(rigs, records, now):
        joint, rig_name = placed.joint, placed.rig

        if placed.stage == stages.INSPECTION_DUE and INSPECT in kinds:
            # A joint with no next date is due and cannot say from when: the
            # riser row carries no assessment date and no date the joint was
            # added, so the row says which it is rather than showing a blank.
            detail = (joint.inspection_type if joint.inspection_date_known
                      else 'no inspection date on file')
            found.append(_item(INSPECT, rig_name, joint,
                               joint.next_inspection, now, detail))

        elif placed.stage == stages.ASSESSMENT_DUE and ASSESS in kinds:
            found.append(_item(ASSESS, rig_name, joint, joint.last_inspected,
                               now, 'inspected, next date unset'))

        elif placed.stage in (stages.INSPECTING, stages.ASSESSING)                 and FINISH in kinds:
            record = placed.record
            if record is not None and record.stale(now):
                what = ('inspection' if record.kind == workflow.INSPECTIONS
                        else 'assessment')
                who = f' · {record.raised_by}' if record.raised_by else ''
                found.append(Item(
                    kind=FINISH, rig=rig_name, joint=joint.joint_number,
                    serial=joint.serial, riser_id=joint.riser_id,
                    account=joint.account, when=record.started,
                    days=None if record.started is None
                    else -(record.age(now) or 0),
                    detail=f'{record.state.title()} {what}{who}'))

        # A certificate expires whatever else is going on, so it is asked for
        # every joint rather than only where nothing else is outstanding.
        if RENEW in kinds and placed.stage != stages.OUT:
            if joint.certificate_state(now) in ('expired', 'expiring'):
                found.append(_item(RENEW, rig_name, joint, joint.expires, now))

    # An unfinished record whose riser was not among the joints read is still
    # somebody's work. Placing joints is what removes the double counting, and
    # a record with no joint to place has nothing to double count with -- so it
    # is added rather than quietly lost, which is how a list stops being
    # trustworthy.
    if FINISH in kinds:
        placed_risers = {one.joint.riser_id
                         for one in stages.place(rigs, records, now)}
        for record in workflow.stuck(records, now):
            if record.riser_id in placed_risers:
                continue
            what = ('inspection' if record.kind == workflow.INSPECTIONS
                    else 'assessment')
            who = f' · {record.raised_by}' if record.raised_by else ''
            found.append(Item(
                kind=FINISH, rig=record.rig, joint=record.joint,
                serial=record.serial, riser_id=record.riser_id,
                account=record.account, when=record.started,
                days=None if record.started is None else -(record.age(now) or 0),
                detail=f'{record.state.title()} {what}{who}'))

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
