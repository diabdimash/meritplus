"""
Merit's concepts as values. Terms follow CONTEXT.md.

Every ``from_merit`` is a translation from one of Merit's response shapes,
checked against real responses in tests/fixtures/.

Merit returns the same entity differently depending on the endpoint, which is
the reason this layer exists. A riser embedded in ``getInspection`` spells its
serial number ``serialnumber`` and carries a ``site``; the same riser from
``getRiser`` spells it ``serialNumber``, carries a ``rig``, and gives its status
as a bare integer instead of an object. Nine files each guessing at that
independently is how a report ends up printing "Unknown".

Nothing in this module touches the network or the filesystem.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional

from domain import catalog


def _number(value) -> Optional[float]:
    """
    A measurement, or None where Merit sent nothing usable.

    Merit sends these as numbers, as numeric strings, and as null. None means
    nobody recorded it, which is not nought -- a riser of length nought would
    read as the shortest pup on the rig.
    """
    if value in (None, ''):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _first(source: Dict, *names: str, default=None):
    """First present, non-empty value among `names`. Merit's spelling varies."""
    for name in names:
        value = source.get(name)
        if value not in (None, '', {}, []):
            return value
    return default


def _when(value) -> Optional[datetime]:
    """An epoch in seconds or milliseconds, or None."""
    if not isinstance(value, (int, float)) or isinstance(value, bool) \
            or value <= 0:
        return None
    try:
        return datetime.fromtimestamp(value / 1000 if value > 1e10 else value)
    except (ValueError, OSError, OverflowError):
        return None


def _named(value) -> str:
    """
    A name out of a Merit reference.

    Merit is not consistent about these: ``status`` is ``{"id": 2, "name":
    "PENDING"}`` on an inspection but the bare integer ``4`` on a riser.
    Anything that is not a dict is rendered as-is rather than crashing.
    """
    if isinstance(value, dict):
        return str(value.get('name') or '').strip()
    if value in (None, ''):
        return ''
    return str(value).strip()


@dataclass(frozen=True)
class Condition:
    """
    A grade recorded against a sub-component. Higher is worse.

    Merit sends the grade as a string id (``{"id": "3"}``).
    """

    grade: int
    name: str = ''

    @classmethod
    def from_merit(cls, source: Optional[Dict]) -> Optional['Condition']:
        if not source:
            return None
        raw = source.get('id')
        # Merit has been seen nesting this key into itself; that is not a grade.
        if raw in (None, '') or isinstance(raw, dict):
            return None
        try:
            grade = int(raw)
        except (TypeError, ValueError):
            return None
        return cls(
            grade=grade,
            # Merit sends the code only; the wording lives in its catalogues.
            name=str(source.get('name') or catalog.condition_name(grade)).strip(),
        )

    def __int__(self) -> int:
        return self.grade

    def at_least(self, threshold: int) -> bool:
        return self.grade >= threshold

    @property
    def summary(self) -> str:
        """Short wording, e.g. "Moderate damage or deterioration"."""
        return catalog.condition_summary(self.grade)

    @property
    def access_not_permitted(self) -> bool:
        """
        Grade 0 means nobody could reach the sub-component.

        It is not the mildest grade despite being the lowest number, so a
        caller ranking by severity has to ask rather than assume.
        """
        return catalog.is_access_not_permitted(self.grade)


@dataclass(frozen=True)
class SubComponent:
    """A named part of a component; the level conditions are recorded at."""

    name: str
    component: str
    condition: Optional[Condition] = None
    attachments: List[Dict] = field(default_factory=list)
    notes: str = ''
    #: Everything else Merit recorded about this part, as sent: surface finish
    #: per zone, dimensional readings at nought and ninety degrees, seal
    #: dimensions, thread and cam conditions, whether a repair was done.
    #:
    #: Kept whole rather than parsed field by field because the shape differs
    #: by part -- a main tube box carries a locking dog profile a choke line
    #: has never heard of -- and because parsing only the known fields is how
    #: everything else came to be silently dropped.
    recorded: Dict = field(default_factory=dict)

    IMAGE_SUFFIXES = ('.jpg', '.jpeg', '.png', '.bmp', '.gif')

    @classmethod
    def from_merit(cls, component: str, key: str, source: Dict) -> 'SubComponent':
        # Merit sends the grade under either key, depending on the inspection.
        condition = (Condition.from_merit(source.get('generalCondition'))
                     or Condition.from_merit(source.get('condition')))
        return cls(
            # "Riser Hardware" rather than the key "ariserHardware".
            name=str(source.get('name') or key),
            component=component,
            condition=condition,
            attachments=list(source.get('attachments') or []),
            notes=str(source.get('notes') or '').strip(),
            recorded={key: value for key, value in (source or {}).items()
                      if key not in ('name', 'notes', 'attachments',
                                     'condition', 'generalCondition',
                                     'filesToSave')},
        )

    @property
    def grade(self) -> int:
        """
        The recorded grade, or 0 when none was recorded.

        Beware that 0 is also a real grade meaning "Access Not Permitted", so
        this alone cannot distinguish "not inspected" from "not reachable" --
        ask `was_graded` or `access_not_permitted`.
        """
        return self.condition.grade if self.condition else 0

    @property
    def was_graded(self) -> bool:
        """Whether Merit recorded any condition at all."""
        return self.condition is not None

    @property
    def access_not_permitted(self) -> bool:
        """Graded, but graded as unreachable."""
        return self.condition is not None and self.condition.access_not_permitted

    @property
    def photographs(self) -> List[Dict]:
        """
        Attachments that are images, judged by file extension.

        Not every attachment is a photograph -- inspection PDFs are filed here
        too, and embedding one in a workbook would fail.
        """
        return [
            a for a in self.attachments
            if str(a.get('originalFilename', '')).lower().endswith(self.IMAGE_SUFFIXES)
        ]


