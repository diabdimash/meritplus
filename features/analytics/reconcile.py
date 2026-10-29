"""
Why this page's number differs from Merit's.

Both numbers on the screen are right and they count different things, which is
the worst kind of disagreement: nothing is broken, so nothing gets fixed, and
the person reading has to take somebody's word for which to believe.

Merit's six figures overlap each other. A joint with no assessment on file and
a draft assessment somebody started this morning is counted twice -- once under
Assessments due and once under New and draft. Adding Merit's tiles up
double-counts, which is fine for Merit, whose tiles are six separate questions,
and wrong for a work list, where it would put the same joint in front of
somebody twice.

This page's list puts each joint at exactly one stage, and work under way beats
work that is due: a joint somebody has already started an assessment on is not
also waiting for one.

So rather than argue, the two are joined. Merit returns the rows behind each
figure, and each row carries the riser it is about; this page knows where it
put that riser. The difference is then not a claim but a list -- these three
joints, Merit calls them due, this page calls them being assessed -- and
whoever is reading can decide which they wanted.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence

from domain.model import Riser
from features.analytics import merit, stages

#: Which stage on this page answers each of Merit's figures. Two of Merit's
#: figures are the same stage here, because this page does not separate a
#: record somebody is still writing from one waiting on approval -- both are
#: "somebody has this and has not finished".
ANSWERS = {
    'assessments_due': (stages.ASSESSMENT_DUE,),
    'inspections_due': (stages.INSPECTION_DUE,),
    'assessments_new_draft': (stages.ASSESSING,),
    'assessments_pending': (stages.ASSESSING,),
    'inspections_draft': (stages.INSPECTING,),
    'inspections_pending': (stages.INSPECTING,),
}


def riser_id(row: Dict) -> str:
    """
    The riser a Merit row is about, whichever of the three shapes it is.

    A riser row carries its own id; an assessment or inspection row carries it
    under "riser". Both are looked for rather than one being assumed.
    """
    if not isinstance(row, dict):
        return ''
    held = row.get('riser')
    if isinstance(held, dict) and held.get('id'):
        return str(held['id'])
    return str(row.get('id') or '')


def label_of(row: Dict) -> str:
    """What to call the joint on screen."""
    held = row.get('riser') if isinstance(row.get('riser'), dict) else row
    riser = Riser.from_merit(held)
    named = (riser.joint_number or riser.serial_number) if riser else ''
    return named or riser_id(row)[:8] or '-'


@dataclass
class Difference:
    """One joint the two disagree about."""
    riser_id: str
    label: str
    #: Where this page put it, or '' if this page never read it.
    stage: str = ''
    rig: str = ''

    @property
    def because(self) -> str:
        if not self.stage:
            return 'not among the joints read'
        return f'{stages.WORDS[self.stage]} - {stages.MEANS[self.stage]}'


@dataclass
class Reconciliation:
    """One of Merit's figures, against this page's answer to it."""
    key: str
    words: str
    #: What Merit says. None if the ask failed.
    merit_total: Optional[int]
    #: What this page puts at the stage answering it.
    here: int = 0
    #: Merit counted these, this page does not.
    only_merit: List[Difference] = field(default_factory=list)
    #: This page counts these, Merit did not return them.
    only_here: List[Difference] = field(default_factory=list)
    #: Merit sent a page of its rows rather than all of them, so the
    #: joint-by-joint part is of what came back, not of the whole figure.
    partial: bool = False

    @property
    def known(self) -> bool:
        return self.merit_total is not None

    @property
    def agrees(self) -> bool:
        return self.known and not self.only_merit and not self.only_here

    @property
    def says(self) -> str:
        """The difference in one line, or empty when they agree."""
        if not self.known:
            return ''
        if self.partial and self.merit_total != self.here:
            return f'this page: {self.here}'
        if self.agrees:
            return ''
        return f'this page: {self.here}'

    @property
    def reasons(self) -> Dict[str, int]:
        """Where this page put the joints Merit counted, most first."""
        tally: Dict[str, int] = {}
        for one in self.only_merit:
            tally[one.because] = tally.get(one.because, 0) + 1
        return dict(sorted(tally.items(), key=lambda pair: -pair[1]))


def against(tally, placed: Sequence, key: Optional[str] = None
            ) -> Reconciliation:
    """
    One of Merit's figures against where this page put those joints.

    Only the rows Merit actually sent can be joined, so where Merit returned a
    page of a larger figure that is said rather than the missing rows being
    treated as agreement.
    """
    key = key or (tally.key if tally is not None else '')
    words = merit.BY_KEY[key].words if key in merit.BY_KEY else key
    wanted = ANSWERS.get(key, ())

    if tally is None or not tally.known:
        return Reconciliation(key, words, None)

    here_placed = [one for one in placed if one.stage in wanted]
    at = {one.joint.riser_id: one for one in placed}

    only_merit: List[Difference] = []
    counted = set()
    for row in tally.rows:
        rid = riser_id(row)
        counted.add(rid)
        found = at.get(rid)
        if found is not None and found.stage in wanted:
            continue
        only_merit.append(Difference(
            rid, label_of(row),
            stage=found.stage if found is not None else '',
            rig=found.rig if found is not None else ''))

    only_here = [
        Difference(one.joint.riser_id, one.label, one.stage, one.rig)
        for one in here_placed if one.joint.riser_id not in counted
    ]

    return Reconciliation(key, words, tally.total, len(here_placed),
                          only_merit, only_here, tally.partial)


def all_of(tallies: Dict, placed: Sequence) -> Dict[str, Reconciliation]:
    """Every figure, reconciled."""
    return {key: against(tallies.get(key), placed, key)
            for key in merit.BY_KEY}


def overlap(tallies: Dict) -> Optional[int]:
    """
    How much of Merit's own set is the same joint counted twice.

    Not computable from the totals -- it needs the rows -- and the point of
    saying it is that Merit's tiles are six questions rather than six parts of
    one number, so adding them is not a thing anybody should do.
    """
    seen: Dict[str, int] = {}
    for tally in tallies.values():
        if tally is None or not tally.known:
            return None
        for row in tally.rows:
            rid = riser_id(row)
            if rid:
                seen[rid] = seen.get(rid, 0) + 1
    return sum(count - 1 for count in seen.values() if count > 1)
