"""
Every tool the app offers, declared once.

Adding a tool used to mean three edits in three places: create the feature, add
a route to main.py, and add a card to the home page -- with nothing keeping the
route in main.py and the route on the card in agreement.

A feature is described here once. main.py registers routes by walking this
list, and the home page renders its cards from the same list, so a tool cannot
appear on the home page pointing at a route that does not exist.

This module is the one place allowed to know about every feature. Features
themselves must not import each other -- if two need the same thing it belongs
in core/ or ui/. features/home is deliberately absent: it reads this list to
draw its cards, so listing it here would be circular.
"""

from dataclasses import dataclass
from typing import Callable, Optional

from features.cos import page as cos
from features.cos.page import create_cos_page
from features.analytics import page as analytics
from features.analytics.page import create_analytics_page
from features.databook import page as databook
from features.databook.page import create_databook_page
from features.disposition import page as disposition
from features.disposition.page import create_disposition_page
from features.ndt.page import create_ndt_page
from features.bolts.page import create_bolts_page
from features.gap.page import create_gap_page
from features.reports.page import create_reports_page


@dataclass(frozen=True)
class Feature:
    """One tool, as the router and the home page both need to see it."""

    title: str
    description: str
    icon: str
    #: Accent for this tool. One hue per tool, same saturation across the
    #: set, so the group reads as a palette rather than a rainbow.
    #:
    #: A page that paints with its accent holds it as ACCENT and this list
    #: reads it from there. The other way round is not possible: this module
    #: imports every page, so a page importing it is a circle. Written in
    #: both places they had drifted -- COS was #3f7a5f on its page and
    #: #2f7d5f on its card.
    colour: str

    #: URL path without the leading slash. None for a tool not built yet.
    slug: Optional[str] = None

    #: Builds the page. None for a tool not built yet.
    build: Optional[Callable[[], None]] = None

    #: 'active', 'coming_soon' or 'planned'. Drives how the card is drawn.
    status: str = 'planned'

    @property
    def route(self) -> Optional[str]:
        return f'/{self.slug}' if self.slug else None

    @property
    def is_built(self) -> bool:
        return self.build is not None and self.slug is not None

    def __post_init__(self):
        if self.is_built and self.status != 'active':
            raise ValueError(
                f"{self.title!r} has a page but status {self.status!r}; "
                "a reachable tool should be 'active'"
            )
        if self.status == 'active' and not self.is_built:
            raise ValueError(
                f"{self.title!r} is marked active but has no page to open"
            )


FEATURES = [
    Feature(
        title='Disposition Report',
        description='Generate comprehensive riser disposition reports with '
                    'inspection data and condition assessments',
        icon='assessment',
        colour=disposition.ACCENT,
        slug='disposition',
        build=create_disposition_page,
        status='active',
    ),
    Feature(
        title='COS Generator',
        description='Generate Certificate of Service documents and upload them '
                    'directly to the system',
        icon='upload_file',
        colour=cos.ACCENT,
        slug='cos',
        build=create_cos_page,
        status='active',
    ),
    Feature(
        title='Databook Uploader',
        description='Upload and manage riser databooks with batch processing '
                    'and validation',
        icon='cloud_upload',
        colour=databook.ACCENT,
        slug='databook',
        build=create_databook_page,
        status='active',
    ),
    Feature(
        title='Bolts & Inserts',
        description='Find bolt and insert inspections by site, kind and '
                    'date, and delete them in bulk',
        icon='sym_o_home_improvement_and_tools',
        colour='#7a6a2c',
        slug='bolts',
        build=create_bolts_page,
        status='active',
    ),
    Feature(
        title='Assessment Creator',
        description='Create and manage riser joint assessments with guided '
                    'workflows and data validation',
        icon='edit_note',
        colour='#6b4c9a',
        status='coming_soon',
    ),
    Feature(
        title='NDT File Loader',
        description='Sort a campaign of scan files onto the joints they '
                    'belong to, and file them against the inspection',
        icon='sym_o_infrared',
        colour='#2b7a8c',
        slug='ndt',
        build=create_ndt_page,
        status='active',
    ),
    Feature(
        title='Inspection Gap Analysis',
        description='Compare every joint on a site against its own '
                    'previous inspection, and export what moved',
        icon='compare_arrows',
        colour='#4a4a8a',
        slug='gap',
        build=create_gap_page,
        status='active',
    ),
    Feature(
        title='Analytics Dashboard',
        description='Fleet condition and what needs doing, from Merit\'s own '
                    'answers rather than a second opinion',
        icon='bar_chart',
        colour=analytics.ACCENT,
        slug='analytics',
        build=create_analytics_page,
        status='active',
    ),
    Feature(
        title='Report Builder',
        description='Any report, as a spreadsheet: pick what one row is, '
                    'what hangs off it and which columns to show',
        icon='table_view',
        colour='#4a7c6f',
        slug='reports',
        build=create_reports_page,
        status='active',
    ),
]


def built() -> list:
    """Features with a page, i.e. those that need a route."""
    return [f for f in FEATURES if f.is_built]
