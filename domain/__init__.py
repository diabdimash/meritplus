"""
The Merit model: what a riser, an inspection, an assessment and a site are.

Merit's JSON shape is known here and nowhere else, so a change at Merit's end
is a change to one parser rather than a hunt through every feature. See
docs/adr/0001-translate-merit-vocabulary-at-the-boundary.md and CONTEXT.md.

Depends on nothing: not core, not features, not the network. Features and core
may import domain; domain imports neither.
"""

from domain.assessment import (
    Anomaly,
    Assessment,
    AssetSummary,
    Weld,
)
from domain.model import (
    Account,
    Condition,
    Inspection,
    InspectionType,
    Riser,
    Site,
    SubComponent,
)

__all__ = [
    'Account',
    'Anomaly',
    'Assessment',
    'AssetSummary',
    'Condition',
    'Inspection',
    'InspectionType',
    'Riser',
    'Site',
    'SubComponent',
    'Weld',
]
