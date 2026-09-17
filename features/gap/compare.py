"""
What changed between a riser's last two inspections.

Merit records a condition against each sub-component, every time somebody
looks. It never puts two of those side by side, so "is this joint getting
worse?" is a question the system of record cannot answer: you open one
inspection, write the grades down, open another, and compare by hand.

This module does that comparison, and nothing else -- no network, no
drawing. It takes two inspections and says what moved.

Three things make it more than subtraction.

**Grade 0 is not a good result.** Merit's condition scale runs 1 (no damage)
to 5 (severe), and 0 means Access Not Permitted -- nobody could reach the
part. A part that read 4 last year and 0 this year has not been repaired;
it has not been looked at. Subtracting would call that an improvement of
four grades, which is the most dangerous sentence this tool could print.
So the two directions across 0 are their own verdicts, `BLOCKED` and
`FIRST`, and neither is counted as better or worse.

**A part can be missing rather than unchanged.** Inspections do not all
record the same sub-components -- an ad hoc look at one end records that
end. A part in the older inspection and not the newer one is `DROPPED`,
not a change to nothing; the other way round is `ADDED`. Both are reported,
because a part that quietly stopped being inspected is exactly what a gap
analysis is for.

**Two inspections of different types are not like for like.** A major and
an ad hoc examine different amounts of riser, so a comparison across them
can show a part "improving" when it was simply examined more carefully the
first time. The pairing does not refuse -- often it is all there is -- but
every pair carries whether it is like for like, and the report says so.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional, Sequence, Tuple

from domain import catalog
from domain.model import Inspection

#: Merit's inspection status ids, from domain/catalogs.json.
DRAFT, PENDING, CONFIRMED, REJECTED = 1, 2, 3, 4

#: What one sub-component's condition did between the two inspections.
WORSE = 'worse'
BETTER = 'better'
SAME = 'same'
#: Graded before, unreachable now. Not an improvement -- see the module note.
BLOCKED = 'blocked'
#: Unreachable before, graded now. The first real look at the part.
FIRST = 'first'
#: Not recorded by the older inspection.
ADDED = 'added'
#: Recorded by the older inspection and not by the newer one.
DROPPED = 'dropped'

#: The parts of a riser, in the order somebody walks one: the box end, the
#: body, then the pin end. Merit sends the components in whatever order its
#: record happens to hold, and a joint read box, pin, main tube, box reads
#: as three joints. Anything Merit sends that is not one of these keeps its
#: own name and sorts after them rather than being dropped.
COMPONENT_ORDER = ('Box-End', 'Main Tube', 'Pin-End')


def plain(name) -> str:
    """
    A name with the spelling taken out of it.

    Merit does not spell a component the same way in every inspection: the
    same riser came back with "Main Tube" on one and "Main-Tube" on the
    other. Keyed on the name as sent, that is two components -- so the panel
    drew two Main Tube cards, one saying every part was newly recorded and
    the other saying every part was no longer recorded, when nothing had
    changed at all but a hyphen.

    Case, spacing and punctuation go; nothing else does. Two names that
    differ by more than that are still two parts.
    """
    return ''.join(c for c in str(name or '').lower() if c.isalnum())


#: The component order, by the same plain spelling the parts are keyed on.
_ORDER_PLAIN = tuple(plain(one) for one in COMPONENT_ORDER)


def component_key(name: str):
    """Sort key putting the two ends around the body, strangers last."""
    try:
        return (_ORDER_PLAIN.index(plain(name)), '')
    except ValueError:
        return (len(COMPONENT_ORDER), str(name))


#: Reading order for a person: the ones that need doing something about
#: first, then the quiet ones.
VERDICT_ORDER = (WORSE, BLOCKED, DROPPED, ADDED, FIRST, BETTER, SAME)

VERDICT_WORDS = {
    WORSE: 'Worse',
    BETTER: 'Better',
    SAME: 'Unchanged',
    BLOCKED: 'Not reached this time',
    FIRST: 'Reached for the first time',
    ADDED: 'Newly recorded',
    DROPPED: 'No longer recorded',
}


def is_graded(grade: Optional[int]) -> bool:
    """
    Whether a grade says anything about damage.

    1 to 5 do. None means nobody recorded the part, and 0 means Access Not
    Permitted -- the absence of a result rather than a good one. Both are
    reasons not to do arithmetic.
    """
    return grade is not None and 1 <= int(grade) <= 5


def grade_words(grade: Optional[int]) -> str:
    """A grade as a person reads it."""
    if grade is None:
        return 'not recorded'
    if int(grade) == catalog.ACCESS_NOT_PERMITTED:
        return 'not reached'
    return str(int(grade))


def _plural(n: int, word: str) -> str:
    return f'{n} {word}' if n == 1 else f'{n} {word}s'


@dataclass(frozen=True)
class Shift:
    """One sub-component, then and now."""

    component: str
    part: str
    before: Optional[int]
    after: Optional[int]
    verdict: str
    #: What the inspectors wrote against the part, both times. This is where
    #: the reason lives -- "Corrosion on fasteners" -- and a grade without it
    #: sends somebody back into Merit to find out why.
    #:
    #: Both, because one alone does not say what changed. A part reading 3
    #: both times with "slight crack at booster line pocket" then and
    #: "crack, 40mm, monitored" now has not moved a grade and is not the
    #: same part it was.
    notes: str = ''
    notes_before: str = ''

    @property
    def steps(self) -> int:
        """
        How many grades it moved, where moving is a meaningful idea.

        Nought across a 0, because the distance between "grade 4" and "could
        not be reached" is not four of anything.
        """
        if not (is_graded(self.before) and is_graded(self.after)):
            return 0
        return int(self.after) - int(self.before)

    @property
    def where(self) -> str:
        """The part, named the way an inspection report names it."""
        return f'{self.component} / {self.part}'

    @property
    def said(self) -> str:
        """One line, in the words somebody would use out loud."""
        if self.verdict == WORSE:
            return f'{self.before} to {self.after}'
        if self.verdict == BETTER:
            return f'{self.before} to {self.after}, repaired or re-graded'
        if self.verdict == SAME:
            return f'still {grade_words(self.after)}'
        if self.verdict == BLOCKED:
            return f'was {self.before}, not reached this time'
        if self.verdict == FIRST:
            return f'not reached last time, now {self.after}'
        if self.verdict == ADDED:
            return f'{grade_words(self.after)}, not recorded last time'
        return f'was {grade_words(self.before)}, not recorded this time'


def verdict_of(before: Optional[int], after: Optional[int]) -> str:
    """
    What a pair of grades did.

    The order matters. Absence is settled before unreachability, and
    unreachability before arithmetic, so that nothing crossing a 0 is ever
    subtracted.
    """
    if before is None and after is None:
        return SAME
    if before is None:
        return ADDED
    if after is None:
        return DROPPED
    if is_graded(before) and not is_graded(after):
        return BLOCKED
    if is_graded(after) and not is_graded(before):
        return FIRST
    if not is_graded(before) and not is_graded(after):
        # Unreachable both times. Nothing moved, and nothing was learnt.
        return SAME
    if int(after) > int(before):
        return WORSE
    if int(after) < int(before):
        return BETTER
    return SAME


@dataclass(frozen=True)
class Seen:
    """One inspection, as much of it as a comparison needs."""

    id: str
    when: Optional[datetime] = None
    kind: str = ''
    status: str = ''
    by: str = ''

    @property
    def day(self) -> str:
        return self.when.strftime('%Y-%m-%d') if self.when else 'undated'

    @property
    def short_day(self) -> str:
        """
        The date as it goes in a row: 12 Mar 24.

        Two ISO dates and an interval in one cell is nineteen characters of
        digits and hyphens, and a person reads none of it at a glance. The
        month as a word is what makes a pair of dates scan as a pair.
        """
        return self.when.strftime('%d %b %y') if self.when else 'undated'


def _parts(inspection: Optional[Inspection]) -> Dict[Tuple[str, str], object]:
    """
    An inspection's sub-components, keyed by where they sit.

    By component and name rather than by Merit's key, because the key is not
    stable across inspection types -- the same part comes back as `zndt` in
    one and under its own name in another -- while the pair (component, name)
    is what an inspector would point at.

    Keyed on `plain` spellings of both, because Merit does not spell the
    names the same way in every inspection either. The names as sent are
    kept for showing; only the key is flattened.
    """
    if inspection is None:
        return {}
    return {(plain(sub.component), plain(sub.name)): sub
            for sub in inspection.sub_components}


@dataclass(frozen=True)
class Gap:
    """A riser, its last two inspections, and everything that moved."""

    riser_id: str
    joint: str
    serial: str
    site: str
    latest: Seen
    previous: Seen
    shifts: List[Shift] = field(default_factory=list)

    @property
    def like_for_like(self) -> bool:
        """Whether the two inspections were the same kind of look."""
        return bool(self.latest.kind) and self.latest.kind == self.previous.kind

    @property
    def days_between(self) -> Optional[int]:
        if not (self.latest.when and self.previous.when):
            return None
        return (self.latest.when - self.previous.when).days

    def of(self, verdict: str) -> List[Shift]:
        return [s for s in self.shifts if s.verdict == verdict]

    @property
    def counts(self) -> Dict[str, int]:
        found = {name: 0 for name in VERDICT_ORDER}
        for shift in self.shifts:
            found[shift.verdict] = found.get(shift.verdict, 0) + 1
        return found

    @property
    def worst(self) -> Optional[Shift]:
        """
        The single shift that most deserves somebody's attention.

        Worsening first, by how far it fell and then by where it landed; a
        part that could not be reached after being graded next, because an
        ungraded 4 is a question nobody has answered.
        """
        worse = self.of(WORSE)
        if worse:
            return max(worse, key=lambda s: (s.steps, int(s.after or 0)))
        blocked = self.of(BLOCKED)
        if blocked:
            return max(blocked, key=lambda s: int(s.before or 0))
        return None

    @property
    def worst_grade_now(self) -> Optional[int]:
        """The highest grade the latest inspection recorded anywhere."""
        grades = [int(s.after) for s in self.shifts if is_graded(s.after)]
        return max(grades) if grades else None

    @property
    def moved(self) -> bool:
        """Whether anything at all is worth reading about this riser."""
        counts = self.counts
        return any(counts[name] for name in (WORSE, BETTER, BLOCKED, ADDED,
                                             DROPPED, FIRST))

    @property
    def rank(self) -> Tuple:
        """
        Sort key, most urgent first.

        Deterioration outranks everything, by size and then by the grade it
        reached. Parts that could not be reached come next, then parts that
        stopped being recorded: both are joints somebody knows less about
        than they did last year, which is the other half of a gap.
        """
        counts = self.counts
        worst = self.worst
        fell = worst.steps if worst and worst.verdict == WORSE else 0
        landed = int(worst.after) if worst and is_graded(worst.after) else 0
        return (fell, landed, counts[WORSE], counts[BLOCKED], counts[DROPPED],
                self.worst_grade_now or 0, counts[ADDED])

    @property
    def by_component(self) -> List[Tuple[str, List['Shift']]]:
        """
        The parts grouped under the component they belong to, in walking
        order: box end, main tube, pin end.

        A riser is two ends and a body, and that is how an inspector holds
        it in their head. A flat list sorted by severity mixes the three,
        so reading it means sorting the joint back into its parts by eye
        every time -- which is the work this tool exists to save.

        Every part is here, unchanged ones included. Grouped this way the
        panel stops being a list of changes and becomes the joint itself,
        then and now, with the changes standing out of it.
        """
        held: Dict[str, List[Shift]] = {}
        for shift in self.shifts:
            held.setdefault(shift.component, []).append(shift)
        out = []
        for name in sorted(held, key=component_key):
            # Within a component, the parts that moved come first; the rest
            # keep a stable alphabetical order so a joint looks the same
            # every time it is opened.
            parts = sorted(held[name], key=lambda s: (
                VERDICT_ORDER.index(s.verdict)
                if s.verdict in VERDICT_ORDER else 99, -s.steps, s.part))
            out.append((name, parts))
        return out

    @property
    def headline(self) -> str:
        """One sentence, the first thing read about this riser."""
        counts = self.counts
        worse, worst = counts[WORSE], self.worst
        if worse and worst is not None:
            said = f'{worst.part} {worst.before} to {worst.after}'
            if worse > 1:
                said += f', and {_plural(worse - 1, "other part")} worsened'
            return said
        if counts[BLOCKED]:
            return ('Nothing worsened, but '
                    f'{_plural(counts[BLOCKED], "part")} could not be reached')
        if counts[DROPPED]:
            return ('Nothing worsened; '
                    f'{_plural(counts[DROPPED], "part")} no longer recorded')
        if counts[BETTER]:
            return (f'{_plural(counts[BETTER], "part")} improved, '
                    'nothing worsened')
        if counts[ADDED] or counts[FIRST]:
            return 'Nothing worsened; parts recorded that were not before'
        return 'Nothing changed'


@dataclass(frozen=True)
class Lone:
    """
    A riser with nothing to compare against.

    Reported rather than dropped. A joint inspected once is not a joint in
    good condition, and a report that silently omits it reads as though the
    whole site were covered.
    """

    riser_id: str
    joint: str
    serial: str
    site: str
    only: Optional[Seen] = None

    @property
    def why(self) -> str:
        return 'one inspection only' if self.only else 'no usable inspection'


def _riser_of(row: Dict) -> Dict:
    return (row.get('riser') or {}) if isinstance(row, dict) else {}


def _when_of(row: Dict) -> Optional[datetime]:
    raw = row.get('dateCreated') or row.get('date')
    if raw in (None, ''):
        return None
    try:
        if isinstance(raw, (int, float)):
            return datetime.fromtimestamp(raw)
        return datetime.fromisoformat(str(raw).replace('Z', '+00:00'))
    except (ValueError, OSError, OverflowError):
        return None


def _named(value) -> str:
    if isinstance(value, dict):
        return str(value.get('name') or '').strip()
    return str(value or '').strip()


def _seen_of(row: Dict) -> Seen:
    return Seen(
        id=str(row.get('id') or ''),
        when=_when_of(row),
        kind=_named(row.get('type')),
        status=_named(row.get('status')),
        by=str(row.get('createdBy') or '').strip(),
    )


@dataclass(frozen=True)
class Pairing:
    """Which risers can be compared, and which cannot."""

    pairs: List[Tuple[Dict, Seen, Seen]] = field(default_factory=list)
    lone: List[Lone] = field(default_factory=list)

    @property
    def comparable(self) -> int:
        return len(self.pairs)


def _joint_key(riser: Dict):
    """Joint numbers sort as people read them: AMS-9 before AMS-106."""
    text = str(riser.get('jointNumber') or '').strip()
    head = ''.join(c for c in text if not c.isdigit()).strip('-. ')
    tail = ''.join(c for c in text if c.isdigit())
    return (head.upper(), int(tail) if tail else 0, text)


def pair_up(rows: Sequence[Dict], confirmed_only: bool = True) -> Pairing:
    """
    Group a site's inspections by riser and take the newest two of each.

    Rejected inspections are never used: a rejected record is a finding
    somebody threw out, and comparing against one reports damage that was
    decided not to be there. Drafts and pending records are excluded by
    default for a softer version of the same reason -- nobody has signed for
    them yet -- but they can be asked for, because on a rig mid-campaign the
    newest real information is often still pending.
    """
    by_riser: Dict[str, List[Dict]] = {}
    facts: Dict[str, Dict] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        status = row.get('status') or {}
        code = status.get('id') if isinstance(status, dict) else None
        if code == REJECTED:
            continue
        if confirmed_only and code != CONFIRMED:
            continue
        riser = _riser_of(row)
        rid = str(riser.get('id') or '')
        if not rid:
            continue
        by_riser.setdefault(rid, []).append(row)
        facts.setdefault(rid, riser)

    pairs, lone = [], []
    for rid, found in by_riser.items():
        # Newest first. An undated record sorts oldest rather than newest:
        # it is the one that cannot be shown to be the latest.
        found.sort(key=lambda r: (_when_of(r) or datetime.min), reverse=True)
        riser = facts[rid]
        if len(found) >= 2:
            pairs.append((riser, _seen_of(found[0]), _seen_of(found[1])))
        else:
            lone.append(Lone(
                riser_id=rid,
                joint=str(riser.get('jointNumber') or '').strip(),
                serial=str(riser.get('serialNumber')
                           or riser.get('serialnumber') or '').strip(),
                site=_named(riser.get('site')),
                only=_seen_of(found[0]) if found else None))

    pairs.sort(key=lambda p: _joint_key(p[0]))
    lone.sort(key=lambda one: one.joint or one.serial)
    return Pairing(pairs, lone)


def compare(riser: Dict, latest: Seen, previous: Seen,
            latest_detail: Optional[Dict],
            previous_detail: Optional[Dict]) -> Gap:
    """
    One riser's two inspections, read whole and put side by side.

    The details are Merit's `getInspection` envelopes; `Inspection.from_merit`
    already knows the three ways Merit wraps them.
    """
    now = Inspection.from_merit(latest_detail) if latest_detail else None
    then = Inspection.from_merit(previous_detail) if previous_detail else None
    here, there = _parts(now), _parts(then)

    shifts = []
    for where in sorted(set(here) | set(there)):
        after = here.get(where)
        before = there.get(where)
        after_grade = (after.condition.grade
                       if after is not None and after.was_graded else None)
        before_grade = (before.condition.grade
                        if before is not None and before.was_graded else None)
        # Shown the way the newest inspection spells it, since that is the
        # spelling somebody comparing against Merit will be looking at.
        named = after if after is not None else before
        shifts.append(Shift(
            component=named.component, part=named.name,
            before=before_grade, after=after_grade,
            verdict=verdict_of(before_grade, after_grade),
            notes=(after.notes if after is not None else ''),
            notes_before=(before.notes if before is not None else '')))

    # Loudest first within a riser, so the detail sheet and the panel read
    # the same way round as the list of risers does.
    shifts.sort(key=lambda s: (VERDICT_ORDER.index(s.verdict)
                               if s.verdict in VERDICT_ORDER else 99,
                               -s.steps, s.component, s.part))
    return Gap(
        riser_id=str(riser.get('id') or ''),
        joint=str(riser.get('jointNumber') or '').strip(),
        serial=str(riser.get('serialNumber')
                   or riser.get('serialnumber') or '').strip(),
        site=_named(riser.get('site')),
        latest=latest, previous=previous, shifts=shifts)


def summary(gaps: Sequence[Gap]) -> Dict[str, int]:
    """The figures for a whole run, for the panel and the workbook's head."""
    out = {name: 0 for name in VERDICT_ORDER}
    out['risers'] = len(gaps)
    out['worsened'] = 0
    out['unchanged'] = 0
    out['not_like_for_like'] = 0
    for gap in gaps:
        counts = gap.counts
        for name in VERDICT_ORDER:
            out[name] += counts[name]
        if counts[WORSE]:
            out['worsened'] += 1
        if not gap.moved:
            out['unchanged'] += 1
        if not gap.like_for_like:
            out['not_like_for_like'] += 1
    return out