@dataclass(frozen=True)
class Riser:
    """
    One section of drilling riser -- the thing inspected and certified.

    Merit returns risers in two shapes that do not agree (see tests/fixtures/):

    - embedded in getInspection: ``serialnumber`` lowercase, carries ``site``,
      no ``jointNumber``
    - from getRiser: ``serialNumber`` camelCase, has ``jointNumber``, carries
      ``rig`` instead of ``site``, and ``status`` is an integer

    Fields are limited to those observed in a real response.
    """

    id: str
    joint_number: str = ''
    serial_number: str = ''
    #: Merit sends `buoyancy` as a flag, not a rating. The rating printed on a
    #: COS letter ("8000") comes from the certificate data, not from here.
    has_buoyancy: bool = False
    #: The rig this riser sits on. getInspection calls it `site`, getRiser calls
    #: it `rig`; the glossary calls both a Site.
    site_name: str = ''
    account: str = ''
    #: Severity of the riser's condition -- NONE..SEVERE, not a lifecycle state.
    status: str = ''
    #: Overall length in feet. A joint shorter than about ninety feet is a
    #: pup -- a short filler joint, carrying no buoyancy -- and length is the
    #: only field that says so outright. Not on the riser search row, so it is
    #: None until a detail has been read.
    length: Optional[float] = None
    #: Nominal bore in inches, e.g. 21.
    nominal_diameter: Optional[float] = None
    #: Present on getRiser, null in every sample seen so far.
    water_depth: str = ''
    material: str = ''
    manufacturer: str = ''
    model: str = ''
    exterior_coating: str = ''
    interior_coating: str = ''
    #: Where it is in its life -- Active, Preserved, In Repair, Scrapped, Not
    #: in Program. Not the same thing as `status`, which is how damaged it is.
    state: str = ''
    # The detail's (getRiser), not the search row's.
    wall_thickness: Optional[float] = None
    flange_od: Optional[float] = None
    dry_weight: Optional[float] = None
    wet_days: Optional[float] = None
    preservation_days: Optional[float] = None
    buoyancy_modules: Optional[float] = None
    buoyancy_manufacturer: str = ''
    monitoring_system: str = ''
    in_transit: Optional[bool] = None
    date_assigned: Optional[datetime] = None
    rfid1: str = ''
    rfid2: str = ''
    tag1: str = ''
    tag2: str = ''

    @staticmethod
    def _status(raw) -> str:
        """
        A riser's severity, which Merit sends three ways: a bare code, a
        named reference, and -- embedded in a search row -- `{"id": 3}` with
        no name at all, which read as blank.
        """
        if isinstance(raw, dict):
            return _named(raw) or catalog.riser_status_name(raw.get('id'))
        return catalog.riser_status_name(raw)

    @classmethod
    def from_merit(cls, source: Optional[Dict]) -> Optional['Riser']:
        if not source:
            return None
        return cls(
            id=str(source.get('id', '')),
            joint_number=str(_first(source, 'jointNumber', 'jointnumber',
                                    default='')).strip(),
            # Genuinely both, depending on the endpoint. Not a typo.
            serial_number=str(_first(source, 'serialNumber', 'serialnumber',
                                     default='')).strip(),
            has_buoyancy=source.get('buoyancy') == 1,
            length=_number(source.get('length')),
            nominal_diameter=_number(source.get('nominalDiameter')),
            site_name=_named(_first(source, 'site', 'rig')),
            account=_named(source.get('account')),
            # A riser's status is a severity code, not an object with a name.
            status=cls._status(source.get('status')),
            state=catalog.riser_state_name(source.get('riserState')),
            water_depth=str(source.get('waterDepth') or '').strip(),
            material=catalog.name_of('RiserMaterial', source.get('riserMaterial')),
            manufacturer=catalog.name_of(
                'Manufacturers', _first(source, 'riserManufacturer', 'manufacturer')),
            model=catalog.name_of('ManufacturerModels', source.get('riserModel')),
            exterior_coating=catalog.name_of('ExteriorCoating', source.get('exteriorCoating')),
            interior_coating=catalog.name_of('InteriorCoating', source.get('interiorCoating')),
            wall_thickness=_number(source.get('wallThickness')),
            flange_od=_number(source.get('flangeOd')),
            dry_weight=_number(source.get('dryWeight')),
            wet_days=_number(source.get('wetDaysTotal')),
            preservation_days=_number(source.get('preservationDaysTotal')),
            buoyancy_modules=_number(source.get('numberOfBuoyancyModules')),
            buoyancy_manufacturer=catalog.name_of(
                'BuoyancyManufacturer', source.get('buoyancyManufacturer')),
            monitoring_system=catalog.name_of(
                'MonitoringSystems', source.get('monitoringSystem')),
            in_transit=source.get('inTransit') if isinstance(
                source.get('inTransit'), bool) else None,
            date_assigned=_when(source.get('dateAssigned')),
            rfid1=str(source.get('rfid1') or '').strip(),
            rfid2=str(source.get('rfid2') or '').strip(),
            tag1=str(source.get('tagDescription1') or '').strip(),
            tag2=str(source.get('tagDescription2') or '').strip(),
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
    created_by: str = ''
    sub_components: List[SubComponent] = field(default_factory=list)
    confirmed_by: str = ''
    #: Whether the riser was inspected in preservation. The detail's.
    preserved: Optional[bool] = None

    #: Merit has used all of these for the inspection date, as epoch numbers or
    #: ISO strings. Ported from the working filter in the HMH report.
    DATE_FIELDS = ('dateCreated', 'date', 'createdAt', 'inspectionDate')

    @classmethod
    def from_merit(cls, source: Dict) -> 'Inspection':
        """
        Parse an inspection out of whichever envelope Merit used.

        getInspection returns ``{"inspection": {...}}``; some call sites see it
        wrapped again as ``{"data": {"inspection": {...}}}``; a search result is
        bare. Callers should not have to know which they hold.
        """
        body = source
        if isinstance(body.get('data'), dict):
            body = body['data']
        if isinstance(body.get('inspection'), dict):
            body = body['inspection']

        return cls(
            id=str(body.get('id', '')),
            riser=Riser.from_merit(body.get('riser')),
            type=InspectionType.of(_named(body.get('type'))),
            status=_named(body.get('status')).upper(),
            created_by=str(body.get('createdBy') or '').strip(),
            confirmed_by=str(body.get('confirmedBy') or '').strip(),
            preserved=body.get('preserved') if isinstance(
                body.get('preserved'), bool) else None,
            date=cls._date(body),
            sub_components=cls._sub_components(body.get('components') or {}),
        )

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
        """
        Flatten components into their sub-components.

        Both levels carry a readable ``name`` beside their key -- "Box-End" for
        ``box``, "Riser Hardware" for ``ariserHardware`` -- and that is what
        belongs in a report, so the key is only a fallback.
        """
        found = []
        for component_key, component in components.items():
            component = component or {}
            component_name = str(component.get('name') or component_key)
            for sub_key, sub in (component.get('subComponents') or {}).items():
                found.append(SubComponent.from_merit(component_name, sub_key, sub or {}))
        return found

    @property
    def is_confirmed(self) -> bool:
        return self.status == 'CONFIRMED'

    @property
    def graded(self) -> List[SubComponent]:
        """The parts a condition was recorded for, reachable or not."""
        return [s for s in self.sub_components if s.was_graded]

    @property
    def parts_graded(self) -> Optional[int]:
        """How many parts were graded; None where the detail is not read."""
        return len(self.graded) if self.sub_components else None

    @property
    def worst_grade(self) -> Optional[int]:
        """The worst condition grade found, 1-5, unreachable parts aside."""
        grades = [s.grade for s in self.graded if not s.access_not_permitted]
        return max(grades) if grades else None

    @property
    def worst_condition(self) -> str:
        return catalog.condition_name(self.worst_grade) \
            if self.worst_grade is not None else ''

    @property
    def parts_moderate_or_worse(self) -> Optional[int]:
        """Parts graded 3 or worse -- the ones a disposition looks at."""
        if not self.sub_components:
            return None
        return sum(1 for s in self.graded
                   if not s.access_not_permitted and s.grade >= 3)

    @property
    def parts_not_reachable(self) -> Optional[int]:
        if not self.sub_components:
            return None
        return sum(1 for s in self.graded if s.access_not_permitted)

    @property
    def repairs(self) -> Optional[int]:
        """Parts recorded as repaired during this inspection."""
        if not self.sub_components:
            return None
        return sum(1 for s in self.sub_components
                   if s.recorded.get('repairPerformed') is True)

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
            account=_named(source.get('account')) or str(source.get('account', '')).strip(),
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
