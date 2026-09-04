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
module has never heard of has to survive a round trip through it.

Where the files go: all of them onto the main tube's NDT sub-component. The
girth welds could be split across box, main tube and pin by where they were
taken, and the tubes could not be split at all because nothing in a tube scan
says which end it belongs to. One place for the lot is what the crew asked
for, and it is the one rule that cannot put a file somewhere it does not
belong.

Only ad hoc and major inspections take NDT files. An annual is never offered.
"""

import copy
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional, Tuple

from features.ndt import gather

#: The component every scan is filed against, and the sub-component within it.
#: Merit calls the three components box, mainTube and pin; `zndt` is the NDT
#: sub-component each of them carries.
COMPONENT = 'mainTube'
NDT = 'zndt'

#: Each of Merit's three components carries an NDT sub-component of its own.
#: This tool writes to the main tube's; it reads and removes across all three.
#: A CSV somebody filed under the box end through Merit's own screen is still
#: an NDT file on that inspection, and a check that could not see it said
#: "NDT empty" over a section that was not -- and the removal, looking in the
#: same one place, could not offer it at all.
HOMES = {'box': 'box end', 'mainTube': 'main tube', 'pin': 'pin end'}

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
    ident = str(row.get('id') or '')
    if not ident:
        return None
    kind = row.get('type')
    if isinstance(kind, dict):
        kind = kind.get('id')
    try:
        kind = int(kind)
    except (TypeError, ValueError):
        return None
    status = row.get('status')
    status = status.get('name') if isinstance(status, dict) else status
    riser = row.get('riser')
    riser_id = str(riser.get('id') or '') if isinstance(riser, dict) else ''
    return Candidate(id=ident, kind=kind, status=str(status or '').upper(),
                     when=_when(row), riser_id=riser_id,
                     already=count_attachments(row),
                     already_here=count_here(row))


def _when(row: Dict) -> Optional[datetime]:
    for name in ('dateCreated', 'date', 'submittedDate', 'inspectionDate'):
        raw = row.get(name)
        if raw in (None, ''):
            continue
        try:
            if isinstance(raw, (int, float)):
                return datetime.fromtimestamp(raw)
            return datetime.fromisoformat(str(raw).replace('Z', '+00:00'))
        except (ValueError, OSError, OverflowError):
            continue
    return None


def _ndt_of(body: Dict, home: str) -> Optional[Dict]:
    """One component's NDT sub-component, if the record has it."""
    part = (body.get('components') or {}).get(home)
    if not isinstance(part, dict):
        return None
    ndt = (part.get('subComponents') or {}).get(NDT)
    return ndt if isinstance(ndt, dict) else None


def held_in(inspection: Dict) -> List[Tuple[str, Dict]]:
    """
    Every NDT file on the inspection, with which end it is under.

    All three ends, in Merit's order. The end travels with the file because
    it is the one thing a name does not say, and it is the difference
    between "this tool put it there" and "somebody else did".
    """
    body = _body(inspection)
    out: List[Tuple[str, Dict]] = []
    for home in HOMES:
        ndt = _ndt_of(body, home)
        if ndt is None:
            continue
        out.extend((home, a) for a in (ndt.get('attachments') or [])
                   if isinstance(a, dict))
    return out


def said_where(home: str) -> str:
    """The end, as a person would say it."""
    return HOMES.get(home, home)


def count_attachments(inspection: Dict) -> int:
    """How many NDT files an inspection already holds, across all three ends."""
    return len(held_in(inspection))


def count_here(inspection: Dict) -> int:
    """
    How many files are already in the place this tool writes to.

    The main tube's NDT and nowhere else. The total across all three
    components answers a different question: a scan under the box end was put
    there by somebody working differently and is not about to be joined.
    """
    part = (_body(inspection).get('components') or {}).get(COMPONENT)
    if not isinstance(part, dict):
        return 0
    ndt = (part.get('subComponents') or {}).get(NDT)
    if not isinstance(ndt, dict):
        return 0
    return len(ndt.get('attachments') or [])


def names_here(inspection: Dict) -> List[str]:
    """
    What is already in there, by the name it was filed under.

    Names rather than a count, because "three files already" is a warning and
    "AMS-001-MW.scn already" is an answer: it says at a glance whether this
    is the same campaign going up twice or a different one being joined.
    """
    return [_name_of(a) + ('' if home == COMPONENT
                           else f' ({said_where(home)})')
            for home, a in held_in(inspection)]


def _name_of(attachment: Dict) -> str:
    return str(attachment.get('originalFilename')
               or attachment.get('generatedFilename') or '')


