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


@dataclass
class Plan:
    """Which part of the drop to read, and where the joint is named."""

    #: Top-level folders to leave out. Everything else is read.
    skip: Set[str] = field(default_factory=set)
    #: The depth whose folder names the joint, or None to work it out per file.
    #: -1 means never read a folder for it: the filename or nothing.
    joint_depth: Optional[int] = None

    def __bool__(self) -> bool:
        return bool(self.skip) or self.joint_depth is not None

    def keeps(self, path: str) -> bool:
        crumbs = folders(path)
        return (crumbs[0] if crumbs else '') not in self.skip


def keep(paths: Iterable[str], plan: Optional[Plan]) -> List[str]:
    """The paths this plan reads. Everything, when there is no plan."""
    if plan is None:
        return list(paths)
    return [p for p in paths if plan.keeps(p)]
