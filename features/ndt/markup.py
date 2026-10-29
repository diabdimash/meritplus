"""
Text made safe to put into the NDT page's markup.

Every part of the page writes markup by hand, and every value written into
it -- a filename off somebody's disk, a joint id, what Merit said -- goes
through here first.
"""

import html as html_lib


def escape(text) -> str:
    """`text` as markup: quoted, with nothing for None."""
    return html_lib.escape(str(text or ''))