def to_file(joint: gather.Joint, inspection_id: str,
            extras: Optional[List[str]] = None) -> Ready:
    """
    Every file a joint holds, in the order somebody would read them.

    The tubes in their own order and then the welds, rather than whatever
    order the folder happened to be in, so two joints filed a minute apart
    read the same way in Merit.

    Spares go up too. A second scan of the same tube is evidence, and leaving
    it behind because the first one exists is the tool deciding which of two
    readings a person gets to see.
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
    return Ready(joint_id=joint.id, inspection_id=inspection_id,
                 files=[(p, _leaf(p)) for p in paths])


def _leaf(path: str) -> str:
    return str(path or '').replace(chr(92), '/').rpartition('/')[2]


def _body(inspection: Dict) -> Dict:
    """
    The inspection itself, out of whichever envelope Merit used.

    getInspection answers `{"data": {"inspection": {...}}}` on some calls and
    `{"inspection": {...}}` on others, and a search row is bare.
    """
    body = inspection if isinstance(inspection, dict) else {}
    if isinstance(body.get('data'), dict):
        body = body['data']
    if isinstance(body.get('inspection'), dict):
        body = body['inspection']
    return body


def with_attachments(inspection: Dict, stored: List[Dict]) -> Dict:
    """
    The inspection Merit gave us, with these files added to it.

    A deep copy, mutated. Not rebuilt: saveInspection takes a record rather
    than a patch, so a field this module has never heard of has to survive a
    round trip through it, and the only way to be sure of that is to keep the
    original and change the one thing.

    Added to what is already there rather than replacing it. An inspection
    that already holds a photograph must not lose it because a scan arrived.

    `filesToSave` is what Merit reads to know which attachments are new; the
    same entries go in both, which is what its own screen sends.
    """
    out = copy.deepcopy(_body(inspection))
    components = out.setdefault('components', {})
    part = components.setdefault(COMPONENT, {})
    part.setdefault('name', 'Main-Tube')
    subs = part.setdefault('subComponents', {})
    ndt = subs.setdefault(NDT, {})
    ndt.setdefault('name', 'NDT')
    ndt.setdefault('notes', '')

    have = ndt.setdefault('attachments', [])
    if not isinstance(have, list):
        have = ndt['attachments'] = []
    # Merit keys an attachment by the name it stored it under, so the same
    # stored name twice is the same file twice. Sending it twice is how an
    # inspection ends up listing one scan four times after four retries.
    known = {a.get('generatedFilename') for a in have if isinstance(a, dict)}
    fresh = [a for a in stored if a.get('generatedFilename') not in known]
    have.extend(fresh)
    ndt['filesToSave'] = list(fresh)

    out['action'] = 'update'
    return out


def without_attachments(inspection: Dict,
                        stored: Optional[List[str]] = None) -> Dict:
    """
    The inspection with NDT files taken off it, by the name Merit stored them
    under.

    `stored` names which to remove. Given none, every file in the NDT section
    goes -- which is a different and much larger thing, and the screen makes
    somebody say which they mean rather than defaulting to the wide one.

    All three ends. This tool writes only to the main tube's NDT, but a
    removal asked for by name reaches wherever that name is, and a clear-out
    means the whole NDT section as a person sees it -- which a CSV filed
    under the box end through Merit's own screen is part of.

    Built the same way as the adding: a deep copy of what Merit gave us with
    one node changed, so nothing else on the record is disturbed by the
    round trip.

    Two things are said, because Merit's own screen says both. The
    attachment comes out of the component's list, which is what stops it
    being shown; and its id goes into `attachmentsToDelete` at the top of the
    record, which is what actually deletes it. Dropping it from the list
    alone leaves the file in Merit -- the inspection stops pointing at it and
    nothing removes it, which is not what anybody pressing "remove" means.
    """
    out = copy.deepcopy(_body(inspection))
    going: List[Dict] = []
    for home in HOMES:
        ndt = _ndt_of(out, home)
        if ndt is None:
            continue
        have = [a for a in (ndt.get('attachments') or [])
                if isinstance(a, dict)]
        if stored is None:
            keep, gone = [], have
        else:
            named = set(stored)
            keep = [a for a in have if a.get('generatedFilename') not in named]
            gone = [a for a in have if a.get('generatedFilename') in named]
        ndt['attachments'] = keep
        # Nothing is being added, and Merit reads this as what is new.
        ndt['filesToSave'] = []
        going.extend(gone)
    _also_delete(out, going)
    return _as_update(out)


def _also_delete(body: Dict, going: List[Dict]) -> None:
    """
    Ask Merit to delete these attachments, by the id it knows them by.

    A list at the top of the record rather than per component: that is where
    Merit's own screen puts it, and it is flat across the whole inspection.
    Anything already on it is kept -- it would be somebody else's deletion
    read off the record we were handed, and dropping it would quietly undo
    their work.

    An attachment with no id cannot be asked for. It still comes out of the
    component's list, so it stops being shown, and the caller is not told a
    file was deleted when only the pointer to it was.
    """
    asked = [a for a in (body.get('attachmentsToDelete') or [])
             if isinstance(a, str)]
    for one in going:
        ident = one.get('id')
        if isinstance(ident, str) and ident and ident not in asked:
            asked.append(ident)
    if asked:
        body['attachmentsToDelete'] = asked


def _as_update(body: Dict) -> Dict:
    body['action'] = 'update'
    return body


def would_go(inspection: Dict,
             stored: Optional[List[str]] = None) -> List[Tuple[str, Dict]]:
    """
    Which attachments a removal would take off, by name, and from which end.

    Worked out before anything is sent, so the screen can show exactly what
    is about to be lost. A count is not enough for this: taking a file off
    somebody's inspection is not undone by pressing something else.
    """
    have = held_in(inspection)
    if stored is None:
        return have
    going = set(stored)
    return [(home, a) for home, a in have
            if a.get('generatedFilename') in going]


def attachment(original: str, generated: str, size: int) -> Dict:
    """One attachment, in the shape Merit's own screen sends."""
    return {
        'originalFilename': original,
        'generatedFilename': generated,
        'generatedThumbnailFilename': None,
        'sizeInBytes': int(size or 0),
    }
