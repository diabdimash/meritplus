"""
Where the NDT page keeps its work, and where it keeps itself.

The work is held on the browser's session so a reconnect finds it; the page's
own elements are held on the page, and die with it.
"""

from collections.abc import MutableMapping

from nicegui.element import Element


class OnePage(MutableMapping):
    """
    One page's view of the session's NDT work: the work passes through to
    the session, the page's own pieces stay with the page.

    The work is held on the session so a reconnect finds it -- but the dict
    it was held in also held the page: the rail, the answer column, dialogs,
    every label a redraw writes to. NiceGUI 2.22 does not clear a deleted
    element's children, so each of those kept its whole subtree alive, and
    the session keeps notes for up to twelve hours. Every reload left
    another page's worth of elements behind it.

    So a value that is an element is kept here, on this page, and dies with
    it; so is anything worked out from the filenames on every draw. The rest
    -- filenames, sites, corrections, what Merit said -- is written straight
    through to the session's dict, which is what the next page is built
    from. The page's code reads and writes one mapping as it always did.
    """

    #: Worked out again on every draw, so never worth keeping between pages.
    #: They hold the parsed campaign -- objects per file -- and kept in the
    #: session they outlived the page that made them. The rig picker is made
    #: again with every page, and holds that page's chips.
    PAGE_ONLY = frozenset({'gathering', 'survey', 'shape', 'tree', 'matches',
                           'asides', 'shown', '_suggest', '_suggest_at',
                           'picker'})

    def __init__(self, kept: dict):
        self.kept = kept
        self.here: dict = {}
        # A session saved before this held its pages in the same dict. Those
        # are let go now, rather than carried for the rest of its twelve
        # hours.
        for key in [k for k, v in kept.items()
                    if k in self.PAGE_ONLY or _of_a_page(v)]:
            del kept[key]

    def __getitem__(self, key):
        if key in self.here:
            return self.here[key]
        return self.kept[key]

    def __setitem__(self, key, value):
        if key in self.here or key in self.PAGE_ONLY or _of_a_page(value):
            self.here[key] = value
            self.kept.pop(key, None)
        else:
            self.kept[key] = value

    def __delitem__(self, key):
        found = self.here.pop(key, _MISSING) is not _MISSING
        found = (self.kept.pop(key, _MISSING) is not _MISSING) or found
        if not found:
            raise KeyError(key)

    def __iter__(self):
        yield from self.here
        yield from (key for key in self.kept if key not in self.here)

    def __len__(self):
        return len(self.here) + sum(1 for key in self.kept
                                    if key not in self.here)


_MISSING = object()


def _of_a_page(value) -> bool:
    """Whether a value is a piece of one page rather than of the work."""
    return isinstance(value, Element)
