"""
Merit's own definitions of due, written out.

Every rule here is quoted from Merit's dashboard specification beside the code
that implements it, because the numbers on this page are compared against
Merit's and a rule invented here is a number that will never agree.

Three of them were wrong before this module existed:

  * Assessment due was "inspected and not yet assessed", which is a different
    idea entirely. Merit says every riser needs an assessment yearly.
  * Draft and pending counted only records already older than fourteen days.
    Merit counts them all and reddens the old ones, so a draft started this
    week was invisible.
  * The pipeline counted every open record as under way while the work list
    counted only the stale ones -- two figures on one page from one fact,
    disagreeing.

What a rule needs and Merit's rows do not carry is said in the code rather
than guessed around.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Sequence

from features.analytics import questions, workflow

#: "OR IF the Most recent assessment date >365 days old"
ASSESSMENT_LIFE = timedelta(days=365)

#: "no major / annual inspection in Confirmed State, that is not earlier than
#: 90 days before the 'next major / annual inspection date'"
COVERS_WITHIN = timedelta(days=90)

#: "This will ignore ad hoc inspections."
COUNTS_AS_INSPECTION = ('major', 'annual')

#: "Color Red if any riser in this state > 14 days." A threshold for the
#: colour, not for the count -- which is the distinction that was missed.
RED_AFTER = timedelta(days=14)


@dataclass
class History:
    """What Merit holds about one riser, as the rules need it."""
    riser_id: str
    #: Any major or annual inspection at all, whatever state. Clause (a) says
    #: "on file" rather than confirmed.
    has_major_annual: bool = False
    #: The most recent confirmed major or annual inspection.
    last_confirmed_inspection: Optional[datetime] = None
    #: The same, kept apart by kind. An annual does not discharge a major:
    #: Merit's clause pairs "major / annual inspection" with "next major /
    #: annual inspection date", so like covers like.
    last_confirmed_major: Optional[datetime] = None
    last_confirmed_annual: Optional[datetime] = None
    #: Any assessment at all, whatever state.
    has_assessment: bool = False
    #: The most recent confirmed assessment.
    last_confirmed_assessment: Optional[datetime] = None
    #: Records still open, oldest first, so one can be named.
    open_inspections: List = None
    open_assessments: List = None

    def __post_init__(self):
        if self.open_inspections is None:
            self.open_inspections = []
        if self.open_assessments is None:
            self.open_assessments = []

    @property
    def oldest_open(self):
        """The record holding this riser up, if any. Inspections come first."""
        for held in (self.open_inspections, self.open_assessments):
            if held:
                return held[0]
        return None


def _is_major_annual(record) -> bool:
    return str(record.type_name or '').strip().lower() in COUNTS_AS_INSPECTION


def _kind_of(record) -> str:
    """'major', 'annual', or '' for ad hoc and anything Merit adds."""
    return questions.inspection_kind(getattr(record, 'type_name', ''))


def histories(records: Sequence) -> Dict[str, History]:
    """Everything the rules need about each riser, from one pass."""
    found: Dict[str, History] = {}

    for record in records or ():
        riser_id = getattr(record, 'riser_id', '')
        if not riser_id:
            continue
        held = found.setdefault(riser_id, History(riser_id))
        confirmed = not workflow.unfinished(record.state)

        if record.kind == workflow.INSPECTIONS:
            if _is_major_annual(record):
                held.has_major_annual = True
                if confirmed and record.started:
                    if (held.last_confirmed_inspection is None
                            or record.started > held.last_confirmed_inspection):
                        held.last_confirmed_inspection = record.started
                    kind = _kind_of(record)
                    name = ('last_confirmed_major' if kind == questions.MAJOR
                            else 'last_confirmed_annual')
                    standing = getattr(held, name)
                    if standing is None or record.started > standing:
                        setattr(held, name, record.started)
            if not confirmed:
                held.open_inspections.append(record)
        else:
            held.has_assessment = True
            if confirmed and record.started:
                if (held.last_confirmed_assessment is None
                        or record.started > held.last_confirmed_assessment):
                    held.last_confirmed_assessment = record.started
            if not confirmed:
                held.open_assessments.append(record)

    for held in found.values():
        held.open_inspections.sort(key=lambda r: r.started or datetime.max)
        held.open_assessments.sort(key=lambda r: r.started or datetime.max)
    return found


def assessment_due(history: Optional[History], now: datetime) -> bool:
    """
    Merit: "Count of Risers -- If no assessment on file, OR IF the Most recent
    assessment date >365 days old."

    Nothing about inspections, which is what the first version of this had
    wrong: it asked whether an inspection had happened since the last
    assessment, and Merit asks whether a year has gone by.
    """
    if history is None or not history.has_assessment:
        return True
    last = history.last_confirmed_assessment
    if last is None:
        # On file but never confirmed. Merit counts the record as being on
        # file; whether it is confirmed is the workflow's business, and an
        # unconfirmed one is caught as work under way instead.
        return False
    return (now - last) > ASSESSMENT_LIFE


def inspection_due(joint, history: Optional[History], now: datetime,
                   known: bool = True) -> bool:
    """
    Merit's four clauses, in order.

    (a) no major/annual inspection on file AND no assessment with a future
        next-inspection date
    (b) the most recent assessment specifies neither next major nor next annual
    (c) it specifies one, that date has passed, and there is no confirmed
        major/annual inspection within ninety days before it

    Clause (a) needs both halves. A joint with a major inspection on file but
    no next date is not due by (a) -- it is waiting for an assessment, which
    is a different job, and treating it as due was over-counting.

    Ahead of all four sits a rule of the customer's rather than Merit's: a
    joint left unfit to return to service owes an inspection whatever its
    dates say. Merit's clauses are all about dates, so a joint at condition 5
    with a next date a year out reads as settled under them -- and it is not
    settled, it is out of service waiting for somebody. That is the one place
    this deliberately says more than Merit does, so it is first and it is
    labelled.
    """
    if not getattr(joint, 'fit_to_return', True):
        return True

    scheduled = joint.next_inspection
    has_future = scheduled is not None and scheduled >= now
    on_file = history is not None and history.has_major_annual
    has_assessment = history is not None and history.has_assessment

    # (a). Only where inspections were actually read: with none read, "no
    # inspection on file" is true of the whole fleet and says nothing.
    if known and not on_file and not has_future:
        return True

    # (b) -- an assessment exists and set no next date
    if has_assessment and scheduled is None:
        return True

    # (c). The kind matters: an annual does not discharge a major. Merit pairs
    # them -- "no major / annual inspection ... 90 days before the next major /
    # annual inspection date" -- and comparing against whichever inspection
    # came last, of whatever kind, closed out majors nobody had done.
    if scheduled is not None and scheduled < now:
        kind = questions.inspection_kind(getattr(joint, 'inspection_type', ''))
        last = None
        if history is not None:
            if kind == questions.MAJOR:
                last = history.last_confirmed_major
            elif kind == questions.ANNUAL:
                last = history.last_confirmed_annual
            else:
                # The row does not say which kind is due. The newest of either
                # is the best that can be said, and saying nothing would report
                # every such joint as never inspected.
                last = history.last_confirmed_inspection
        if last is None:
            # The joint may already carry the same fact: apply_inspections
            # writes it on from the same records. Reading only the history
            # quietly ignored that and called a joint due that had just been
            # inspected.
            last = getattr(joint, 'last_of_due_kind', None)
        covered = last is not None and last >= scheduled - COVERS_WITHIN
        return not covered

    return False


def open_records(history: Optional[History], kind: Optional[str] = None) -> List:
    """
    Records somebody has started and not confirmed, whatever their age.

    Merit's tile counts every one and colours it red past fourteen days. The
    threshold was being used to filter rather than to colour, so a draft
    started this week did not appear at all.
    """
    if history is None:
        return []
    if kind == workflow.INSPECTIONS:
        return list(history.open_inspections)
    if kind == workflow.ASSESSMENTS:
        return list(history.open_assessments)
    return list(history.open_inspections) + list(history.open_assessments)


def is_red(record, now: datetime, after: timedelta = RED_AFTER) -> bool:
    """Old enough that Merit would colour it. A colour, not a filter."""
    if record is None or record.started is None:
        return False
    return (now - record.started) > after
