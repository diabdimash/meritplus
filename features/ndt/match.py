"""
Which joint on the rig each pile of files actually belongs to.

This is where the old approach is deliberately abandoned. It corrected joint
ids with hardcoded rules -- DSS3 became DDS3, always -- which works until
somebody has a rig really called DSS, and cannot ever tell you which it was.
The rule was a guess written down.

Merit knows every joint on the rig. So the joint number is matched against
that roster, and the rest of the id is treated as what it is: context typed by
hand, useful for telling two rigs apart and worth nothing as an identifier. A
file saying DSS3-005 and a file saying DDS3-005 both land on joint 005 because
joint 005 exists and there is no joint DSS3; no rule required, and the answer
carries its evidence.

Three outcomes, and the difference between them is the point:

    matched      one joint on the rig has this number
    ambiguous    more than one does, so a person chooses
    unplaced     none does, and the files are shown rather than filed

Nothing is guessed at when the evidence is thin. An unplaced joint is a
question for somebody who knows the campaign, not a thing to resolve by
picking the nearest string.
"""

import re
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional

from domain.model import Riser as DomainRiser
from features.ndt.gather import Joint

#: Punctuation and spacing differ between how Merit stores a number and how an
#: inspector types it. Compared without either, they agree.
_LOOSE = re.compile(r'[^0-9A-Z]')


def loose(text) -> str:
    """A number with everything that is not part of it taken out."""
    return _LOOSE.sub('', str(text or '').upper())


def _digits(text) -> str:
    """Just the digits, with leading zeros dropped: 005, 0005 and 5 agree."""
    found = re.sub(r'\D', '', str(text or ''))
    return found.lstrip('0') or ('0' if found else '')


def _endings(joint_id: str):
    """Every ending of a joint id, longest first. Used in the failure note."""
    parts = [p for p in str(joint_id or '').split('-') if p]
    for at in range(len(parts)):
        yield '-'.join(parts[at:])


def _runs(joint_id: str):
    """
    Every run of neighbouring pieces in a joint id, longest first.

    Merit's number is somewhere inside what the campaign wrote, and which end
    the rest of it is on varies. A date goes in front -- 01022026-AMS-053 --
    and the scanner's settings go on the back:

        AMS-008-6MM-TRANS-SPEED-250

    That is joint AMS-008 with the transducer size, the speed and the gain
    written after it. Trying only endings finds 250 and 6MM-TRANS-SPEED-250
    and never AMS-008, so the file lands on no joint at all, which is what the
    page was showing.

    Longest first, so the most specific run Merit knows wins and a two-piece
    run is only reached once nothing longer has matched.
    """
    parts = [p for p in str(joint_id or '').split('-') if p]
    seen = set()
    for size in range(len(parts), 0, -1):
        for at in range(len(parts) - size + 1):
            run = '-'.join(parts[at:at + size])
            if run not in seen:
                seen.add(run)
                yield run


#: How many leading characters two joint labels must share before one is
#: preferred over another. Two, which is what tells AMA from LGS while still
#: forgiving AMA for AMS.
SAME_FAMILY = 2


def _shared_start(a: str, b: str) -> int:
    """How many leading characters two labels have in common."""
    at = 0
    while at < len(a) and at < len(b) and a[at] == b[at]:
        at += 1
    return at


def _closest(joint_id: str, found: List['Riser']):
    """
    The one of these the file most likely meant, or None if it is a toss-up.

    Reached only when the digits alone matched several joints, which happens
    because a prefix was mistyped: AMA-026 in the files, and the rig holding
    both AMS-026 and LGS-026. Those are not equally good answers. AMA and AMS
    agree for two characters and AMA and LGS agree for none, so one of them is
    a mistyped letter and the other is a different joint entirely.

    Scored against every run of the id, so a date or a project code written in
    front does not hide the part that resembles the joint. If nothing shares a
    beginning, or two share the same amount of it, this returns None and the
    page asks rather than picks.
    """
    runs = [loose(r) for r in _runs(joint_id)]
    best, score = [], 0
    for riser in found:
        theirs = loose(riser.number)
        mine = max((_shared_start(r, theirs) for r in runs), default=0)
        if mine > score:
            best, score = [riser], mine
        elif mine == score:
            best.append(riser)
    if score >= SAME_FAMILY and len(best) == 1:
        return best[0], score
    return None, score


