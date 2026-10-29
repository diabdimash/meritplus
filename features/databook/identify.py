"""
Working out which joint a data book belongs to.

Data books arrive from whoever compiled them. The filename may be
``SN-11053607-001-76192 Data Book.pdf`` or ``Scan_0042.pdf`` or
``Voyager riser rev C FINAL(2).pdf``, and the pages inside follow no layout
this app has any say over. Reading a filename with a pattern only ever worked
for names that already looked the way this app expected, which is the one case
that did not need help.

So the question is turned around. Once a site is chosen Merit will say every
riser on it -- a few hundred serial numbers and joint numbers, and nothing else
counts as an answer. Rather than asking what shape a filename is, this asks
which of those known identifiers the file mentions: first in its name, and
failing that in the first pages of the document itself.

That holds however the file is named, because it never depends on the naming.
It also gives a reason for every answer -- which identifier matched, and where
it was found -- since a joint picked out of a document nobody has read needs to
be checkable before three hundred of them are filed against a customer's rig.

Nothing is guessed. A file that names two different joints is refused as
ambiguous rather than assigned to the first, because a data book filed against
the wrong riser is silent and permanent.
"""

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence

from core.documents import pages_of
from domain.model import Riser
from domain.serials import strip_dashes

#: How many pages to read before giving up on a document. Whose data book it is
#: appears on the cover; reading two hundred pages of inspection records to find
#: that out again would make a run of fifty files take minutes for nothing.
PAGES_TO_READ = 5

#: An identifier this long can be looked for anywhere in a name, because a run
#: of six characters matching a known serial is not a coincidence. Shorter ones
#: -- joint numbers like A-1 -- have to stand as their own word, or "A1" would
#: match inside "DATA1" and every file on the site would match the same joint.
SAFE_TO_FIND_ANYWHERE = 6

#: Whatever punctuation a short identifier is written with. "A-1" turns up as
#: A-1, A 1, A_1 and A1, and all four are the same joint.
_GAP = r'[^A-Za-z0-9]*'

#: Cache of the pattern built for each short identifier.
_bounded_cache: Dict[str, 're.Pattern'] = {}


def _bounded(key: str) -> 're.Pattern':
    """
    A short identifier, matched only where it stands on its own.

    Built from the identifier's characters with any punctuation allowed between
    them and none of it either side, so "A-1" matches A-1, A 1 and A1 and does
    not match inside DATA1 or A12. Splitting the text into words instead looked
    right and could not work: the split breaks "A-1" into "A" and "1" before
    there is anything left to compare.
    """
    if key not in _bounded_cache:
        body = _GAP.join(re.escape(character) for character in key)
        _bounded_cache[key] = re.compile(
            rf'(?<![A-Za-z0-9]){body}(?![A-Za-z0-9])', re.IGNORECASE)
    return _bounded_cache[key]


@dataclass(frozen=True)
class Joint:
    """A riser on the chosen site, by the two names it can be recognised from."""
    riser_id: str
    serial: str
    joint_number: str

    @property
    def label(self) -> str:
        return self.joint_number or self.serial or self.riser_id


@dataclass
class Match:
    """What a file was matched to, and on what evidence."""
    joint: Optional[Joint] = None
    #: The text that matched, as Merit holds it.
    identifier: str = ''
    #: Where it was found, in words: "the filename", "page 2".
    where: str = ''
    #: Other joints the file also names. Non-empty means it was not accepted.
    others: List[Joint] = field(default_factory=list)

    @property
    def state(self) -> str:
        if self.others:
            return 'ambiguous'
        return 'matched' if self.joint else 'unidentified'

    @property
    def why(self) -> str:
        """A sentence a person can check the answer against."""
        if self.state == 'matched':
            return f'{self.identifier} in {self.where}'
        if self.state == 'ambiguous':
            named = ', '.join(sorted({j.label for j in [self.joint] + self.others
                                      if j}))
            return f'names more than one joint ({named})'
        return 'no joint on this site is named in the file'


def joints_from(risers: Sequence[Dict]) -> List[Joint]:
    """Merit's risers, as things a file can be recognised as being about."""
    found = []
    for row in risers or ():
        # The domain's reading of a riser row; whichever spelling of the
        # serial this endpoint used is domain.Riser's to know.
        riser = Riser.from_merit(row)
        if riser is None or not riser.id:
            continue
        found.append(Joint(riser_id=riser.id, serial=riser.serial_number,
                           joint_number=riser.joint_number))
    return found


def _keys(joints: Sequence[Joint]):
    """
    Every identifier worth looking for, longest first.

    Longest first so a file naming both ``11053607-001`` and
    ``11053607-001-76192`` is read as the longer one, which is the more
    specific joint rather than whichever happened to be checked first.
    """
    keys = []
    for joint in joints:
        for raw in (joint.serial, joint.joint_number):
            squashed = strip_dashes(raw).casefold()
            if squashed:
                keys.append((squashed, raw, joint))
    keys.sort(key=lambda item: len(item[0]), reverse=True)
    return keys


def _mentions(text: str, keys) -> List[tuple]:
    """
    Which identifiers a piece of text names, as (identifier, joint) pairs.

    Long ones are looked for anywhere, because a run of six or more characters
    matching a known serial is not chance. Short ones have to be a word of their
    own: "A1" inside "DATA1" is not a joint number, and treating it as one would
    match every file on the site to the same riser.
    """
    text = str(text or '')
    squashed = strip_dashes(text).casefold()

    found, seen = [], set()
    for key, raw, joint in keys:
        if joint.riser_id in seen:
            continue
        hit = (key in squashed if len(key) >= SAFE_TO_FIND_ANYWHERE
               else bool(_bounded(key).search(text)))
        if hit:
            seen.add(joint.riser_id)
            found.append((raw, joint))
    return found


def _decide(found: List[tuple], where: str) -> Optional[Match]:
    """One mention is an answer. Several is a question, and is asked."""
    if not found:
        return None
    identifier, joint = found[0]
    return Match(joint=joint, identifier=identifier, where=where,
                 others=[other for _raw, other in found[1:]])


def identify(filename: str, joints: Sequence[Joint], path=None,
             read_inside: bool = True) -> Match:
    """
    Which joint this file is about.

    The filename first, because it costs nothing and is usually right. Then the
    first pages of the document, which is what makes a file called Scan_0042
    identifiable at all. The page is reported so the answer can be checked.
    """
    keys = _keys(joints)
    if not keys:
        return Match()

    decided = _decide(_mentions(filename or '', keys), 'the filename')
    if decided:
        return decided

    if not (read_inside and path and Path(path).exists()):
        return Match()

    for number, text in enumerate(pages_of(path, PAGES_TO_READ), start=1):
        decided = _decide(_mentions(text, keys), f'page {number}')
        if decided:
            return decided
    return Match()


def duplicates(matches: Dict[str, Match]) -> Dict[str, List[str]]:
    """
    Joints that more than one file claims, by riser id.

    Two data books for one joint is not necessarily wrong -- a revision, a
    second volume -- but filing both without anybody being told which is which
    is, so it is said before anything is sent.
    """
    seen: Dict[str, List[str]] = {}
    for name, match in matches.items():
        if match.state == 'matched' and match.joint:
            seen.setdefault(match.joint.riser_id, []).append(name)
    return {riser: names for riser, names in seen.items() if len(names) > 1}
