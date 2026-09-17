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

from features.analytics import questions, rules, stages, workflow
from ui import palette

#: What a piece of work can be, named the way Merit names things rather than
#: with an invented verb. "Book inspection" was asked about and fairly: Merit
#: has no booking, an inspection is performed and submitted, so the honest
#: label is the fact rather than an instruction nobody can follow.
RENEW = 'Certificate due'
MAJOR = 'Major inspection due'
ANNUAL = 'Annual inspection due'
#: Where the riser row does not say which of the two the next date is for.
INSPECT = 'Inspection due'
ASSESS = 'Assessment due'
FINISH = 'Unfinished record'

#: Major and annual are counted apart. They are different jobs on different
#: clocks -- a joint can owe a major while its annual is years off -- and the
#: assessment that sets the dates sets and labels them separately. One
#: "Inspection due" tile hid which of the two anybody actually owed.
KINDS = (RENEW, MAJOR, ANNUAL, INSPECT, ASSESS, FINISH)

#: The two typed kinds, for anything wanting to treat them together.
INSPECTIONS = (MAJOR, ANNUAL, INSPECT)

#: Derived, not invented: a kind of work is the stage it belongs to, so the
#: tiles and the fleet map cannot disagree about what colour "assessment due"
#: is. Major and annual share the inspection hue because they are the same
#: job at two intervals; the list already says which.
KIND_COLOURS = {
    RENEW: palette.stage('certificate_due'),
    MAJOR: palette.stage('inspection_due'),
    ANNUAL: palette.stage('inspection_due'),
    INSPECT: palette.stage('inspection_due'),
    ASSESS: palette.stage('assessment_due'),
    FINISH: palette.stage('inspecting'),
}

#: Which work kind a joint's next inspection date is, by what the row says.
_INSPECT_KINDS = {questions.MAJOR: MAJOR, questions.ANNUAL: ANNUAL}


def inspect_kind(joint) -> str:
    """
    Which inspection is due on this joint, named the way Merit names it.

    The riser row carries one next date and the type that goes with it, so
    this says which job is next rather than which jobs exist. Where the row
    does not say, the generic kind is used rather than guessing at one:
    reporting a major that turns out to be an annual sends somebody to do the
    wrong job.
    """
    return _INSPECT_KINDS.get(joint.due_kind, INSPECT)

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
    #: Whether this is owed now rather than coming up.
    #:
    #: Said here rather than read off `days`, because the two disagree and
    #: this is the one that is right. A joint that cannot go back to service
    #: is owed an inspection today whatever its nominal next date says, and
    #: three of those -- condition 5, next inspection months out -- were being
    #: filed as "soon" by a reader that only had the day count to go on.
    overdue: bool = False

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


def _item(kind, rig_name, joint, when, now, detail='', overdue=False):
    return Item(
        kind=kind, rig=rig_name, joint=joint.joint_number,
        serial=joint.serial, riser_id=joint.riser_id, account=joint.account,
        when=when, days=None if when is None else (when - now).days,
        detail=detail, overdue=overdue,
    )


