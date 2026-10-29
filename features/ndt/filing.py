"""
Putting a joint's scans onto its inspection in Merit.

Everything up to here reads. This is the half that writes, and it writes to
the customer's asset system, so the shape of it is set by that: nothing is
sent that was not asked for, nothing is guessed, and every step says what it
did rather than reporting the whole thing as done.

Merit takes three calls per joint, in this order and no other:

    inspectionFiles         one per file. Gives back the name Merit stored it
                            under, which is the only thing that links the
                            record to the bytes.
    saveInspection          the whole inspection, with the attachments added.
                            Saving puts it into DRAFT whatever it was.
    changeInspectionStatus  twice: DRAFT to PENDING, then PENDING to
                            CONFIRMED. Merit will not take a draft straight
                            to confirmed.

Why the whole inspection goes back up: saveInspection takes a record, not a
patch. Anything left out of what is sent is left out of the inspection. So
the payload here is the one Merit gave us with the attachments added to it
and nothing else touched, and it is built by mutating a copy rather than by
assembling a new one from the fields we happen to know about. A field this
module has never heard of has to survive a round trip through it. That half
lives in payload.py, the one place this feature handles Merit's shape; what
is read here -- which inspections are on offer, what they already hold -- is
read through domain.model like everywhere else.

Where the files go: all of them onto the main tube's NDT sub-component. The
girth welds could be split across box, main tube and pin by where they were
taken, and the tubes could not be split at all because nothing in a tube scan
says which end it belongs to. One place for the lot is what the crew asked
for, and it is the one rule that cannot put a file somewhere it does not
belong.

Only ad hoc and major inspections take NDT files. An annual is never offered.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional, Tuple

from domain.model import Inspection, SubComponent
from features.ndt import gather
# The write half, re-exported so callers keep asking this module for it.
from features.ndt.payload import (  # noqa: F401
    COMPONENT, NDT, attachment, with_attachments, without_attachments)

#: Merit's own numbering. Repeated from the catalog rather than imported so
#: that this module can be read on its own, and pinned by a test against the
#: catalog so the two cannot drift.
MAJOR, ANNUAL, ADHOC = 1, 2, 3
DRAFT, PENDING, CONFIRMED = 1, 2, 3

#: The kinds of inspection a scan can be filed against.
TAKES_FILES = (MAJOR, ADHOC)

#: Statuses by name, for saying which one Merit left a record at.
NAMES = {1: 'a draft', 2: 'waiting to be confirmed', 3: 'confirmed',
         4: 'rejected'}


@dataclass
class Candidate:
    """One inspection a joint's scans could go on."""

    id: str
    kind: int
    status: str
    when: Optional[datetime] = None
    riser_id: str = ''
    #: How many NDT files it already holds, across every component.
    already: int = 0
    #: How many are in the place this tool writes to: the main tube's NDT.
    #: Kept apart from the total because it is the one that matters. Files
    #: under the box or pin ends were put there by somebody else and are not
    #: about to be joined; files here mean this joint has been filed before,
    #: and adding to it silently is how an inspection ends up holding two
    #: campaigns with nothing saying which scan came from which.
    already_here: int = 0

    @property
    def kind_name(self) -> str:
        return {MAJOR: 'Major', ANNUAL: 'Annual', ADHOC: 'Ad hoc'}.get(
            self.kind, 'Unknown')

    @property
    def takes_files(self) -> bool:
        return self.kind in TAKES_FILES


@dataclass
class Ready:
    """A joint, the inspection chosen for it, and the files to go up."""

    joint_id: str
    inspection_id: str
    #: (path, name to store it under). The path is the file's identity in the
    #: drop; the name is what Merit shows a person afterwards.
    files: List[Tuple[str, str]] = field(default_factory=list)
    #: The names left out because the inspection already holds them. Kept
    #: so the row can say "1 to send" over a joint of nine, and why.
    skipped: List[str] = field(default_factory=list)

    @property
    def count(self) -> int:
        return len(self.files)


@dataclass
class Step:
    """One thing that was done to Merit, and how it went."""

    what: str
    ok: bool
    said: str = ''


