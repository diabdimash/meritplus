"""
A pile of NDT files, turned into joints with work owed against them.

The question a person has at the end of an NDT campaign is not "what files are
there" -- they can see that in the folder. It is "which joints are finished".
A joint is finished when all four of its tubes have been scanned and each scan
has its data export beside it. Anything less is a return trip offshore, so the
answer has to be trustworthy in the direction of caution: a joint is complete
only when it is provably complete.

Two rules do most of the work.

The first is that a scan and its export are one piece of evidence, not two. A
.scn with no .csv is a scan nobody can read; both must be present before that
tube counts. Reported separately they read as two half-problems rather than
the one problem they are.

The second is that nothing is thrown away. Every file put in ends up in exactly
one place -- against a joint, in the calibration list, or in the review list --
and `Gathering.accounted` proves it rather than assuming it. A tool that
silently drops eleven files is worse than no tool, because it is believed.

Welds are counted apart from lines and not required. How many girth welds a
joint needs depends on what was welded, which is not knowable from a filename;
so they are gathered, placed, and shown, but a missing weld is never called a
missing file.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Tuple

from features.ndt import edits as corrections
from features.ndt import layout
from features.ndt import naming

#: The four tubes every joint owes. Ordered as an inspector reads them.
OWED = ('MW', 'BR', 'CK', 'KL')


@dataclass
class Piece:
    """One tube's evidence on one joint: the scan, and the export beside it."""

    what: str
    scan_no: str = naming.FIRST_SCAN
    #: Both are filenames. A tube is only done when it has each of them.
    scan: Optional[str] = None
    data: Optional[str] = None
    #: Extra copies of either, which is a thing to look at rather than an error.
    spares: List[str] = field(default_factory=list)

    @property
    def complete(self) -> bool:
        return bool(self.scan and self.data)

    @property
    def missing(self) -> str:
        if self.complete:
            return ''
        if not self.scan and not self.data:
            return 'nothing'
        return 'the data export' if not self.data else 'the scan'

    @property
    def part(self) -> str:
        return naming.LINES.get(self.what, self.what)


@dataclass
class Weld:
    """One girth weld: where it was taken, and its evidence."""

    where: Optional[str]
    scan_no: str
    scan: Optional[str] = None
    data: Optional[str] = None
    #: Extra files that landed in this same weld. A weld kept none, so a
    #: second file for one slot was dropped without a word: seventy-six of
    #: three and a half thousand on a campaign whose folders repeat a joint
    #: across several days. The accounting caught it, which is the only
    #: reason anybody knew it was happening.
    spares: List[str] = field(default_factory=list)

    @property
    def complete(self) -> bool:
        """
        The scan alone. A weld has no data export and never did.

        Unlike a wall thickness reading, which is a table of numbers and needs
        its .csv to be read at all, a girth weld scan is the record. Requiring
        an export here reported every weld in every campaign as half missing,
        which is the kind of false alarm that gets a tool ignored.
        """
        return bool(self.scan)

    @property
    def component(self) -> Optional[str]:
        return naming.PLACES.get(self.where or '')

    @property
    def part(self) -> str:
        place = {'BOX': 'box end', 'MID': 'mid joint',
                 'PIN': 'pin end'}.get(self.where or '', 'unplaced')
        return f'Girth weld, {place}'


