"""
What to put in a report.

The two report entry points took 14 and 12 positional parameters, of which
eleven described the same thing: which inspections to include. Spread across a
long signature, those were easy to pass in the wrong order and impossible to
test without also constructing a Job and an API client.

Gathering them here also settles a naming split. The Transocean path
(cvd.py) called the sub-component threshold `sub_component_condition` while the
HMH path called the same value `min_notes_condition`, and the page passed one
into the other. There is one concept -- the Sub-Component Condition, in
CONTEXT.md's words -- so there is one field. It kept the HMH path's name, which
is a code name only; the page calls it the sub-component condition.

Not every field applies to every report -- `min_joint_condition` and
`include_images` are Transocean-only, `latest_only` is HMH-only -- which is
noted per field rather than split into two types, since callers choose a
report at runtime from one set of controls.
"""

from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Dict, List, Optional, Sequence


@dataclass(frozen=True)
class ReportRequest:
    """An immutable description of a report to generate."""

    #: Merit site ids to search.
    site_ids: Sequence[str]

    #: Inclusive date range for inspections.
    start_date: datetime
    end_date: datetime

    #: The Sub-Component Condition threshold. Applies to both report types.
    #: On HMH this only affects which notes are shown; all joints are listed.
    min_notes_condition: int = 4

    #: The Joint Condition threshold. Transocean (cvd.py) only -- None means
    #: no joint filter, which is how HMH always runs.
    min_joint_condition: Optional[int] = None

    #: Inspection types to include.
    include_adhoc: bool = True
    include_annual: bool = True
    include_major: bool = True

    #: Only inspections Merit marks CONFIRMED.
    confirmed_only: bool = False

    #: Keep only the most recent inspection per joint. HMH only.
    latest_only: bool = False

    #: Download and embed inspection photos. Transocean (cvd.py) only.
    include_images: bool = True

    def __post_init__(self):
        if not self.site_ids:
            raise ValueError("A report needs at least one site")
        if self.end_date < self.start_date:
            raise ValueError(
                f"end_date {self.end_date:%Y-%m-%d} precedes "
                f"start_date {self.start_date:%Y-%m-%d}"
            )
        if not (self.include_adhoc or self.include_annual or self.include_major):
            raise ValueError("A report needs at least one inspection type")

    @property
    def filters_joint_condition(self) -> bool:
        """Whether a joint-condition threshold applies at all."""
        return self.min_joint_condition is not None

    def site_names(self, roster: List[Dict], limit: int = 2) -> List[str]:
        """Readable names for the selected sites, for filenames and logs."""
        by_id = {s['id']: s.get('name', 'Unknown') for s in roster}
        return [
            by_id.get(site_id, 'Unknown').split('(')[0].strip().replace(' ', '_')
            for site_id in list(self.site_ids)[:limit]
        ]

    def output_stem(self, roster: List[Dict], label: str, limit: int = 2) -> str:
        """
        Filename stem for this report, e.g. ``Amaralina_Star_HMH_Disposition``.

        Both report paths built this the same way from the roster; the caller
        supplies only the label that distinguishes them. Uniqueness is not
        handled here -- see core.files.reserve_unique_path.
        """
        names = self.site_names(roster, limit)
        stem = '_'.join(n for n in names if n) or 'Report'
        remaining = len(self.site_ids) - limit
        if remaining > 0:
            stem += f"_and_{remaining}_more"
        return f"{stem}_{label}"

    def with_(self, **changes) -> "ReportRequest":
        """A copy with fields replaced. Kept immutable so jobs cannot mutate it."""
        return replace(self, **changes)
