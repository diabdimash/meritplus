"""
Merit's concepts as values. Terms follow CONTEXT.md.

Every ``from_merit`` is a translation from one of Merit's response shapes. They
are deliberately forgiving, because Merit is inconsistent in places: a
sub-component's grade arrives as ``generalCondition`` or ``condition``, and a
serial number has been seen as both ``serialNumber`` and ``serialnumber``.
Settling that once, here, is the point of the layer.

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
    """

    id: str
    joint_number: str = ''
    serial_number: str = ''
    riser_type: str = ''
    buoyancy_rating: str = ''

    @classmethod
    def from_merit(cls, source: Optional[Dict]) -> Optional['Riser']:
        if not source:
            return None
        return cls(
            id=str(_first(source, 'id', default='')),
            joint_number=str(_first(source, 'jointNumber', 'jointnumber', default='')).strip(),
            # Both spellings have been observed in the wild; settled here rather
            # than guessed at each call site.
            serial_number=str(_first(source, 'serialNumber', 'serialnumber', default='')).strip(),
            riser_type=str(_first(source, 'type', 'riserType', default='')).strip(),
            buoyancy_rating=str(_first(source, 'buoyancyRating', 'buoyancy', default='')).strip(),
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
            sub_components=cls._sub_components(body.get('components') or {}),
        )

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