@dataclass
class Outcome:
    """What happened to one joint, step by step."""

    joint_id: str
    inspection_id: str
    steps: List[Step] = field(default_factory=list)
    stored: List[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return bool(self.steps) and all(s.ok for s in self.steps)

    @property
    def failed_at(self) -> Optional[Step]:
        return next((s for s in self.steps if not s.ok), None)


def candidates(rows: List[Dict], riser_id: str = '') -> List[Candidate]:
    """
    The inspections on offer, newest first, filtered to the ones that can
    take files.

    An annual inspection is dropped rather than shown greyed out. A choice
    that cannot be chosen is a choice somebody spends time reading.
    """
    out = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        one = _candidate(row)
        if one is None or not one.takes_files:
            continue
        if riser_id and one.riser_id and one.riser_id != riser_id:
            continue
        out.append(one)
    out.sort(key=lambda c: (c.when or datetime.min), reverse=True)
    return out


def _candidate(row: Dict) -> Optional[Candidate]:
    held = _read(row)
    if not held.id or held.type_code is None:
        return None
    return Candidate(id=held.id, kind=held.type_code, status=held.status,
                     when=held.date,
                     riser_id=held.riser.id if held.riser else '',
                     already=_count(held), already_here=_count_here(held))


def _read(inspection: Dict) -> Inspection:
    """
    An inspection, search row or detail, as the domain reads it.

    Whichever envelope Merit used, and whichever key it put a grade under,
    is the domain's to know; this module asks which parts are NDT parts.
    """
    return Inspection.from_merit(inspection if isinstance(inspection, dict)
                                 else {})


def _ndt_parts(held: Inspection) -> List[SubComponent]:
    """Every NDT sub-component on the record, under whichever component."""
    return [part for part in held.sub_components if part.key == NDT]


def _here(held: Inspection) -> Optional[SubComponent]:
    """The main tube's NDT, which is the one place this tool writes to."""
    return next((part for part in _ndt_parts(held)
                 if part.component_key == COMPONENT), None)


def _count(held: Inspection) -> int:
    return sum(len(part.attachments) for part in _ndt_parts(held))


def _count_here(held: Inspection) -> int:
    part = _here(held)
    return len(part.attachments) if part else 0


def _files_here(held: Inspection) -> List[Dict]:
    part = _here(held)
    return [a for a in part.attachments if isinstance(a, dict)] \
        if part else []


def count_attachments(inspection: Dict) -> int:
    """How many NDT files an inspection already holds, across every component."""
    return _count(_read(inspection))


def count_here(inspection: Dict) -> int:
    """
    How many files are already in the place this tool writes to.

    The main tube's NDT and nowhere else. The total across all three
    components answers a different question: a scan under the box end was put
    there by somebody working differently and is not about to be joined.
    """
    return _count_here(_read(inspection))


def names_here(inspection: Dict) -> List[str]:
    """
    What is already in there, by the name it was filed under.

    Names rather than a count, because "three files already" is a warning and
    "AMS-001-MW.scn already" is an answer: it says at a glance whether this
    is the same campaign going up twice or a different one being joined.
    """
    return [str(a.get('originalFilename') or a.get('generatedFilename') or '')
            for a in _files_here(_read(inspection))]


def to_file(joint: gather.Joint, inspection_id: str,
            extras: Optional[List[str]] = None,
            held: Optional[List[str]] = None) -> Ready:
    """
    Every file a joint holds, in the order somebody would read them.

    The tubes in their own order and then the welds, rather than whatever
    order the folder happened to be in, so two joints filed a minute apart
    read the same way in Merit.

    Spares go up too. A second scan of the same tube is evidence, and leaving
    it behind because the first one exists is the tool deciding which of two
    readings a person gets to see.

    Less what is already there. `held` is what the inspection's NDT section
    holds, by original filename; a file with the same name is left out and
    said so in `skipped`. Merit files a second upload under a second stored
    name, so sending a joint twice used to put every file on the inspection
    twice -- and it is also what makes a forgotten girth weld report
    addable on its own: file the joint again and only the report goes up.
    """
    paths: List[str] = []
    for what in gather.OWED:
        piece = joint.pieces.get(what)
        if piece is None:
            continue
        for one in (piece.scan, piece.data, *piece.spares):
            if one and one not in paths:
                paths.append(one)
    for weld in joint.welds:
        for one in (weld.scan, weld.data, *weld.spares):
            if one and one not in paths:
                paths.append(one)
    # The campaign's girth weld report, on every joint that has a weld. It
    # is one file for the whole campaign and evidence for every weld in it,
    # so a joint's welds are not fully evidenced without it. Only where there
    # is a weld: a joint with none has nothing for it to be about.
    if extras and joint.welds:
        for one in extras:
            if one and one not in paths:
                paths.append(one)
    known = {_leaf(n).lower() for n in (held or []) if n}
    files: List[Tuple[str, str]] = []
    skipped: List[str] = []
    for path in paths:
        name = _leaf(path)
        if name.lower() in known:
            skipped.append(name)
        else:
            files.append((path, name))
    return Ready(joint_id=joint.id, inspection_id=inspection_id,
                 files=files, skipped=skipped)


def _leaf(path: str) -> str:
    return str(path or '').replace(chr(92), '/').rpartition('/')[2]


def would_go(inspection: Dict,
             stored: Optional[List[str]] = None) -> List[Dict]:
    """
    Which attachments a removal would take off, by name.

    Worked out before anything is sent, so the screen can show exactly what
    is about to be lost. A count is not enough for this: taking a file off
    somebody's inspection is not undone by pressing something else.

    Read through the domain, from the same place payload.without_attachments
    takes them off: the main tube's NDT and nowhere else.
    """
    have = _files_here(_read(inspection))
    if stored is None:
        return have
    going = set(stored)
    return [a for a in have if a.get('generatedFilename') in going]
