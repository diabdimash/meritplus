"""
Does a page draw what its tour says is there.

A step with no `absent` note claims its part is on the page as soon as the
page opens. Here the page is drawn (tests/page_tree.py) and each such
step's selector is looked for in what was drawn: in an element's classes and
props, or in one tag of the markup handed to `ui.html`. A step that lights
nothing would show its card in the middle with nothing said about why, which
is the failure this catches -- usually a class renamed under a tour that
still names the old one.

Only the selector forms tours use are understood: classes, `[attr]`,
`[attr="value"]` and `[attr=value]`, joined by spaces or `>`. Every
compound in the selector must be found somewhere; their nesting is not
checked.
"""

import re
from typing import List, Sequence

from ui.tour import Step

_TOKEN = re.compile(r'\.([\w-]+)|\[([\w-]+)(?:=["\']?([^"\'\]]*)["\']?)?\]')
_TAG = re.compile(r'<[a-zA-Z][^>]*>')
_CLASS = re.compile(r'class="([^"]*)"')


def _tokens(compound: str):
    classes, attrs = [], []
    for cls, attr, value in _TOKEN.findall(compound):
        if cls:
            classes.append(cls)
        else:
            attrs.append((attr, value if value != '' else None))
    return classes, attrs


def _on_element(one, classes, attrs) -> bool:
    if not all(c in one.classes for c in classes):
        return False
    for attr, value in attrs:
        if attr not in one.props:
            return False
        if value is not None and str(one.props[attr]) != value:
            return False
    return True


def _in_tag(tag: str, classes, attrs) -> bool:
    said = _CLASS.search(tag)
    has = said.group(1).split() if said else []
    if not all(c in has for c in classes):
        return False
    for attr, value in attrs:
        if value is None:
            if not re.search(rf'\s{re.escape(attr)}(?=[\s=>/])', tag):
                return False
        elif not re.search(rf'\s{re.escape(attr)}=["\']?{re.escape(value)}'
                           rf'["\'\s>]', tag):
            return False
    return True


def found(made, selector: str) -> bool:
    """Whether every compound of `selector` is somewhere in the drawing."""
    first = selector.split(',')[0]
    # `a:has(b)` is read as `a b`: both must be drawn. Other pseudo-classes
    # say nothing about whether a thing is on the page, and are dropped.
    first = re.sub(r':has\(([^()]*)\)', r' \1', first)
    first = re.sub(r':[\w-]+(\([^()]*\))?', '', first)
    compounds = [c for c in re.split(r'\s*>\s*|\s+', first.strip()) if c]
    elements = made.all()
    tags = [tag for one in elements
            if isinstance(getattr(one, 'content', None), str)
            for tag in _TAG.findall(one.content)]
    for compound in compounds:
        classes, attrs = _tokens(compound)
        if not classes and not attrs:
            continue
        if not (any(_on_element(one, classes, attrs) for one in elements)
                or any(_in_tag(tag, classes, attrs) for tag in tags)):
            return False
    return True


def missing(made, steps: Sequence[Step]) -> List[str]:
    """
    The titles of steps said to be on the page that are not.

    A step that opens a window to light (`show`) needs what it clicks to be
    on the page; what it lights is drawn by the click, so it is looked for
    only when the step says it is drawn already and hidden (`elsewhere`).
    """
    out = []
    for s in steps:
        # Where a sample is drawn has to be there before the part is.
        if s.sample_at and not found(made, s.sample_at):
            out.append(s.title)
            continue
        if not s.target or s.absent:
            continue
        if s.show:
            if not found(made, s.show) or (s.elsewhere
                                           and not found(made, s.target)):
                out.append(s.title)
        elif not found(made, s.target):
            out.append(s.title)
    return out
