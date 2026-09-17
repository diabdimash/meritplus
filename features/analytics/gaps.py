"""
What paperwork is missing.

A count of how many documents exist answers nothing. Nobody wants to know that
there are 412 certificates on file; they want to know which joint has none.

That question needs both halves and this app is the only thing holding both:
Merit's riser rows say which joints exist, the library says which documents
were filed, and Merit's own dashboard never puts the two together.

The join is by name, and that is a real limit rather than a detail. A library
row carries a title, a filename, a type and some certificate fields. It carries
no riser id, no serial and no joint number -- nothing that points at a joint.
So a document is tied to a joint by the joint being *named* in it, and a
certificate filed as "scan_final_v2.pdf" cannot be attributed to anything.

That cuts both ways and both are reported:

  * a joint nothing names, which may be a genuine gap or a badly named file
  * a document naming no joint, which is the same fact from the other end

Reporting only the first would turn every carelessly named upload into a
missing certificate, and somebody would go looking for a document that has been
there all along. So the second is counted beside it, and the wording says
"nothing on file names this joint" rather than "no certificate", because that
is what is actually known.

Nothing here draws and nothing here asks Merit for anything: both halves have
already been read for the other views.
"""

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional, Sequence, Tuple

from domain.serials import strip_dashes
from features.analytics import documents
from ui import palette

#: The paperwork a joint is expected to have.
CERTIFICATE, DATA_BOOK = 'certificate', 'data book'

WANTED = (CERTIFICATE, DATA_BOOK)

WORDS = {
    CERTIFICATE: 'Certificate',
    DATA_BOOK: 'Data book',
}

#: Which library group answers each.
GROUP_FOR = {
    CERTIFICATE: documents.CERTIFICATES,
    DATA_BOOK: documents.DATA_BOOKS,
}

COLOURS = {
    CERTIFICATE: palette.stage('certificate_due'),
    DATA_BOOK: palette.stage('assessment_due'),
}

#: A joint number short enough to appear inside an unrelated number by chance.
#: "90" matches the 90 in a date, a revision and a file size; "BVS-016" does
#: not. Short all-digit numbers are matched on the serial alone, because a
#: wrong match here files a joint as covered when nothing covers it, and that
#: is the failure nobody would ever notice.
SHORTEST_SAFE_JOINT = 3


def _haystack(document) -> Tuple[str, str]:
    """
    What a document says, as written and with punctuation taken out.

    Both, because a serial is spelled 11053607-001-76192 in Merit and
    1105360700176192 inside a certificate number, and a joint number wants
    matching as a whole word rather than inside a longer run of digits.
    """
    plain = ' '.join(str(part or '') for part in
                     (document.title, document.filename, document.number))
    return plain, strip_dashes(plain).casefold()


def names(document, joint) -> bool:
    """
    Whether this document names this joint.

    The serial is the reliable half: long, unique, and spelled two ways which
    both reduce to the same thing once punctuation goes.

    The joint number is only used when it is distinctive enough to be worth
    trusting. A joint called "90" would otherwise match any filename with a 90
    anywhere in it and be reported as covered by a document about something
    else entirely.
    """
    plain, squashed = _haystack(document)

    serial = strip_dashes(joint.serial).casefold()
    if serial and serial in squashed:
        return True

    number = str(joint.joint_number or '').strip()
    if len(number) >= SHORTEST_SAFE_JOINT or not number.isdigit():
        if number and re.search(rf'(?<![\w-]){re.escape(number)}(?![\w-])',
                                plain, re.IGNORECASE):
            return True
    return False


@dataclass
class Missing:
    """One joint and what nothing on file names."""
    rig: str
    joint: object
    #: Which of WANTED nothing names, in WANTED's order.
    missing: Tuple[str, ...] = ()
    #: The newest document found for each kind that is covered.
    found: Dict[str, object] = field(default_factory=dict)
    #: What is wrong, where it is not simply that nothing names the joint.
    note: str = ''

    @property
    def label(self) -> str:
        return self.joint.joint_number or self.joint.serial

    @property
    def says(self) -> str:
        return self.note or ', '.join(WORDS[one] for one in self.missing)

    @property
    def expiring(self) -> Optional[object]:
        """The certificate on file, where there is one to look at."""
        return self.found.get(CERTIFICATE)