def _numberish(text) -> bool:
    """
    Whether this is a joint number at all, rather than a word with a digit in.

    Asked of the file's side only, and it is the difference between a helpful
    match and a wrong one. MID2 reduced to digits is 2, which matched a joint
    whose serial ended 0002 and filed a scan against a joint it had nothing to
    do with. A number with punctuation in it is still a number; a word is not.
    """
    return bool(re.fullmatch(r'[0-9][0-9\-_ ]*', str(text or '').strip()))


@dataclass
class Riser:
    """
    One joint on a rig, as the matching sees it.

    Kept beside domain.Riser rather than replaced by it because it is the
    matching's own vocabulary -- a `number` to compare filenames against,
    mutable and compared by value as the roster index needs -- and the page,
    the grid and the workbook all hold it. What it does not do any more is
    read Merit: `from_row` asks the domain, which knows the row's spellings.
    """

    id: str
    number: str
    serial: str
    #: Which rig it is on. Only worth showing once more than one was chosen,
    #: but always carried, because a joint number is only unique within a rig
    #: and the answer "joint 026" is incomplete without it.
    rig: str = ''

    @classmethod
    def from_row(cls, row: Dict) -> 'Riser':
        held = DomainRiser.from_merit(row) or DomainRiser(id='')
        return cls(id=held.id, number=held.joint_number,
                   serial=held.serial_number, rig=held.site_name)


@dataclass
class Match:
    """One gathered joint, and what it turned out to be on the rig."""

    joint: Joint
    riser: Optional[Riser] = None
    #: Every riser that could be meant, when more than one could.
    candidates: List[Riser] = field(default_factory=list)
    #: How it was matched, or why it was not.
    how: str = ''

    @property
    def placed(self) -> bool:
        return self.riser is not None

    @property
    def ambiguous(self) -> bool:
        return self.riser is None and len(self.candidates) > 1

    @property
    def state(self) -> str:
        if self.placed:
            return 'matched'
        return 'ambiguous' if self.ambiguous else 'unplaced'


def _index(risers: Iterable[Riser]) -> Dict[str, List[Riser]]:
    """
    The roster, keyed every way a filename might refer to a joint.

    One riser appears under several keys -- its number, its number without
    leading zeros, its serial, and the tail of its serial -- because which of
    those an inspector typed is not knowable in advance.
    """
    by: Dict[str, List[Riser]] = {}

    def put(key: str, riser: Riser):
        if key:
            here = by.setdefault(key, [])
            if riser not in here:
                here.append(riser)

    for riser in risers:
        put(loose(riser.number), riser)
        put(_digits(riser.number), riser)
        put(loose(riser.serial), riser)
        # Split the serial as written. loose() has already taken the dashes
        # out, so splitting its result on a dash returns the whole string and
        # the tail rule silently never fires.
        tail = riser.serial.rsplit('-', 1)[-1]
        put(loose(tail), riser)
        put(_digits(tail), riser)
    return by


