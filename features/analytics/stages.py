"""
Where every joint stands, one stage each.

A dashboard of exceptions tells you what is wrong. It does not tell you where
the inventory is, and those are different questions: "fourteen joints are
overdue" says nothing about whether the other three hundred are settled, half
inspected, or sitting in somebody's drafts.

So every counted joint is placed at exactly one stage of the round it goes
through -- inspected, assessed, certified, and back again. Exactly one, which
is what makes the stages add up to the fleet and what stops the same joint
being counted as two different jobs.

The order matters and is the whole trick. A joint whose inspection is overdue
*and* has a draft inspection sitting in Merit is not waiting for an inspector;
it is waiting for whoever started that draft. So work in progress is checked
before work that is due, and the answer is the one thing somebody should
actually pick up.
"""

from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Optional, Sequence

from features.analytics import workflow

#: The stages, in the order a joint travels them.
OUT = 'out'
INSPECTING = 'inspecting'
INSPECTION_DUE = 'inspection_due'
ASSESSING = 'assessing'
ASSESSMENT_DUE = 'assessment_due'
CERTIFICATE_DUE = 'certificate_due'
SETTLED = 'settled'

ORDER = (INSPECTION_DUE, INSPECTING, ASSESSMENT_DUE, ASSESSING,
         CERTIFICATE_DUE, SETTLED, OUT)

WORDS = {
    INSPECTION_DUE: 'Inspection due',
    INSPECTING: 'Inspection under way',
    ASSESSMENT_DUE: 'Assessment due',
    ASSESSING: 'Assessment under way',
    CERTIFICATE_DUE: 'Certificate due',
    SETTLED: 'Nothing due',
    OUT: 'Out of programme',
}

#: What each stage means for whoever is reading, in one line.
MEANS = {
    INSPECTION_DUE: 'nobody has started one',
    INSPECTING: 'somebody has, and has not finished',
    ASSESSMENT_DUE: 'inspected, and nothing sets the next date until it is written',
    ASSESSING: 'started, not confirmed',
    CERTIFICATE_DUE: 'expired or expiring, and nothing else is outstanding',
    SETTLED: 'in certificate, inspection scheduled',
    OUT: 'scrapped or not in programme, so nobody owes it anything',
}

COLOURS = {
    INSPECTION_DUE: '#b4453c',
    INSPECTING: '#c9862f',
    ASSESSMENT_DUE: '#8a4a5f',
    ASSESSING: '#a87fa0',
    CERTIFICATE_DUE: '#2c5f8a',
    SETTLED: '#3f7a5f',
    OUT: '#9aa0a6',
}

#: Stages where somebody owes something. `settled` and `out` are not work.
OWED = (INSPECTION_DUE, INSPECTING, ASSESSMENT_DUE, ASSESSING, CERTIFICATE_DUE)


@dataclass(frozen=True)
class Placed:
    """One joint, and where it stands."""
    rig: str
    joint: object
    stage: str
    #: The record holding it up, when something is under way.
    record: Optional[object] = None

    @property
    def label(self) -> str:
        return self.joint.label


def _open_records(records: Sequence) -> Dict[str, Dict[str, object]]:
    """
    The unfinished record per riser, per kind, keeping the oldest.

    The oldest because that is the one that has been waiting longest and so the
    one worth naming; a joint with three abandoned drafts has one problem, not
    three.
    """
    found: Dict[str, Dict[str, object]] = {}
    for record in records or ():
        if not workflow.unfinished(record.state):
            continue
        if not record.riser_id:
            continue
        held = found.setdefault(record.riser_id, {})
        current = held.get(record.kind)
        if current is None or (record.started and current.started
                               and record.started < current.started):
            held[record.kind] = record
    return found


def place(rigs: Sequence, records: Sequence = (),
          now: Optional[datetime] = None) -> List[Placed]:
    """
    Put every joint at exactly one stage.

    Work under way is checked before work that is due: a joint with an overdue
    inspection and a draft inspection already open is waiting for whoever
    started the draft, not for an inspector, and saying both would be counting
    one job twice.
    """
    now = now or datetime.now()
    open_records = _open_records(records)
    placed: List[Placed] = []

    for rig in rigs:
        for joint in rig.joints:
            held = open_records.get(joint.riser_id, {})
            inspection = held.get(workflow.INSPECTIONS)
            assessment = held.get(workflow.ASSESSMENTS)

            if not joint.counted:
                stage, record = OUT, None
            elif inspection is not None:
                stage, record = INSPECTING, inspection
            elif assessment is not None:
                stage, record = ASSESSING, assessment
            elif joint.inspection_state(now) == 'done':
                stage, record = ASSESSMENT_DUE, None
            elif joint.inspection_state(now) in ('expired', 'expiring'):
                stage, record = INSPECTION_DUE, None
            elif joint.certificate_state(now) in ('expired', 'expiring'):
                stage, record = CERTIFICATE_DUE, None
            else:
                stage, record = SETTLED, None

            placed.append(Placed(rig.name, joint, stage, record))

    return placed


def counts(placed: Sequence[Placed]) -> Dict[str, int]:
    """How many joints sit at each stage. These add up to the fleet."""
    tally: Counter = Counter(one.stage for one in placed)
    return {stage: tally.get(stage, 0) for stage in ORDER}


def at(placed: Sequence[Placed], stage: str) -> List[Placed]:
    return [one for one in placed if one.stage == stage]


def owed(placed: Sequence[Placed]) -> List[Placed]:
    """Everything somebody owes something on."""
    return [one for one in placed if one.stage in OWED]


def by_rig(placed: Sequence[Placed]) -> Dict[str, Dict[str, int]]:
    """
    Each rig's joints by stage, so one rig holding all the trouble is visible.

    Averaged across a fleet a bad rig disappears; this is what shows it.
    """
    found: Dict[str, Dict[str, int]] = {}
    for one in placed:
        row = found.setdefault(one.rig, {stage: 0 for stage in ORDER})
        row[one.stage] += 1
    return found
