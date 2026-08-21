"""
How a riser serial is spelled, and when two spellings are the same joint.

Merit holds a serial with its punctuation: ``11053607-001-76192``. A
certificate number carries it without, because the formula that built the
number stripped it -- ``1105360700176192`` -- and a filename carries whatever
the number carried. So the same joint arrives spelled two ways depending on
where it came from, and a literal comparison between them finds nothing.

That is a fact about Merit's vocabulary rather than about certificates, which
is why it lives here: `core` matches serials when filing a document and must
not reach into a feature to do it.
"""

import re

__all__ = ['strip_dashes', 'same_serial']


def strip_dashes(value) -> str:
    """
    A serial or joint number as it appears inside a certificate number.

    The spreadsheet did this with ``SUBSTITUTE(x,"-","")``. Whitespace goes too,
    because a serial pasted out of Merit sometimes carries a trailing space and
    that would otherwise make the same joint two different numbers.
    """
    return re.sub(r'[\s-]+', '', str(value or ''))


def same_serial(one, other) -> bool:
    """
    Whether two serials are the same joint, however either is punctuated.

    Empty matches nothing, including another empty: a riser with no serial
    recorded must not match a document that names none.
    """
    return (strip_dashes(one).casefold() == strip_dashes(other).casefold()
            and strip_dashes(one) != '')