def _newest(found: Sequence):
    """The most recent by whatever date it carries, or the last seen."""
    dated = [one for one in found
             if (one.issued or one.created) is not None]
    if dated:
        return max(dated, key=lambda one: one.issued or one.created)
    return found[-1] if found else None


def against(rigs: Sequence, papers: Sequence,
            wanted: Sequence[str] = WANTED) -> List[Missing]:
    """
    Every counted joint, and which of the wanted paperwork nothing names.

    Only counted joints: a scrapped joint with no data book is not a gap, and
    listing it would bury the ones that are. That is Merit's own rule and the
    same one the rest of the page uses.

    Joints with everything on file are left out. This is a list of what is
    missing, and a row saying nothing is missing is not a row.
    """
    by_group: Dict[str, List] = {}
    for paper in papers or ():
        by_group.setdefault(paper.group, []).append(paper)

    found: List[Missing] = []
    for rig in rigs or ():
        for joint in rig.counted():
            absent: List[str] = []
            held: Dict[str, object] = {}
            for kind in wanted:
                matched = [paper for paper in by_group.get(GROUP_FOR[kind], ())
                           if names(paper, joint)]
                if matched:
                    held[kind] = _newest(matched)
                else:
                    absent.append(kind)
            if absent:
                found.append(Missing(rig.name, joint, tuple(absent), held))

    found.sort(key=lambda one: (-len(one.missing), one.rig, one.label))
    return found


def counts(rigs: Sequence, papers: Sequence,
           wanted: Sequence[str] = WANTED) -> Dict[str, int]:
    """How many joints nothing names, per kind of paperwork."""
    missing = against(rigs, papers, wanted)
    return {kind: sum(1 for one in missing if kind in one.missing)
            for kind in wanted}


def counted_joints(rigs: Sequence) -> int:
    """The denominator, so a gap can be read as a share of the fleet."""
    return sum(len(rig.counted()) for rig in rigs or ())


def unattributed(rigs: Sequence, papers: Sequence,
                 wanted: Sequence[str] = WANTED) -> List:
    """
    Documents naming no joint that was read.

    The same fact from the other end, and the reason this list matters: a
    certificate filed as "scan_final.pdf" makes a joint look uncovered. Without
    this somebody would go looking for a document that has been there all
    along, and would blame the joint rather than the filename.
    """
    joints = [joint for rig in rigs or () for joint in rig.counted()]
    kinds = {GROUP_FOR[kind] for kind in wanted}
    return [paper for paper in papers or ()
            if paper.group in kinds
            and not any(names(paper, joint) for joint in joints)]


def expiring(rigs: Sequence, papers: Sequence,
             now: Optional[datetime] = None) -> List[Missing]:
    """
    Joints whose certificate on file has run out, or never said when it would.

    Different from the certificate dates on the riser row, which is what the
    work list uses. This is about the document: Merit can hold a riser in
    certificate while the only certificate filed against it expired last year,
    and that is the one a customer's auditor will ask to see.

    A certificate with no expiry recorded is listed too, and said differently.
    It has not been shown to have lapsed -- it has not been shown to be in
    date, which is the question, and calling it expired would be inventing a
    date nobody wrote down.
    """
    now = now or datetime.now()
    found: List[Missing] = []
    # Joints that DO have a certificate document, whose newest has lapsed.
    by_group = [paper for paper in papers or ()
                if paper.group == documents.CERTIFICATES]
    for rig in rigs or ():
        for joint in rig.counted():
            matched = [paper for paper in by_group if names(paper, joint)]
            if not matched:
                continue
            newest = _newest(matched)
            if newest is None or newest.current(now):
                continue
            note = (f'expired {newest.expires:%d %b %y}'
                    if newest.expires is not None else 'no expiry recorded')
            found.append(Missing(rig.name, joint, (), {CERTIFICATE: newest},
                                 note=note))
    found.sort(key=lambda one: (one.rig, one.label))
    return found
