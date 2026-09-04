"""
The corrections a person makes to what the parser decided.

The parser is right about most of eight hundred files and wrong about a few,
and the few are the ones that matter: a joint reported unfinished because one
filename was typed in a way nothing could read is a return trip offshore. So
somebody has to be able to say "that file is joint 41's kill line" and have the
counts change.

Corrections are kept apart from the parse rather than applied to it. They are a
small set of decisions keyed by filename, and the pile is re-read from scratch
every time one is added. That matters for three reasons:

    they survive a re-drop      the same folder dropped again is the same
                                filenames, so the decisions still apply
    they can be undone          nothing was overwritten to make them
    they can be shown           what a person changed is a list, not a diff
                                against a thing nobody kept

Nothing here guesses. A correction exists only because somebody made it, which
is the difference between this and the typo rules it replaced.
"""

from dataclasses import dataclass, field
from typing import Dict, Optional, Set

from features.ndt import naming


@dataclass
class Edits:
    """Every correction made so far, keyed by the filename it applies to."""

    #: filename -> the joint id it really belongs to.
    joint: Dict[str, str] = field(default_factory=dict)
    #: filename -> the tube or weld it really is: MW, BR, CK, KL or GW.
    what: Dict[str, str] = field(default_factory=dict)
    #: filename -> where a weld was taken: BOX, MID or PIN.
    where: Dict[str, str] = field(default_factory=dict)
    #: Files to leave out of the counts entirely, whatever they look like.
    dropped: Set[str] = field(default_factory=set)
    #: Files to count despite the parser setting them aside, for a practice
    #: word that turned out to be part of a real joint's name.
    kept: Set[str] = field(default_factory=set)
    #: gathered joint id -> the Merit riser somebody picked for it, for the
    #: joints where the roster offered more than one or offered none.
    riser: Dict[str, str] = field(default_factory=dict)
    #: filename -> whether this is the campaign's girth weld report, said by
    #: hand. True names one the parser missed, which happens whenever a crew
    #: called it something other than a girth weld report; False takes back
    #: one it claimed wrongly. Only files nothing could read are offered, so
    #: a scan can never be moved off its joint this way.
    weld_report: Dict[str, bool] = field(default_factory=dict)
    #: Gathered joints that are not joints at all. A name read wrongly can
    #: invent one -- B0X was read as a joint number until a zero typed for a
    #: letter O was understood -- and somebody who can see that should be able
    #: to say so without hunting down each of its files.
    not_a_joint: Set[str] = field(default_factory=set)

    def __bool__(self) -> bool:
        return bool(self.joint or self.what or self.where or self.dropped
                    or self.kept or self.riser or self.not_a_joint
                    or self.weld_report)

    @property
    def count(self) -> int:
        touched = (set(self.joint) | set(self.what) | set(self.where)
                   | self.dropped | self.kept | set(self.weld_report))
        return len(touched) + len(self.riser) + len(self.not_a_joint)

    def clear(self, filename: str) -> None:
        """Undo every correction against one file."""
        self.joint.pop(filename, None)
        self.what.pop(filename, None)
        self.where.pop(filename, None)
        self.dropped.discard(filename)
        self.kept.discard(filename)
        self.weld_report.pop(filename, None)

    def touched(self, filename: str, joint: str = '') -> bool:
        """
        Whether somebody has decided something about this file.

        `joint` is the gathered joint a set-aside file came from, where it
        came from one: a file whose joint was disowned has been decided
        about, though the decision was made about the joint rather than the
        file.
        """
        return (filename in self.joint or filename in self.what
                or filename in self.where or filename in self.dropped
                or filename in self.kept or filename in self.weld_report
                or bool(joint and joint in self.not_a_joint))

    def own(self, joint_id: str) -> None:
        """Take back "not a joint": it is one after all."""
        self.not_a_joint.discard(joint_id)


def apply(name: naming.Name, edits: Optional[Edits]) -> Optional[naming.Name]:
    """
    One parsed name with the corrections against it applied.

    None means the file was dropped on purpose and should be counted nowhere,
    which is the one case where a file legitimately leaves the accounting. The
    caller has to know that rather than infer it, so it is a distinct answer
    and not an empty Name.
    """
    if edits is None:
        return name
    if name.filename in edits.dropped:
        return None

    if name.filename in edits.kept and not name.understood:
        # Read again with the practice rule off, which is what being kept
        # means. Patching the failed parse instead would leave it with no
        # joint and no type, and call that a correction.
        name = naming.read(name.filename, practice=False)

    what = edits.what.get(name.filename)
    where = edits.where.get(name.filename)
    joint = edits.joint.get(name.filename)
    kept = name.filename in edits.kept

    if not (what or where or joint or kept):
        return name

    # A file being kept, or given a joint or a type by hand, is a file somebody
    # has read. Whatever the parser could not make of it no longer stands.
    trouble = name.trouble
    if kept or what or joint:
        trouble = ''

    fixed = naming.Name(
        filename=name.filename,
        joint=joint or name.joint,
        what=what or name.what,
        where=where if where is not None else name.where,
        scan=name.scan,
        # A file placed by hand is evidence, not a calibration run. Saying so
        # here is what lets somebody rescue a scan that was named CAL by
        # mistake; leaving it set would put it in the calibration list again
        # however clearly they said otherwise.
        calibration=name.calibration and not (what or joint or kept),
        kind=name.kind or _guess_kind(name.filename),
        trouble=trouble)

    if not fixed.what or not fixed.joint:
        # Half-corrected: told which joint but not which tube, or the other way
        # about. Shown as still needing the other half rather than quietly
        # counted as something it is not.
        return naming.Name(**{**fixed.__dict__,
                              'trouble': 'needs a joint and a type'})
    return fixed


def _guess_kind(filename: str) -> str:
    """
    Scan or data export, for a file whose extension the parser refused.

    Only reached for a file somebody placed by hand, which is exactly when the
    extension was the thing that had been wrong.
    """
    lowered = filename.lower()
    for ext, kind in naming.KINDS.items():
        if lowered.endswith(ext):
            return kind
    return 'scan'