def gather(rigs: Sequence, records: Sequence = (),
           now: Optional[datetime] = None,
           kinds: Sequence[str] = KINDS, soon=None) -> List[Item]:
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
    history = rules.histories(records)
    found: List[Item] = []

    for placed in stages.place(rigs, records, now, soon):
        joint, rig_name = placed.joint, placed.rig

        if placed.stage == stages.ASSESSMENT_DUE and ASSESS in kinds:
            # Merit's rule is about the assessment, not about an inspection:
            # none on file, or the last one over a year old. So the date shown
            # is when the last one was and the row says which of the two it
            # is, rather than the old wording, which described a different
            # rule and left the reader looking for an inspection.
            held = history.get(joint.riser_id)
            last = held.last_confirmed_assessment if held else None
            if last is None:
                found.append(_item(ASSESS, rig_name, joint, None, now,
                                   'no assessment on file', overdue=True))
            else:
                found.append(_item(
                    ASSESS, rig_name, joint, last + rules.ASSESSMENT_LIFE,
                    now, f'last assessed {(now - last).days}d ago',
                    overdue=True))

        elif (placed.stage in (stages.INSPECTING, stages.ASSESSING)
                and FINISH in kinds):
            # Every open record, however new. Merit counts them all and
            # colours the ones past fourteen days; filtering on that threshold
            # instead hid a draft somebody started this week, which is where
            # three unfinished records became two.
            record = placed.record
            if record is not None:
                what = ('inspection' if record.kind == workflow.INSPECTIONS
                        else 'assessment')
                who = f' · {record.raised_by}' if record.raised_by else ''
                found.append(Item(
                    kind=FINISH, rig=rig_name, joint=joint.joint_number,
                    serial=joint.serial, riser_id=joint.riser_id,
                    account=joint.account, when=record.started,
                    days=None if record.started is None
                    else -(record.age(now) or 0),
                    detail=f'{record.state.title()} {what}{who}',
                    overdue=True))

        # An inspection is asked separately from the stage, because Merit's
        # "due" and a planner's horizon are two different questions. Merit
        # counts a joint due once the date has passed -- that is the stage,
        # and it is what the fleet counts must agree with. A list somebody
        # works from also has to show the one falling due in a fortnight, or
        # the month wall has nothing on it until the day it is late.
        wants = inspect_kind(joint)
        if wants in kinds and placed.stage not in (stages.OUT,
                                                   stages.INSPECTING):
            if placed.stage == stages.INSPECTION_DUE:
                # A joint with no next date is due and cannot say from when:
                # the riser row carries no assessment date and no date the
                # joint was added, so the row says which it is rather than
                # showing a blank.
                #
                # A joint left unfit to return says so instead: it is owed for
                # a different reason from every other row in this list, and
                # "Major inspection · 40d overdue" would hide that the last one
                # was done and produced an answer nobody can work with.
                detail = (joint.why_unfit
                          or (f'{joint.due_words} inspection'
                              if joint.inspection_date_known
                              else 'no inspection date on file'))
                found.append(_item(wants, rig_name, joint,
                                   joint.next_inspection, now, detail,
                                   overdue=True))
            elif joint.inspection_state(now, soon) == 'expiring':
                found.append(_item(wants, rig_name, joint,
                                   joint.next_inspection, now,
                                   f'{joint.due_words} inspection scheduled'))

        # A certificate expires whatever else is going on, so it is asked for
        # every joint rather than only where nothing else is outstanding.
        if RENEW in kinds and placed.stage != stages.OUT:
            standing = joint.certificate_state(now, soon)
            if standing in ('expired', 'expiring'):
                found.append(_item(RENEW, rig_name, joint, joint.expires, now,
                                   overdue=standing == 'expired'))

    # An unfinished record whose riser was not among the joints read is still
    # somebody's work. Placing joints is what removes the double counting, and
    # a record with no joint to place has nothing to double count with -- so it
    # is added rather than quietly lost, which is how a list stops being
    # trustworthy.
    if FINISH in kinds:
        placed_risers = {one.joint.riser_id
                         for one in stages.place(rigs, records, now, soon)}
        for record in records or ():
            if not workflow.unfinished(record.state):
                continue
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
                detail=f'{record.state.title()} {what}{who}', overdue=True))

    # Latest first. Anything without a date goes last rather than pretending
    # to be urgent.
    found.sort(key=lambda item: (item.days is None,
                                 item.days if item.days is not None else 0))
    return found


def shown_kinds(tally: Dict[str, int]) -> tuple:
    """
    Which kinds to draw.

    The untyped inspection tile is a fallback for a riser row that does not say
    which of the two is due -- a gap in the data rather than a step in anybody's
    workflow -- so it appears only when something is in it. The real kinds are
    named at nought, because a step missing from a count reads as one that does
    not exist rather than one nothing is sitting at.
    """
    return tuple(kind for kind in KINDS
                 if kind != INSPECT or tally.get(kind))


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