def resolve(joints: Iterable[Joint], rows: Iterable[Dict],
            edits=None) -> List[Match]:
    """
    Place every gathered joint on the rig, or say why it could not be placed.

    The joint number is tried first as written and then as a bare number, so
    005 finds joint 5 and joint 0005. The full id is tried too, for a campaign
    that names files by serial rather than by joint number.

    A joint somebody has chosen by hand skips all of that. Those are the two
    cases the roster cannot settle on its own -- two joints sharing a number,
    or a joint the roster does not have -- and a person who knows the campaign
    is better evidence than another rule.
    """
    risers = [Riser.from_row(r) for r in rows]
    by = _index(risers)
    # Keyed only by risers that have an id. A row Merit returned without one
    # would otherwise sit under the empty string, and the lookup below would
    # find it for every joint nobody had chosen a riser for.
    picked = {r.id: r for r in risers if r.id}
    chosen = dict(getattr(edits, 'riser', None) or {})
    out = []

    for joint in joints:
        asked = chosen.get(joint.id)
        want = picked.get(asked) if asked else None
        if want is not None:
            out.append(Match(joint=joint, riser=want, how='chosen by hand'))
            continue
        # Every ending of the id, longest first, then the bare digits.
        #
        # A joint id carries a prefix nobody agreed on -- a date, a project
        # code, the folder it was found in -- and Merit's own number is the
        # end of it: 01022026-AMS-053 is Merit's AMS-053. Taking only the last
        # piece gives 053, which matches nothing Merit holds, so it used to
        # fall through to the digits and match any joint whose number came to
        # 53. That is the two joints share this joint number on the page, and
        # under it a scan filed against whichever joint happened to answer.
        #
        # Longest first, so the most specific ending that Merit knows wins.
        tries = [(loose(run), 'joint number') for run in _runs(joint.id)]
        if _numberish(joint.number):
            tries.append((_digits(joint.number),
                          'joint number, leading zeros aside'))
        placed = None
        for key, how in tries:
            found = by.get(key) or []
            if len(found) == 1:
                placed = Match(joint=joint, riser=found[0], how=how)
                break
            if len(found) > 1:
                # Several joints answer to the same digits. Before giving up,
                # see whether one of them starts the way this file does.
                near, shared = _closest(joint.id, found)
                if near is not None:
                    placed = Match(joint=joint, riser=near,
                                   how=f'joint number, and the first {shared} '
                                       f'characters agree')
                    break
                # Two different reasons to give up, and they send somebody
                # to look at different things. Nothing resembles this file, or
                # several things resemble it equally.
                why = ('several of them start the way this one does'
                       if shared >= SAME_FAMILY else
                       'none of them starts the way this one does')
                where = {c.rig for c in found if c.rig}
                across = (f' across {len(where)} rigs' if len(where) > 1
                          else '')
                placed = Match(joint=joint, candidates=list(found),
                               how=f'{len(found)} joints{across} share this '
                                   f'{how.split(",")[0]}, and {why}')
                break
        # Say what was looked for, not just the last piece of it. "No joint
        # numbered 091" is puzzling when the joint on the rig is AMS-091 and
        # the id read was 01022026-AMS-091.
        looked = ' or '.join(list(_endings(joint.id))[:3]) or joint.id
        out.append(placed or Match(
            joint=joint,
            how=f'no joint on this rig answers to {looked}'))
    return out


def merge(matches: List[Match]) -> List[Match]:
    """
    Fold together the piles that turned out to be the same joint.

    This is the payoff of matching against the roster rather than correcting
    names. Two piles reaching the same riser are the same joint by the only
    authority that can say so, and left apart they are worse than untidy: a
    joint whose files were typed two ways shows up twice, each half looking
    incomplete, and somebody is sent offshore to rescan a joint that was
    finished.

    Order is kept. The first pile seen takes in the others, so the id shown is
    the one most of the files agreed on rather than whichever sorted first.
    """
    out: List[Match] = []
    held: Dict[str, Match] = {}
    for found in matches:
        if not found.placed:
            out.append(found)
            continue
        already = held.get(found.riser.id)
        if already is None:
            held[found.riser.id] = found
            out.append(found)
            continue
        already.joint.absorb(found.joint)
        # Said whether or not the two were matched the same way. That a joint's
        # files were typed two ways is worth knowing at the source, and it is
        # the one thing a merge hides if it goes unmentioned.
        if 'another way' not in already.how:
            already.how = f'{already.how}, and files typed another way'
    return out


def summary(matches: List[Match]) -> str:
    """What the matching came to, in one line."""
    placed = sum(m.placed for m in matches)
    unsure = sum(m.ambiguous for m in matches)
    lost = len(matches) - placed - unsure
    parts = [f'{placed} matched']
    if unsure:
        parts.append(f'{unsure} need a choice')
    if lost:
        parts.append(f'{lost} not on this rig')
    return ' · '.join(parts)
