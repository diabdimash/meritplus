"""
What went into a report, counted while it is built.

A finished report used to say only that a file exists. Everything a reviewer
actually wants to know first, how many joints came back at condition 5, how many
at 4, how the inspections split between ad hoc, annual and major, was already in
memory while the workbook was written and was then thrown away.

Counting lives here rather than in the two report modules because both would
otherwise grow the same second job, and they already agree on nothing else.
Nothing in this file can influence a document: it only reads what the report is
handling anyway, and a failure to count is swallowed rather than allowed to lose
a report that has otherwise succeeded.

Two condition tallies are kept, because they answer different questions:

- **Joint condition** is the worst grade found anywhere on a joint. It is the
  disposition decision: one severe finding condemns the joint whatever else it
  scored.
- **Sub component condition** counts every assessment recorded. It says how much
  inspecting was done, not how bad the fleet is.

Grade 0 is Access Not Permitted, so it is neither the best nor the worst result.
It is the absence of one, and is coloured accordingly.
"""

from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, Iterable, List, Mapping, Optional

from core.logger import logger
from domain import catalog
from ui import palette

#: Condition grade to colour. Green for undamaged through to the critical red
#: the rest of the app uses for failure, with grey for "nobody could look".
#: The Disposition page's own scale, which ui/palette.py holds beside the
#: analytics one and explains why the two differ.
CONDITION_COLOURS = dict(palette.DISPOSITION_CONDITION)

#: Riser status shares the condition scale's shape: 0 unknown, 5 severe.
RISER_STATUS_COLOURS = dict(CONDITION_COLOURS)

#: Inspection types carry no severity, so they take neutral tints of the tool's
#: own accent rather than borrowing the damage palette.
TYPE_COLOURS = {
    'Major': '#2c5f8a',
    'Annual': '#5b8db3',
    'Ad hoc': '#93b3cc',
}

#: Merit spells these MAJOR / ANNUAL / ADHOC; these are the same three, written
#: the way they are written everywhere else in the app.
_TYPE_NAMES = {'major': 'Major', 'annual': 'Annual',
               'adhoc': 'Ad hoc', 'ad hoc': 'Ad hoc'}


@dataclass(frozen=True)
class Band:
    """
    One segment of a breakdown: what it is, how many, what colour.

    `label` is what a legend can carry, so it is a word rather than a sentence.
    `detail` is the whole of Merit's wording, shown on hovering the segment, so
    shortening the legend loses nothing.
    """
    label: str
    count: int
    colour: str
    detail: str = ''


def _grade(value) -> Optional[int]:
    """A condition grade from Merit's several spellings, or None."""
    if isinstance(value, Mapping):
        value = value.get('id')
    if value in (None, '', 'null'):
        return None
    try:
        grade = int(value)
    except (TypeError, ValueError):
        return None
    return grade if 0 <= grade <= 5 else None


def _type_name(inspection: Mapping) -> str:
    raw = str((inspection.get('type') or {}).get('name') or '').strip()
    return _TYPE_NAMES.get(raw.lower(), raw.title() or 'Unknown')


def _moment(inspection: Mapping) -> Optional[datetime]:
    """Merit sends epoch seconds on some endpoints and milliseconds on others."""
    for key in ('dateCreated', 'date', 'createdAt', 'inspectionDate'):
        raw = inspection.get(key)
        if isinstance(raw, (int, float)) and not isinstance(raw, bool) and raw > 0:
            try:
                return datetime.fromtimestamp(raw / 1000 if raw > 1e10 else raw)
            except (ValueError, OSError, OverflowError):
                continue
    return None