@dataclass
class Joint:
    """One joint, as its files describe it."""

    #: The tidied id: TO-DDS3-005. What the files agreed on.
    id: str
    #: Every spelling seen, including the tidied one. Kept because a joint
    #: whose files were typed three ways is worth knowing about at the source.
    spellings: set = field(default_factory=set)
    #: The joint this one turned out to be, once Merit said so. Set by absorb,
    #: after which this joint holds no files.
    absorbed: str = ''
    pieces: Dict[str, Piece] = field(default_factory=dict)
    welds: List[Weld] = field(default_factory=list)

    @property
    def number(self) -> str:
        """The joint number alone, which is what Merit shows on a riser."""
        return naming.number_of(self.id)[1]

    @property
    def done(self) -> List[str]:
        return [w for w in OWED
                if w in self.pieces and self.pieces[w].complete]

    @property
    def owed(self) -> List[str]:
        return [w for w in OWED if w not in self.done]

    @property
    def complete(self) -> bool:
        return not self.owed

    @property
    def part_done(self) -> bool:
        """Started but not finished, which is the case worth chasing."""
        return bool(self.done) and not self.complete

    @property
    def files(self) -> int:
        return sum(bool(p.scan) + bool(p.data) + len(p.spares)
                   for p in self.pieces.values()) \
            + sum(bool(w.scan) + bool(w.data) + len(w.spares)
                  for w in self.welds)

    def absorb(self, other: 'Joint') -> None:
        """
        Take in another joint's files, having learned it is the same joint.

        Only ever called once Merit has said so. Two piles of files can be the
        same joint without any string comparison suspecting it -- DSS3-005 and
        DDS3-005 look like different rigs -- and no amount of cleverness on the
        names can settle that. The roster settles it, and then this puts the
        two piles together so the joint is counted once and counted right.
        """
        self.spellings |= other.spellings
        for what, piece in other.pieces.items():
            mine = self.pieces.get(what)
            if mine is None:
                self.pieces[what] = piece
                continue
            # Keep whichever is the better evidence, and lose nothing.
            for side in ('scan', 'data'):
                theirs = getattr(piece, side)
                if theirs and not getattr(mine, side):
                    setattr(mine, side, theirs)
                elif theirs:
                    mine.spares.append(theirs)
            mine.spares.extend(piece.spares)
        self.welds.extend(other.welds)

        # Emptied, not left as it was. The files moved here by reference, so a
        # joint that keeps its copy of them is counted twice and the file
        # accounting reports more files out than went in. It did, and that is
        # how this line came to be written: the guarantee caught it rather
        # than the counts quietly being wrong.
        other.pieces = {}
        other.welds = []
        other.absorbed = self.id

    def words(self) -> str:
        """What is owed, said the way a person would say it."""
        if self.complete:
            return 'complete'
        if not self.done:
            return 'nothing usable yet'
        return 'no ' + ', '.join(naming.LINES[w].lower() for w in self.owed)


@dataclass
class Aside:
    """A file that is kept but proves nothing: calibration, or unreadable."""

    filename: str
    why: str
    joint: str = ''

    @property
    def shown(self) -> str:
        """The name alone. `filename` is the path, which is its identity."""
        return self.filename.replace(chr(92), '/').rpartition('/')[2]

    @property
    def folder(self) -> str:
        """Where it sat, which is worth seeing when the name says little."""
        return self.filename.replace(chr(92), '/').rpartition('/')[0]


@dataclass
class Gathering:
    """Everything a pile of files turned out to be."""

    joints: List[Joint] = field(default_factory=list)
    calibrations: List[Aside] = field(default_factory=list)
    review: List[Aside] = field(default_factory=list)
    #: The campaign's girth weld report, kept apart from `review`. It is not
    #: a scan of a joint, so nothing above it reads it; it is not a file that
    #: went wrong either, and sitting in "set aside" among the unreadable
    #: ones said the opposite of the truth about the most-filed file in the
    #: drop.
    weld_reports: List[Aside] = field(default_factory=list)
    #: How many filenames went in, for the accounting below.
    seen: int = 0
    #: How many were left out because somebody said to. Counted apart so the
    #: accounting still balances: a file dropped on purpose is not a file lost.
    dropped: int = 0

    @property
    def accounted(self) -> Tuple[bool, int]:
        """
        Whether every file put in came out somewhere, and how many did.

        Asserted rather than trusted. This is the guarantee the whole tool
        rests on: a joint reported complete is only meaningful if no file went
        missing on the way to saying so.
        """
        out = (sum(j.files for j in self.joints)
               + len(self.calibrations) + len(self.review)
               + len(self.weld_reports))
        return out == self.seen, out

    @property
    def complete(self) -> List[Joint]:
        return [j for j in self.joints if j.complete]

    @property
    def unfinished(self) -> List[Joint]:
        return [j for j in self.joints if not j.complete]

    def summary(self) -> str:
        whole, part = len(self.complete), len(self.unfinished)
        return (f'{len(self.joints)} joint{"" if len(self.joints) == 1 else "s"}'
                f' · {whole} complete · {part} unfinished')


def _why(said: Optional[bool]) -> str:
    """What the weld report row says about itself."""
    return ('chosen by hand as the girth weld report; filed with every joint '
            'that has a weld' if said else
            'girth weld report for the campaign; filed with every joint that '
            'has a weld')


def _key(name: naming.Name) -> str:
    return naming.tidy(name.joint)


