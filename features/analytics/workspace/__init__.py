"""
The analytics workspace: one card, four readings of the same fleet.

    common     the pieces every part uses
    style      the stylesheet
    strip      the jobs owed, as counts
    controls   the rig picker, Merit's filters, the filter bar
    panels     what is folded away, and the bars that are not
    fleet      the rack, the table and the timeline
    rail       the fleet summary, or one joint in full

`draw` is the whole of what the page calls, and `CSS` the whole of what it
adds to the head. Everything else is this package's own business.
"""
from features.analytics.workspace.style import CSS                # noqa: F401
from features.analytics.workspace.frame import draw               # noqa: F401
from features.analytics.workspace import (common, controls, fleet,  # noqa: F401
                                          panels, rail, strip)
