"""
Merit's concepts as values. Terms follow CONTEXT.md.

Every ``from_merit`` is a translation from one of Merit's response shapes.

These were derived from the code that consumes Merit -- not from captured
responses, which do not exist in this repo. Fields are therefore limited to
those the working code is observed to read. Where Merit genuinely is
inconsistent, that is settled here: a sub-component's grade arrives as
``generalCondition`` or ``condition`` depending on the inspection.

Nothing in this module touches the network or the filesystem.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional


def _first(source: Dict, *names: str, default=None):
    """First present, non-empty value among `names`. Merit's spelling varies."""
    for name in names:
        value = source.get(name)
        if value not in (None, '', {}, []):
            return value
    return default


@dataclass(frozen=True)
class Condition:
    """A 0-5 grade recorded against a sub-component. Higher is worse."""

    grade: int
    name: str = ''

    @classmethod
    def from_merit(cls, source: Optional[Dict]) -> Optional['Condition']:
        if not source:
            return None
        raw = source.get('id')
        if raw in (None, ''):
            return None
        try:
            return cls(grade=int(raw), name=str(source.get('name', '')).strip())
        except (TypeError, ValueError):
            return None

    def __int__(self) -> int:
        return self.grade

    def at_least(self, threshold: int) -> bool:
        return self.grade >= threshold


@dataclass(frozen=True)
class SubComponent:
    """A named part of a component; the level conditions are recorded at."""

    name: str
    component: str
    condition: Optional[Condition] = None
    attachments: List[Dict] = field(default_factory=list)

    IMAGE_SUFFIXES = ('.jpg', '.jpeg', '.png', '.bmp', '.gif')

    @classmethod
    def from_merit(cls, component: str, name: str, source: Dict) -> 'SubComponent':
        # Merit sends the grade under either key, depending on the inspection.
        condition = (Condition.from_merit(source.get('generalCondition'))
                     or Condition.from_merit(source.get('condition')))
        return cls(
            name=name,
            component=component,
            condition=condition,
            attachments=list(source.get('attachments') or []),
        )

    @property
    def grade(self) -> int:
        return self.condition.grade if self.condition else 0

    @property
    def photographs(self) -> List[Dict]:
        """Attachments that are images, judged by file extension."""
        return [
            a for a in self.attachments
            if str(a.get('originalFilename', '')).lower().endswith(self.IMAGE_SUFFIXES)
        ]


@dataclass(frozen=True)
class Riser:
    """
    One section of drilling riser -- the thing inspected and certified.

    Merit calls this a `riser` and hangs a `jointNumber` off it. The joint
    number is its position in a string; the serial number identifies the
    physical riser for life.

    Fields here are only those the working code is observed to read. Anything
    Merit may also send but nothing consumes is deliberately absent rather than
    guessed at -- an invented field that silently reads None is worse than no
    field at all.
    """

    id: str
    joint_number: str = ''
    serial_number: str = ''
    #: Merit sends `buoyancy` as a flag, not a rating. The rating printed on a
    #: COS letter ("8000") comes from the Excel input, not from here.
    has_buoyancy: bool = False
    water_depth: str = ''
    site_name: str = ''
    status: str = ''

    @classmethod
    def from_merit(cls, source: Optional[Dict]) -> Optional['Riser']:
        if not source:
            return None
        return cls(
            id=str(source.get('id', '')),
            joint_number=str(source.get('jointNumber', '')).strip(),
            # Merit sends camelCase. The lowercase spelling appears once in the
            # codebase, in a method with no callers, and reads a key that does
            # not exist -- tolerated here so that mistake cannot be repeated.
            serial_number=str(_first(source, 'serialNumber', 'serialnumber',
                                     default='')).strip(),
            has_buoyancy=source.get('buoyancy') == 1,
            water_depth=str(source.get('waterDepth', '')).strip(),
            site_name=str((source.get('site') or {}).get('name', '')).strip(),
            status=str((source.get('status') or {}).get('name', '')).strip(),
        )


class InspectionType:
    """The kinds of inspection Merit records."""

    AD_HOC = 'adhoc'
    ANNUAL = 'annual'
    MAJOR = 'major'

    @staticmethod
    def of(raw: str) -> str:
        text = (raw or '').lower()
        if 'annual' in text:
            return InspectionType.ANNUAL
        if 'major' in text:
            return InspectionType.MAJOR
        # Unknown types are treated as ad hoc, matching existing behaviour.
        return InspectionType.AD_HOC


@dataclass(frozen=True)
class Inspection:
    """One recorded examination of a riser."""

    id: str
    riser: Optional[Riser] = None
    date: Optional[datetime] = None
    type: str = InspectionType.AD_HOC
    status: str = ''
    sub_components: List[SubComponent] = field(default_factory=list)

    @classmethod
    def from_merit(cls, source: Dict) -> 'Inspection':
        """Parse a search result, or the `data.inspection` of a detail response."""
        body = source
        if 'data' in source and isinstance(source.get('data'), dict):
            body = source['data'].get('inspection', source)

        return cls(
            id=str(body.get('id', '')),
            riser=Riser.from_merit(body.get('riser')),
            type=InspectionType.of((body.get('type') or {}).get('name', '')),
            status=str((body.get('status') or {}).get('name', '')).upper(),
            date=cls._date(body),
            sub_components=cls._sub_components(body.get('components') or {}),
        )

    #: Merit has used all of these for the inspection date, as epoch numbers or
    #: ISO strings. Ported from the working filter in the HMH report.
    DATE_FIELDS = ('dateCreated', 'date', 'createdAt', 'inspectionDate')

    @classmethod
    def _date(cls, body: Dict) -> Optional[datetime]:
        for name in cls.DATE_FIELDS:
            raw = body.get(name)
            if raw in (None, ''):
                continue
            try:
                if isinstance(raw, (int, float)):
                    return datetime.fromtimestamp(raw)
                if isinstance(raw, str):
                    return datetime.fromisoformat(raw.replace('Z', '+00:00'))
            except (ValueError, OSError, OverflowError):
                continue
        return None

    @staticmethod
    def _sub_components(components: Dict[str, Any]) -> List[SubComponent]:
        found = []
        for component_name, component in components.items():
            for sub_name, sub in ((component or {}).get('subComponents') or {}).items():
                found.append(SubComponent.from_merit(component_name, sub_name, sub))
        return found

    @property
    def is_confirmed(self) -> bool:
        return self.status == 'CONFIRMED'

    def sub_components_at_least(self, threshold: int) -> List[SubComponent]:
        return [s for s in self.sub_components if s.grade >= threshold]


@dataclass(frozen=True)
class Account:
    """The customer that owns a site."""

    id: str
    name: str


@dataclass(frozen=True)
class Site:
    """A rig, as Merit knows it."""

    id: str
    name: str
    account: str = ''
    account_id: str = ''

    @classmethod
    def from_merit(cls, source: Dict) -> 'Site':
        return cls(
            id=str(source.get('id', '')),
            name=str(source.get('name', '')).strip(),
            account=str(source.get('account', '')).strip(),
            account_id=str(source.get('account_id', '')),
        )

    @property
    def label(self) -> str:
        """How this site is shown in a picker."""
        return f"{self.name} ({self.account})" if self.account else self.name

    @property
    def short_name(self) -> str:
        """Name without a parenthesised suffix, for filenames."""
        return self.name.split('(')[0].strip().replace(' ', '_')
