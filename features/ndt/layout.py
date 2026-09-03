"""
What was actually dropped, and which part of it to read.

A dropped folder is not always one campaign. It is a shared drive with three
projects in it, or one project with a REGATED FILES folder somebody kept for
their own reasons, or a year of work in day folders. Reading all of it and
matching everything against one rig produces a page that is technically correct
and no use to anybody.

And the folders differ in what they mean. Some campaigns put the joint on a
folder and call the files MW.scn; some put the type on a folder and the whole
id in the name; most do both in different corners. The code reads the filename
first and falls back to the nearest folder that looks like a joint, which is
right most of the time and a guess every time.

So this surveys the paths before anything is read, and offers what it found
rather than deciding: these are the folders at the top and this is how many
files are under each; this is what the folder names look like at each depth;
this is the depth that looks like it names the joints, because it has one
distinct name per joint rather than five or three hundred.

Nothing here parses a filename or knows what a joint is. It counts paths and
describes them, which is what makes it possible to check.
"""

import re
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Set

from features.ndt import naming


def parts(path: str) -> List[str]:
    """A path in pieces, separators either way round, blanks dropped."""
    return [bit for bit in re.split(r'[\\/]+', str(path or '')) if bit]


def folders(path: str) -> List[str]:
    """Just the folders, without the file at the end."""
    return parts(path)[:-1]


@dataclass
class Level:
    """One depth of the folder tree, and what the names there look like."""

    depth: int
    #: Every distinct folder name at this depth, in the order first seen.
    names: List[str] = field(default_factory=list)
    files: int = 0

    @property
    def count(self) -> int:
        return len(self.names)

    @property
    def sample(self) -> str:
        shown = self.names[:3]
        more = self.count - len(shown)
        return ', '.join(shown) + (f' and {more} more' if more > 0 else '')

    @property
    def marker_like(self) -> bool:
        """A GW or CAL folder: every name says what is inside, not which joint."""
        return bool(self.names) and all(
            all(naming._mark(t)[0] is not None for t in naming._tokens(name))
            for name in self.names)

    @property
    def joint_like(self) -> bool:
        """
        Whether these names look like joint ids rather than days or types.

        Two signs, and the second is the one that carries it. Every name has a
        number in it, because a joint id does; and there are many distinct
        names, because a campaign has one folder per joint and a handful of
        days or types. Four folders at a depth is a type level whatever they
        are called; two hundred is a joint level.
        """
        if not self.names or self.marker_like:
            return False
        numbered = all(any(ch.isdigit() for ch in name) for name in self.names)
        return numbered and self.count >= MANY


#: Above this many distinct folders at one depth, they are joints rather than
#: days or types. Days run to a few dozen on a long campaign and types to five.
MANY = 12


@dataclass
class Survey:
    """The shape of what was dropped."""

    #: Top-level folder -> how many files are under it. The empty string is
    #: for files dropped loose, with no folder at all.
    roots: Dict[str, int] = field(default_factory=dict)
    levels: List[Level] = field(default_factory=list)
    files: int = 0

    @property
    def joint_depth(self) -> Optional[int]:
        """The depth that looks like it names the joints, if one does."""
        for level in self.levels:
            if level.joint_like:
                return level.depth
        return None

    @property
    def deepest(self) -> int:
        return len(self.levels)

    @property
    def tickable(self) -> List[Level]:
        """
        The levels whose folders are worth offering one by one.

        A level with two hundred folders is the joints, and nobody wants two
        hundred tick boxes; a level with four is the days or the types, and
        that is where a folder gets left out. So the long ones are not
        offered, and the panel says how many were not.
        """
        return [lv for lv in self.levels if 0 < lv.count <= FEW]


#: Levels with more folders than this are not offered one at a time.
FEW = 24


def survey(paths: Iterable[str]) -> Survey:
    """
    Describe the folder tree without reading a single filename.

    Deliberately incurious about what the files are. This runs before any of
    that, so that a person can say which part of the drop is the campaign
    before the campaign is read.
    """
    out = Survey()
    seen: Dict[int, Level] = {}
    for path in paths:
        out.files += 1
        crumbs = folders(path)
        root = crumbs[0] if crumbs else ''
        out.roots[root] = out.roots.get(root, 0) + 1
        for depth, name in enumerate(crumbs):
            level = seen.get(depth)
            if level is None:
                level = seen[depth] = Level(depth=depth)
            if name not in level.names:
                level.names.append(name)
            level.files += 1
    out.levels = [seen[d] for d in sorted(seen)]
    return out


#: What a folder level can be. Only two of them change how a file is read,
#: and the panel says so rather than implying that naming a level DAY does
#: anything: a control that looks like it works and does not is worse than no
#: control. The rest are there because saying what a level is makes the two
#: that matter easier to pick out.
ROLES = {
    '': 'not used',
    'joint': 'the joint',
    'type': 'the scan type',
    'day': 'the day',
    'project': 'the project',
}

#: The roles that change how a file is read.
READ_FROM = ('joint', 'type')