class ReportStatistics:
    """
    Tallies for one report.

    Fed as the report works: `add_inspection` for each search result that made
    it into the report, `add_components` for each detail sheet fetched. Both are
    safe to call with whatever Merit returned, including nothing.
    """

    def __init__(self):
        self.inspections = 0
        self.risers = set()
        self.sites = set()
        self.types = Counter()
        self.riser_statuses = Counter()
        self.joint_conditions = Counter()
        self.sub_conditions = Counter()
        self.first: Optional[datetime] = None
        self.last: Optional[datetime] = None

    # -- collecting --------------------------------------------------------

    def add_inspection(self, inspection: Mapping):
        """One inspection from a search result, as it goes into the report."""
        if not isinstance(inspection, Mapping):
            return
        self.inspections += 1
        self.types[_type_name(inspection)] += 1

        riser = inspection.get('riser') or {}
        if isinstance(riser, Mapping):
            identifier = (riser.get('id') or riser.get('serialNumber')
                          or riser.get('serialnumber'))
            if identifier:
                self.risers.add(str(identifier))
            site = riser.get('site') or riser.get('rig') or {}
            name = site.get('name') if isinstance(site, Mapping) else site
            if name:
                self.sites.add(str(name))
            status = _grade(riser.get('status'))
            if status is not None:
                self.riser_statuses[status] += 1

        when = _moment(inspection)
        if when:
            self.first = when if self.first is None else min(self.first, when)
            self.last = when if self.last is None else max(self.last, when)

    def add_components(self, components: Mapping):
        """
        Every sub component of one inspected joint.

        Records each assessment, and the joint's worst grade once. A joint with
        nothing graded contributes to neither tally rather than counting as
        undamaged.
        """
        if not isinstance(components, Mapping):
            return
        worst = None
        for component in components.values():
            if not isinstance(component, Mapping):
                continue
            for sub in (component.get('subComponents') or {}).values():
                if not isinstance(sub, Mapping):
                    continue
                grade = _grade(sub.get('condition'))
                if grade is None:
                    grade = _grade(sub.get('generalCondition'))
                if grade is None:
                    continue
                self.sub_conditions[grade] += 1
                if worst is None or grade > worst:
                    worst = grade
        if worst is not None:
            self.joint_conditions[worst] += 1

    # -- reporting ---------------------------------------------------------

    @property
    def period(self) -> str:
        """Readable span of the inspections included, e.g. 'Jan to Aug 2026'."""
        if not self.first or not self.last:
            return ''
        if self.first.year == self.last.year:
            if self.first.month == self.last.month:
                return self.first.strftime('%b %Y')
            return f"{self.first:%b} to {self.last:%b %Y}"
        return f"{self.first:%b %Y} to {self.last:%b %Y}"

    def headline(self) -> Dict[str, object]:
        """The few figures worth reading before any breakdown."""
        figures: Dict[str, object] = {}
        if self.inspections:
            figures['Inspections'] = self.inspections
        if self.risers:
            figures['Risers'] = len(self.risers)
        if self.sites:
            figures['Sites'] = len(self.sites)
        total_subs = sum(self.sub_conditions.values())
        if total_subs:
            figures['Assessments'] = total_subs
        if self.period:
            figures['Period'] = self.period
        return figures

    def breakdowns(self) -> Dict[str, List[Band]]:
        """Named distributions, in the order they are worth reading."""
        found: Dict[str, List[Band]] = {}
        joints = _condition_bands(self.joint_conditions)
        if joints:
            found['Worst grade per joint'] = joints
        subs = _condition_bands(self.sub_conditions)
        if subs:
            found['Every sub component graded'] = subs
        if self.types:
            found['Inspection type'] = [
                Band(name, count, TYPE_COLOURS.get(name, '#93b3cc'))
                for name, count in sorted(self.types.items(), key=lambda kv: -kv[1])
                if count
            ]
        statuses = _status_bands(self.riser_statuses)
        if statuses:
            found['Riser status in Merit'] = statuses
        return found

    def publish(self, job):
        """
        Attach these figures to the job, for the page to show.

        Never raises: a report that generated correctly must not be reported as
        failed because a tally went wrong.
        """
        try:
            for label, value in self.headline().items():
                job.record(label, value)
            for name, bands in self.breakdowns().items():
                job.breakdown(name, bands)
        except Exception as exc:  # pragma: no cover - defensive
            logger.warning(f"Could not attach report statistics: {exc}")


def _condition_bands(counts: Counter) -> List[Band]:
    """
    Condition grades in Merit's order.

    The severity in a word, because "3 Moderate damage or deterioration" beside
    a colour dot is mostly the same six words repeated down the legend. Merit's
    full sentence for the grade goes on the segment instead.
    """
    return [
        Band(f"{grade} {catalog.condition_short(grade) or 'Grade ' + str(grade)}",
             counts[grade], CONDITION_COLOURS[grade],
             detail=catalog.condition_name(grade))
        for grade in sorted(counts)
        if counts[grade]
    ]


def _status_bands(counts: Counter) -> List[Band]:
    return [
        Band(catalog.riser_status_name(code).title() or f"Status {code}",
             counts[code], RISER_STATUS_COLOURS.get(code, '#98a2b0'))
        for code in sorted(counts)
        if counts[code]
    ]


def components_of(detail: Mapping) -> Mapping:
    """
    The components of a getInspection response, whichever shape it arrives in.

    Every report path in this package reads ``detail['data']['inspection']``,
    and those paths generate the documents customers receive, so the wrapper is
    real. The capture in tests/fixtures/get_inspection.json has no ``data``
    wrapper, so one of the two is out of date and only a live run settles it.
    Counting must not be the thing that decides, so this accepts both and
    returns nothing rather than raising when it recognises neither.
    """
    if not isinstance(detail, Mapping):
        return {}
    body = detail.get('data') if isinstance(detail.get('data'), Mapping) else detail
    inspection = body.get('inspection') if isinstance(body, Mapping) else None
    if not isinstance(inspection, Mapping):
        return {}
    components = inspection.get('components')
    return components if isinstance(components, Mapping) else {}


def collect(inspections: Iterable[Mapping]) -> ReportStatistics:
    """Statistics for a set of inspections, without any detail sheets."""
    stats = ReportStatistics()
    for inspection in inspections or ():
        stats.add_inspection(inspection)
    return stats