def gather(filenames: Iterable[str], edits=None, plan=None) -> Gathering:
    """
    Read every filename and lay the pile out as joints.

    Order does not matter and neither does where a file came from: the scan
    and its export are matched by what they say about themselves, so a pair
    split across two folders is still a pair.

    `edits` are the corrections somebody has made by hand. They are applied
    here, on a fresh read of the pile, rather than by editing the result: the
    same folder dropped again is the same filenames, so a correction made an
    hour ago still applies, and undoing one costs nothing because nothing was
    overwritten to make it.
    """
    # The plan says which part of the drop is the campaign and where the joint
    # is named. Applied before anything is read, so a folder left out never
    # reaches the counts rather than being counted and then subtracted.
    wanted = layout.keep(filenames, plan)
    joint_at = getattr(plan, 'joint_at', None)
    type_at = getattr(plan, 'type_at', None)
    shape = getattr(plan, 'shape', None)
    read = [naming.read(f, joint_depth=joint_at, type_depth=type_at,
                        shape=shape) for f in wanted]
    names, on_purpose = [], 0
    for name in read:
        fixed = corrections.apply(name, edits)
        if fixed is None:
            on_purpose += 1        # dropped by hand: counted nowhere, on purpose
            continue
        names.append(fixed)
    out = Gathering(seen=len(names), dropped=on_purpose)

    holding: Dict[str, Joint] = {}
    welds: Dict[Tuple[str, Optional[str], str], Weld] = defaultdict(
        lambda: Weld(where=None, scan_no=naming.FIRST_SCAN))

    for name in names:
        if not name.understood:
            # Understood well enough to know what it is for, which is why it
            # is not in the pile of things nothing could read. What somebody
            # said beats the guess, in both directions: a crew that called it
            # a weld summary gets to say so, and a file wrongly claimed gets
            # to be given back.
            said = edits.weld_report.get(name.filename) if edits else None
            if naming.is_weld_report(name.filename) if said is None else said:
                out.weld_reports.append(Aside(name.filename, _why(said)))
            else:
                out.review.append(Aside(name.filename, name.trouble))
            continue

        key = _key(name)
        if name.calibration:
            out.calibrations.append(
                Aside(name.filename, 'calibration run', key))
            continue

        joint = holding.get(key)
        if joint is None:
            joint = holding[key] = Joint(id=key)
        joint.spellings.add(name.joint.upper())

        if name.what == naming.WELD:
            spot = (key, name.where, name.scan)
            weld = welds.get(spot)
            if weld is None:
                weld = welds[spot] = Weld(where=name.where, scan_no=name.scan)
                joint.welds.append(weld)
            _put(weld, name)
            continue

        # A second scan of the same tube is a new attempt at the same
        # evidence, not a second tube. The latest wins and the earlier one is
        # kept as a spare, so a joint is not called incomplete because it was
        # scanned twice.
        piece = joint.pieces.get(name.what)
        if piece is None:
            piece = joint.pieces[name.what] = Piece(what=name.what,
                                                    scan_no=name.scan)
        _put(piece, name)

    disowned = set(getattr(edits, 'not_a_joint', None) or ())
    if disowned:
        # Its files are not thrown away, they are handed to the review list
        # with the reason. Somebody said this was not a joint, not that its
        # files did not exist, and the accounting has to keep agreeing.
        for key in list(holding):
            if key not in disowned:
                continue
            joint = holding.pop(key)
            for name in _filenames(joint):
                out.review.append(
                    Aside(name, f'{key} is not a joint', key))

    out.joints = sorted(holding.values(), key=lambda j: j.id)
    return out


def _filenames(joint: Joint) -> List[str]:
    """Every file a joint is holding, for handing them somewhere else."""
    out = []
    for piece in joint.pieces.values():
        out.extend(f for f in (piece.scan, piece.data) if f)
        out.extend(piece.spares)
    for weld in joint.welds:
        out.extend(f for f in (weld.scan, weld.data) if f)
    return out


def _put(slot, name: naming.Name) -> None:
    """File one name into a piece or a weld, keeping any it displaces."""
    where = 'scan' if name.kind == 'scan' else 'data'
    already = getattr(slot, where)
    if already is None:
        setattr(slot, where, name.filename)
        return
    spares = slot.spares
    # Prefer the later scan number, so S2 displaces S1 rather than being
    # dropped behind it.
    if name.scan > getattr(slot, 'scan_no', naming.FIRST_SCAN):
        spares.append(already)
        setattr(slot, where, name.filename)
        slot.scan_no = name.scan
    else:
        spares.append(name.filename)