@dataclass
class Node:
    """One folder in the drop, and everything under it."""

    name: str
    #: The path from the top of the drop. This is the identity: two folders
    #: called 01022026 under two different projects are two folders, and
    #: leaving one out must not leave out the other.
    path: str
    files: int = 0
    kids: Dict[str, 'Node'] = field(default_factory=dict)

    @property
    def children(self) -> List['Node']:
        """Sorted, because a folder list read twice should read the same."""
        return [self.kids[k] for k in sorted(self.kids)]

    @property
    def leaf(self) -> bool:
        return not self.kids

    def walk(self):
        """This node and every one under it."""
        yield self
        for kid in self.children:
            yield from kid.walk()


def tree(paths: Iterable[str]) -> Node:
    """
    The folders of a drop, nested, with a file count on each.

    Files are counted against every folder above them, so the number on a
    folder is what leaving it out would cost. Only folders are nodes: the
    files themselves are the thing being counted, not the thing being chosen.
    """
    root = Node(name='', path='')
    for path in paths:
        root.files += 1
        here = root
        crumbs = folders(path)
        for depth, name in enumerate(crumbs):
            spot = '/'.join(crumbs[:depth + 1])
            kid = here.kids.get(name)
            if kid is None:
                kid = here.kids[name] = Node(name=name, path=spot)
            kid.files += 1
            here = kid
    return root


@dataclass
class Plan:
    """Which part of the drop to read, and what its folders mean."""

    #: Folder paths to leave out, each taking everything under it. A path and
    #: not a name: two folders called 01022026 under two projects are two
    #: different folders, and somebody clicking one of them in the tree means
    #: that one.
    skip: Set[str] = field(default_factory=set)
    #: depth -> what that level is. Only 'joint' and 'type' are read.
    roles: Dict[int, str] = field(default_factory=dict)
    #: Set directly to override the per-file guess without naming a level.
    #: -1 means never read a folder for the joint: the filename or nothing.
    joint_depth: Optional[int] = None
    #: How the joints are labelled, as a shape: AMS-### for AMS-008. When set
    #: it is the whole answer -- the path is searched for it and nothing else
    #: about the name is consulted -- which is what makes one setting cover a
    #: campaign that is inconsistent in every other way.
    joint_shape: str = ''

    def __bool__(self) -> bool:
        return (bool(self.skip) or self.joint_depth is not None
                or bool(self.joint_shape)
                or any(r in READ_FROM for r in self.roles.values()))

    @property
    def shape(self):
        """The label shape compiled, or None when none was given."""
        return naming.as_shape(self.joint_shape)

    @property
    def joint_at(self) -> Optional[int]:
        """The level that names the joint, however it was said."""
        if self.joint_depth is not None:
            return self.joint_depth
        return next((d for d, r in sorted(self.roles.items())
                     if r == 'joint'), None)

    @property
    def type_at(self) -> Optional[int]:
        """The level that names the scan type, for filenames that do not."""
        return next((d for d, r in sorted(self.roles.items())
                     if r == 'type'), None)

    def keeps(self, path: str) -> bool:
        """
        Whether this path is read at all.

        A file is out when any folder above it has been left out, so ignoring
        a folder ignores its whole subtree. Done before the tree is described,
        so a folder left out cannot skew what the levels below it look like.
        """
        if not self.skip:
            return True
        crumbs = folders(path)
        return not any('/'.join(crumbs[:at + 1]) in self.skip
                       for at in range(len(crumbs)))

    def off(self, node: 'Node') -> bool:
        """Whether this folder is left out, itself or by one above it."""
        crumbs = [c for c in node.path.split('/') if c]
        return any('/'.join(crumbs[:at + 1]) in self.skip
                   for at in range(len(crumbs)))


def keep(paths: Iterable[str], plan: Optional[Plan]) -> List[str]:
    """The paths this plan reads. Everything, when there is no plan."""
    if plan is None:
        return list(paths)
    return [p for p in paths if plan.keeps(p)]


#: How many of a shape must turn up before it is worth offering.
WORTH_OFFERING = 3


def shapes(paths: Iterable[str], top: int = 6) -> List[tuple]:
    """
    The joint-label shapes that actually occur, commonest first.

    A joint label is nearly always a word and a number written together --
    AMS-008, RHI-53731, LGS-0042 -- so every adjacent (letters, digits) pair
    in every path is abstracted to its shape and counted. What comes back is
    ('AMS-###', 1804): a thing to offer, with the evidence for offering it.

    Suggested rather than imposed. The count is the argument, and somebody who
    knows the campaign can see at a glance whether it is the right one.
    """
    seen: Dict[str, int] = {}

    def note(shape: str):
        seen[shape] = seen.get(shape, 0) + 1

    for path in paths:
        for chunk in parts(path):
            stem = chunk.rsplit('.', 1)[0] if '.' in chunk else chunk
            tokens = naming._tokens(stem)
            for at, token in enumerate(tokens):
                if not token.isdigit():
                    continue
                digits = '#' * len(token)
                before = tokens[at - 1] if at else ''
                if before.isalpha() and naming._mark(before)[0] is None:
                    note(f'{before}-{digits}')
                else:
                    note(digits)

    good = [(shape, n) for shape, n in seen.items() if n >= WORTH_OFFERING]
    good.sort(key=lambda kv: (-kv[1], kv[0]))
    return good[:top]


def matching(paths: Iterable[str], shape: str) -> int:
    """How many of these paths a shape finds a joint label in."""
    made = naming.as_shape(shape)
    if made is None:
        return 0
    return sum(1 for p in paths if naming.find_shape(p, made))
