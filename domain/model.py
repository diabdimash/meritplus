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

from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Any, Dict, List, Optional

from domain import catalog, recorded as recorded_values
from domain.moments import first_moment, moment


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


def _code(value) -> Optional[int]:
    """
    A catalogue code, sent bare or as ``{"id": n}``; None where there is none.

    A riser's `status` is the bare ``4`` from getRiser and ``{"id": 3}`` on a
    search row, so asking which it is belongs here and not at each caller.
    """
    if isinstance(value, dict):
        value = value.get('id')
    if value in (None, '') or isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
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
    #: Whether its inspection was an annual, which records some readings
    #: under the same keys as a major but means something else by them --
    #: see domain.recorded.MAJOR_WORDS. Set by the inspection it is in.
    annual: bool = True
    #: Merit's keys for it and its component -- `zndt` under `mainTube` --
    #: beside the names above, which are what a person reads ("NDT",
    #: "Main-Tube"). A tool that writes back to one place on the record
    #: finds it by these, because they are what the record is keyed by.
    key: str = ''
    component_key: str = ''

    IMAGE_SUFFIXES = ('.jpg', '.jpeg', '.png', '.bmp', '.gif')

    @classmethod
    def from_merit(cls, component: str, key: str, source: Dict,
                   component_key: str = '') -> 'SubComponent':
        # Merit sends the grade under either key, depending on the inspection.
        condition = (Condition.from_merit(source.get('generalCondition'))
                     or Condition.from_merit(source.get('condition')))
        return cls(
            key=str(key or ''),
            component_key=str(component_key or ''),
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

    # -- for a report, a row of which is one part ------------------------

    @property
    def end(self) -> str:
        """Which end of the joint: Box end, Main tube, Pin end."""
        said = ''.join(c for c in self.component.lower() if c.isalnum())
        return {'boxend': 'Box end', 'box': 'Box end',
                'maintube': 'Main tube', 'pinend': 'Pin end',
                'pin': 'Pin end'}.get(said, self.component)

    @property
    def label(self) -> str:
        """The part where it is: "Box end › Choke Line"."""
        return f'{self.end}{recorded_values.STEP}{self.name}'

    @property
    def grade_number(self) -> Optional[int]:
        """The grade, or None where none was recorded -- never a made-up 0."""
        return self.condition.grade if self.condition else None

    @property
    def condition_name(self) -> str:
        return catalog.condition_name(self.condition.grade) \
            if self.condition else ''

    @property
    def repaired(self) -> Optional[bool]:
        held = self.recorded.get('repairPerformed')
        return held if isinstance(held, bool) else None

    @property
    def post_repair_grade(self) -> Optional[int]:
        if not self.repaired:
            return None
        held = recorded_values.grade_of(self.recorded.get('postRepairCondition'))
        return held if isinstance(held, int) else None

    @property
    def repair_notes(self) -> str:
        return str(self.recorded.get('repairNotes') or '').strip() \
            if self.repaired else ''

    @property
    def inspected_by(self) -> str:
        held = self.recorded.get('inspector')
        return str(held.get('inspectedBy') or '').strip() \
            if isinstance(held, dict) else ''

    @property
    def qualifications(self) -> str:
        held = self.recorded.get('inspector')
        return str(held.get('qualifications') or '').strip() \
            if isinstance(held, dict) else ''

    @property
    def photo_count(self) -> int:
        return len(self.photographs)

    @property
    def readings(self) -> 'recorded_values.Readings':
        """Its top-level recorded values by Merit's key, for a column."""
        return recorded_values.Readings(self.recorded)

    @property
    def manual_ndt(self) -> str:
        """The manual NDT (LP) test, Passed or Failed; blank where not done."""
        held = self.recorded.get('lP')
        return ('Passed' if held else 'Failed') if isinstance(held, bool) \
            else ''

    @property
    def everything(self) -> Dict[str, Any]:
        """
        Every value recorded on it, one path a value -- the column that
        becomes as many columns as the run finds. Grade and notes first,
        since every part has them and they are what is looked for.
        """
        out: Dict[str, Any] = {}
        if self.condition is not None:
            out['Condition'] = self.condition.grade
        if self.notes:
            out['Notes'] = self.notes
        out.update(self._laid_flat(self.recorded))
        return out

    def block(self, *keys: str) -> Dict[str, Any]:
        """
        One block of readings laid flat, "Surface finish › Pitting › A" --
        the recorded keys named, and nothing else.
        """
        return self._laid_flat({key: self.recorded[key] for key in keys
                                if key in self.recorded})

    def rest(self, named) -> Dict[str, Any]:
        """
        What is recorded beyond the keys in `named` -- the ones a report
        already has columns of their own for -- so that no value is in a
        sheet twice.
        """
        named = set(named)
        return self._laid_flat({key: value for key, value
                                in self.recorded.items() if key not in named})

    def _laid_flat(self, recorded: Dict) -> Dict[str, Any]:
        return recorded_values.flat(recorded, bool(self.repaired),
                                    annual=self.annual)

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

    Merit returns risers in more shapes than one, and they do not agree (see
    tests/fixtures/):

    - embedded in getInspection: ``serialnumber`` lowercase, carries ``site``,
      no ``jointNumber``
    - from getRiser: ``serialNumber`` camelCase, has ``jointNumber``, carries
      ``rig`` instead of ``site``, and ``status`` is an integer
    - a searchRisers row: camelCase like getRiser and carrying ``rig``, but
      ``status`` is ``{"id": n}`` with no name, the certificate's dates sit
      on the row itself, and the next inspection is under ``assessment``
    - embedded in a searchInspections or searchAssessments row: camelCase,
      carries ``site``, ``status`` as ``{"id": n}`` and ``riserState`` bare

    One parser for all of them, so that a feature holding any of these rows
    asks for a joint number rather than knowing which spelling it was given.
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
    #: `status` as Merit's code, 0..5, beside the name above. What the
    #: dashboard sorts, counts and colours by.
    status_code: Optional[int] = None
    #: `state` as Merit's code, 0..5. On a riser embedded in an inspection or
    #: assessment row it is `riserState`; a searchRisers row carries it only
    #: inside `assessment`, as the state the latest assessment left it in.
    state_code: Optional[int] = None
    #: The rig's id, where the shape names one -- it is how a row read for
    #: several rigs at once is put back on the right one.
    site_id: str = ''
    # The searchRisers row's. getRiser holds the same certificate dates on
    # its `attachment`, which is a library document and is read as one
    # (domain.library), so they are not taken from there.
    certificate_issued: Optional[datetime] = None
    certificate_expires: Optional[datetime] = None
    #: When the next inspection falls due, and of what kind ("Annual",
    #: "Major"), as the latest assessment set them.
    next_inspection: Optional[datetime] = None
    next_inspection_type: str = ''

    @property
    def water_depth_feet(self) -> Optional[float]:
        """
        The water depth as a number of feet, or None where Merit holds none.

        What a certificate's buoyancy rating is written from. `water_depth`
        stays the text Merit sent, for showing as it is.
        """
        return _number(self.water_depth)

    @property
    def label(self) -> str:
        """What a person would call it: its joint number, else its serial."""
        return self.joint_number or self.serial_number or self.id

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
        if not source or not isinstance(source, dict):
            return None
        where =_first(source, 'site', 'rig')
        assessed = source.get('assessment') if isinstance(
            source.get('assessment'), dict) else {}
        state = _code(source.get('riserState'))
        if state is None:
            state = _code(assessed.get('riserState'))
        return cls(
            id=str(source.get('id') or ''),
            joint_number=str(_first(source, 'jointNumber', 'jointnumber',
                                    default='')).strip(),
            # Genuinely both, depending on the endpoint. Not a typo.
            serial_number=str(_first(source, 'serialNumber', 'serialnumber',
                                     default='')).strip(),
            has_buoyancy=source.get('buoyancy') == 1,
            length=_number(source.get('length')),
            nominal_diameter=_number(source.get('nominalDiameter')),
            site_name=_named(where),
            site_id=str(where.get('id') or '').strip()
            if isinstance(where, dict) else '',
            account=_named(source.get('account')),
            # A riser's status is a severity code, not an object with a name.
            status=cls._status(source.get('status')),
            status_code=_code(source.get('status')),
            state=catalog.riser_state_name(state),
            state_code=state,
            certificate_issued=moment(source.get('certificateIssueDate')),
            certificate_expires=moment(source.get('certificateExpirationDate')),
            next_inspection=moment(assessed.get('nextInspectionDate')),
            next_inspection_type=_named(assessed.get('nextInspectionType')),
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
            date_assigned=moment(source.get('dateAssigned')),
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
    #: Why it was rejected, in Merit's words, and what the rejection said.
    #: The detail's; blank on a record nobody rejected.
    rejection_reason: str = ''
    rejection_notes: str = ''
    #: The type as Merit's code -- 1 Major, 2 Annual, 3 Ad hoc -- sent as
    #: ``{"id": 3, "name": "Ad Hoc"}`` or bare. `type` above is read from
    #: the name; this is for a caller that has to send the code back.
    type_code: Optional[int] = None

    #: Merit has used all of these for the inspection date, as epoch numbers or
    #: ISO strings. Ported from the working filter in the HMH report;
    #: `submittedDate` last, from the list the NDT filing and core's
    #: inspection search read, so moving them onto this one dropped nothing.
    DATE_FIELDS = ('dateCreated', 'date', 'createdAt', 'inspectionDate',
                   'submittedDate')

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
            id=str(body.get('id') or ''),
            riser=Riser.from_merit(body.get('riser')),
            type=InspectionType.of(_named(body.get('type'))),
            type_code=_code(body.get('type')),
            status=_named(body.get('status')).upper(),
            created_by=str(body.get('createdBy') or '').strip(),
            confirmed_by=str(body.get('confirmedBy') or '').strip(),
            preserved=body.get('preserved') if isinstance(
                body.get('preserved'), bool) else None,
            rejection_reason=_named(body.get('rejectionReason')),
            rejection_notes=str(body.get('rejectionNotes') or '').strip(),
            date=cls.date_of(body),
            sub_components=cls._sub_components(
                body.get('components') or {},
                annual=InspectionType.of(_named(body.get('type')))
                == InspectionType.ANNUAL),
        )

    @classmethod
    def date_of(cls, body: Dict) -> Optional[datetime]:
        """
        An inspection's date, from a search row or a detail alike.

        Public so that a caller holding only the row -- a report counting
        dates as it goes, the COS roster finding each joint's last
        inspection -- reads the same date this would have parsed, rather
        than a copy of the field list that drifts. Read by
        domain.moments, so milliseconds are a date and an ISO string
        ending in Z is a naive one, like every other date in the app.
        """
        return first_moment(body, cls.DATE_FIELDS)

    @staticmethod
    def _sub_components(components: Dict[str, Any],
                        annual: bool = True) -> List[SubComponent]:
        """
        Flatten components into their sub-components.

        Both levels carry a readable ``name`` beside their key -- "Box-End" for
        ``box``, "Riser Hardware" for ``ariserHardware`` -- and that is what
        belongs in a report, so the key is only a fallback.
        """
        found = []
        if not isinstance(components, dict):
            return found
        for component_key, component in components.items():
            component = component or {}
            if not isinstance(component, dict):
                continue
            component_name = str(component.get('name') or component_key)
            subs = component.get('subComponents') or {}
            if not isinstance(subs, dict):
                continue
            for sub_key, sub in subs.items():
                sub = sub or {}
                if not isinstance(sub, dict):
                    continue
                found.append(replace(
                    SubComponent.from_merit(component_name, sub_key, sub,
                                            component_key=component_key),
                    annual=annual))
        return found

    @property
    def is_confirmed(self) -> bool:
        return self.status == 'CONFIRMED'

    @property
    def parts(self) -> List[SubComponent]:
        """
        Its parts, box end first, then the main tube, then the pin end --
        the order an inspector walks a joint and the viewer shows it --
        and in Merit's own order within each.
        """
        order = {'boxend': 0, 'box': 0, 'maintube': 1, 'pinend': 2, 'pin': 2}

        def rank(pair):
            at, part = pair
            said = ''.join(c for c in part.component.lower() if c.isalnum())
            return (order.get(said, 3), at)
        return [part for _, part in sorted(enumerate(self.sub_components),
                                           key=rank)]

    @property
    def every_part(self) -> Dict[str, Any]:
        """
        Every value on every part, "Box end › Choke Line › Condition" --
        the column that becomes a column per part per field the run finds,
        for a report of one row per inspection.
        """
        out: Dict[str, Any] = {}
        for part in self.parts:
            for label, value in part.everything.items():
                out[f'{part.label}{recorded_values.STEP}{label}'] = value
        return out

    @property
    def part_grades(self) -> Dict[str, Any]:
        """
        Each graded part's grade by where it is, "Box end › Choke Line" --
        for one row an inspection, a column per part rather than one grade
        that could be any end's.
        """
        return {part.label: part.grade for part in self.parts
                if part.was_graded}

    def worst_at(self, end: str) -> Optional[int]:
        """The worst grade at one end -- Box end, Main tube, Pin end."""
        grades = [s.grade for s in self.graded
                  if s.end == end and not s.access_not_permitted]
        return max(grades) if grades else None

    @property
    def box_worst_grade(self) -> Optional[int]:
        return self.worst_at('Box end')

    @property
    def main_tube_worst_grade(self) -> Optional[int]:
        return self.worst_at('Main tube')

    @property
    def pin_worst_grade(self) -> Optional[int]:
        return self.worst_at('Pin end')

    @property
    def worst_parts(self) -> str:
        """Where the worst grade was found: "Box end › Choke Line"."""
        worst = self.worst_grade
        if worst is None:
            return ''
        return '; '.join(part.label for part in self.parts
                         if part.was_graded and part.grade == worst
                         and not part.access_not_permitted)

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
