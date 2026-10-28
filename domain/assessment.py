"""
Assessments: the judgement made about a riser from its inspection history.

Where an Inspection records what was found, an Assessment records what was
decided -- how much life is left, when the riser must next be looked at, and
whether it may keep running.

Merit flattens two collections into field names here. Per-part anomalies arrive
as ``chokeLineBoxAnomaly``, ``chokeLinePinAnomaly``, ``chokeLineRemainingLife``
and the same triple for five other parts; welds arrive as ``weldACondition`` and
``weldALife`` for A, B and C. Eighteen and six flat keys respectively, for what
are really two lists. They are gathered back into lists here so a caller can
iterate rather than name every field.

Several values are bare integers whose meanings Merit does not send -- `status`,
`riserState`, `presentRiserStatus`, `auxLinesStatus`, `nextInspectionType`,
`zoneAssessedAgainst`. They are kept as integers rather than guessed at; see
CONTEXT.md.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional

from domain import catalog
from domain.model import Inspection, Riser, _named

#: The parts Merit records a box/pin anomaly against, keyed as they appear.
ANOMALY_PARTS = (
    ('chokeLine', 'Choke Line'),
    ('hydraulicLine1', 'Hydraulic Line 1'),
    ('hydraulicLine2', 'Hydraulic Line 2'),
    ('killLine', 'Kill Line'),
    ('mainTube', 'Main Tube'),
    ('mudBoost', 'Mud Boost'),
)

WELDS = ('A', 'B', 'C')


def _epoch(value) -> Optional[datetime]:
    """A Merit timestamp. Assessment dates are epoch seconds."""
    if value in (None, ''):
        return None
    try:
        return datetime.fromtimestamp(float(value))
    except (TypeError, ValueError, OSError, OverflowError):
        return None


def _number(value) -> Optional[float]:
    if value in (None, ''):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _int(value) -> Optional[int]:
    # A search row sends a code as {"id": 3, "name": "CONFIRMED"} where the
    # detail sends the bare 3. Read as a number, the dict came out None, and
    # every searched assessment had no status -- so "where the status is
    # Confirmed" matched nothing on any rig.
    if isinstance(value, dict):
        value = value.get('id')
    if value in (None, ''):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


@dataclass(frozen=True)
class Anomaly:
    """The condition found at each end of one part, and its remaining life."""

    part: str
    box: Optional[int] = None
    pin: Optional[int] = None
    remaining_life: Optional[float] = None

    @property
    def worst(self) -> Optional[int]:
        """The worse of the two ends, which is what drives a decision."""
        grades = [g for g in (self.box, self.pin) if g is not None]
        return max(grades) if grades else None

    @property
    def severity(self) -> str:
        """None / Slight / Moderate / Fail. A 1-4 scale, not the condition 0-5."""
        return catalog.anomaly_name(self.worst)

    @property
    def box_severity(self) -> str:
        return catalog.anomaly_name(self.box)

    @property
    def pin_severity(self) -> str:
        return catalog.anomaly_name(self.pin)

    @property
    def has_failed(self) -> bool:
        return catalog.anomaly_name(self.worst) == 'Fail'

    @property
    def is_recorded(self) -> bool:
        return self.worst is not None


@dataclass(frozen=True)
class Weld:
    """A weld's condition and remaining life. A, B or C."""

    name: str
    condition: Optional[int] = None
    life: Optional[float] = None

    @property
    def is_recorded(self) -> bool:
        return self.condition is not None or self.life is not None


@dataclass(frozen=True)
class AssetSummary:
    """
    Service history behind an assessment: what the riser has been through.

    Merit sends these in PascalCase, unlike every other response.
    """

    days_wet: Optional[int] = None
    zone_days: List[int] = field(default_factory=list)
    avg_mud_weight: Optional[float] = None
    max_mud_weight: Optional[float] = None
    avg_max_wave_height: Optional[float] = None
    max_max_wave_height: Optional[float] = None
    avg_wave_period: Optional[float] = None
    max_wave_period: Optional[float] = None
    avg_max_riser_angle: Optional[float] = None
    max_max_riser_angle: Optional[float] = None
    minimum_life_remaining_fatigue: Optional[float] = None
    minimum_life_remaining_gml: Optional[float] = None

    @classmethod
    def from_merit(cls, source: Optional[Dict]) -> Optional['AssetSummary']:
        if not source:
            return None
        return cls(
            days_wet=_int(source.get('DaysWet')),
            zone_days=[d for d in (source.get('ZoneDays') or []) if d is not None],
            avg_mud_weight=_number(source.get('AvgMudWeight')),
            max_mud_weight=_number(source.get('MaxMudWeight')),
            avg_max_wave_height=_number(source.get('AvgMaxWaveHeight')),
            max_max_wave_height=_number(source.get('MaxMaxWaveHeight')),
            avg_wave_period=_number(source.get('AvgWavePeriod')),
            max_wave_period=_number(source.get('MaxWavePeriod')),
            avg_max_riser_angle=_number(source.get('AvgMaxRiserAngle')),
            max_max_riser_angle=_number(source.get('MaxMaxRiserAngle')),
            minimum_life_remaining_fatigue=_number(source.get('MinimumLifeRemainingFatigue')),
            minimum_life_remaining_gml=_number(source.get('MinimumLifeRemainingGML')),
        )


@dataclass(frozen=True)
class Assessment:
    """What was decided about a riser, and when it must next be looked at."""

    id: str
    riser_id: str = ''
    #: MAJOR, ANNUAL or ADHOC: the inspection the assessment was made from.
    inspection_type: str = ''
    assessor: str = ''
    #: Who confirmed it. On the search row.
    approver: str = ''
    assessed_date: Optional[datetime] = None
    notes: str = ''

    rejected_by: str = ''
    rejection_reason: str = ''
    rejection_notes: str = ''

    #: Bare integers; Merit does not send names for these.
    status: Optional[int] = None
    riser_state: Optional[int] = None
    present_riser_status: Optional[int] = None
    aux_lines_status: Optional[int] = None
    #: Merit grades the joint in three groups as well as part by part. These
    #: were parsed away and never read, so an assessment that said the wall
    #: was a 4 showed nothing about the wall anywhere.
    wall_status: Optional[int] = None
    welds_status: Optional[int] = None
    #: Wall thickness, when it was measured. Merit sends the pair as null on
    #: an assessment that did not scan it, and a reader cannot tell a wall
    #: that was not scanned from one nobody mentioned unless it is said.
    thickness_condition: Optional[int] = None
    thickness_life: Optional[float] = None
    zone_assessed_against: Optional[int] = None
    next_inspection_type: Optional[int] = None

    last_annual_inspection: Optional[datetime] = None
    last_major_inspection: Optional[datetime] = None
    last_ck_inspection: Optional[datetime] = None
    #: The soonest of the ones below, which is what the riser row carries.
    next_inspection: Optional[datetime] = None
    next_major_inspection: Optional[datetime] = None
    #: The annual. Merit calls it "standard" here and "Annual" everywhere
    #: else; reading `next_inspection` as the annual is wrong whenever the
    #: major is the sooner of the two, which is exactly when it matters.
    next_standard_inspection: Optional[datetime] = None
    next_ck_inspection: Optional[datetime] = None
    #: The major date before any deferral was applied.
    non_deferred_major_inspection: Optional[datetime] = None
    current_expiry: Optional[datetime] = None
    new_expiry: Optional[datetime] = None

    anomalies: List[Anomaly] = field(default_factory=list)
    welds: List[Weld] = field(default_factory=list)

    #: Present when parsed from a getAssessment response.
    asset_summary: Optional[AssetSummary] = None
    inspections: List[Inspection] = field(default_factory=list)
    riser: Optional[Riser] = None

    @classmethod
    def from_merit(cls, source: Dict) -> 'Assessment':
        """
        Parse a getAssessment response, or a bare assessment body.

        The response carries the assessment, the riser it concerns, its service
        history and its inspections. The embedded inspections carry no riser of
        their own -- it sits at the top level -- so they are parsed as-is and
        the riser is attached here.

        Merit wraps this two different ways for the same endpoint: sometimes
        bare, sometimes as ``{"data": {...}, "success": true}``. Reading only
        the bare shape did not fail -- it parsed the envelope as the assessment
        and returned every field empty, which looked like a joint with no data
        rather than like a bug. `Inspection.from_merit` has always unwrapped
        both; this did not, and that one missing line emptied the condition per
        line, the remaining life, the riser, and the buoyancy with it.
        """
        if isinstance(source.get('data'), dict):
            source = source['data']
        body = source.get('assessment') if isinstance(source.get('assessment'), dict) else source
        held_riser = source.get('riser') if isinstance(source.get('riser'), dict) \
            else body.get('riser') if isinstance(body.get('riser'), dict) else {}

        return cls(
            id=str(body.get('id', '')),
            # The detail says riserId. A searchAssessments row does not: it
            # carries the riser whole, as `riser.id`. Reading only the first
            # gave every searched assessment an empty riser id, and a report
            # joining assessments to risers on it attached nothing to any
            # joint -- the whole fleet reading "no assessment".
            riser_id=str(body.get('riserId') or held_riser.get('id') or ''),
            inspection_type=cls._inspection_type(body, held_riser),
            # Merit has been seen sending a doubled space in this name.
            assessor=' '.join(str(body.get('assessor') or '').split()),
            approver=' '.join(str(body.get('approver') or '').split()),
            assessed_date=_epoch(body.get('assessedDate')),
            notes=str(body.get('notes') or '').strip(),

            rejected_by=str(body.get('rejectedBy') or ''),
            rejection_reason=_named(body.get('rejectionReason')),
            rejection_notes=str(body.get('rejectionNotes') or '').strip(),

            status=_int(body.get('status')),
            riser_state=_int(body.get('riserState')),
            present_riser_status=_int(body.get('presentRiserStatus')),
            aux_lines_status=_int(body.get('auxLinesStatus')),
            wall_status=_int(body.get('wallStatus')),
            thickness_condition=_int(body.get('thicknessCondition')),
            thickness_life=_number(body.get('thicknessLife')),
            welds_status=_int(body.get('weldsStatus')),
            zone_assessed_against=_int(body.get('zoneAssessedAgainst')),
            next_inspection_type=_int(body.get('nextInspectionType')),

            last_annual_inspection=_epoch(body.get('lastAnnualInspectionDate')),
            last_major_inspection=_epoch(body.get('lastMajorInspectionDate')),
            last_ck_inspection=_epoch(body.get('lastCKInspectionDate')),
            next_inspection=_epoch(body.get('nextInspectionDate')),
            next_major_inspection=_epoch(body.get('nextMajorInspectionDate')),
            next_standard_inspection=_epoch(body.get('nextStandardInspectionDate')),
            next_ck_inspection=_epoch(body.get('nextCKInspectionDate')),
            non_deferred_major_inspection=_epoch(
                body.get('nonDeferredMajorInspectionDate')),
            current_expiry=_epoch(body.get('currentExpiry')),
            new_expiry=_epoch(body.get('newExpiry')),

            anomalies=cls._anomalies(body),
            welds=cls._welds(body),

            asset_summary=AssetSummary.from_merit(source.get('assetSummary')),
            inspections=[Inspection.from_merit(i) for i in (source.get('inspections') or [])],
            riser=Riser.from_merit(source.get('riser')),
        )

    @staticmethod
    def _inspection_type(body: Dict[str, Any], riser: Dict[str, Any]) -> str:
        """
        The type of the inspection this assessment was made from.

        Merit's catalogue name -- MAJOR, ANNUAL, ADHOC -- spelt as the
        catalogue spells it, so "Ad Hoc" on a row matches ADHOC in a filter. A search row carries
        it on `riser.inspection.type`, which is where the analytics workflow
        has always read it; the detail may say `inspectionType` instead.
        Without it "every major assessment this year" cannot be asked at all,
        and it is the question most of these reports start from.
        """
        inspection = riser.get('inspection') if isinstance(
            riser.get('inspection'), dict) else {}
        for raw in (inspection.get('type'), body.get('inspectionType'),
                    (body.get('inspection') or {}).get('type')
                    if isinstance(body.get('inspection'), dict) else None):
            if isinstance(raw, dict):
                named = str(raw.get('name') or '').strip()
                if named:
                    return named.upper().replace(' ', '')
                raw = raw.get('id')
            if isinstance(raw, int) or (isinstance(raw, str) and raw.isdigit()):
                named = catalog.inspection_type_name(raw)
                if named:
                    return named.upper().replace(' ', '')
            elif isinstance(raw, str) and raw.strip():
                return raw.strip().upper().replace(' ', '')
        return ''

    @staticmethod
    def _anomalies(body: Dict[str, Any]) -> List[Anomaly]:
        """Gather the flattened per-part anomaly fields back into a list."""
        return [
            Anomaly(
                part=label,
                box=_int(body.get(f'{key}BoxAnomaly')),
                pin=_int(body.get(f'{key}PinAnomaly')),
                remaining_life=_number(body.get(f'{key}RemainingLife')),
            )
            for key, label in ANOMALY_PARTS
        ]

    @staticmethod
    def _welds(body: Dict[str, Any]) -> List[Weld]:
        return [
            Weld(
                name=name,
                condition=_int(body.get(f'weld{name}Condition')),
                life=_number(body.get(f'weld{name}Life')),
            )
            for name in WELDS
        ]

    @property
    def status_name(self) -> str:
        """DRAFT / PENDING / CONFIRMED / REJECTED."""
        return catalog.assessment_status_name(self.status)

    @property
    def riser_state_name(self) -> str:
        """Preserved / In Repair / Active / Scrapped / Not in Program."""
        return catalog.riser_state_name(self.riser_state)

    @property
    def present_riser_status_name(self) -> str:
        """NONE..SEVERE -- the riser's condition as this assessment judged it."""
        return catalog.riser_status_name(self.present_riser_status)

    @property
    def scanned_wall(self) -> bool:
        """Whether this assessment carries a wall thickness at all."""
        return (self.thickness_condition is not None
                or self.thickness_life is not None)

    @property
    def group_statuses(self):
        """
        The three groups Merit grades as wholes, and what each came out at.

        Only the ones it actually graded: a group left empty is not a nought.
        """
        return [(name, grade) for name, grade in
                (('Wall', self.wall_status),
                 ('Welds', self.welds_status),
                 ('Aux lines', self.aux_lines_status))
                if grade is not None]

    @property
    def aux_lines_status_name(self) -> str:
        return catalog.riser_status_name(self.aux_lines_status)

    @property
    def next_inspection_type_name(self) -> str:
        """MAJOR / ANNUAL / ADHOC."""
        return catalog.inspection_type_name(self.next_inspection_type)

    @property
    def wall_status_name(self) -> str:
        return catalog.riser_status_name(self.wall_status)

    @property
    def welds_status_name(self) -> str:
        return catalog.riser_status_name(self.welds_status)

    @property
    def thickness_condition_name(self) -> str:
        return catalog.condition_name(self.thickness_condition) \
            if self.thickness_condition is not None else ''

    @property
    def rejection_reason_name(self) -> str:
        return self.rejection_reason.replace('_', ' ').title() \
            if self.rejection_reason else ''

    @property
    def zone_assessed_against_name(self) -> str:
        return catalog.zone_name(self.zone_assessed_against)

    @property
    def recorded_anomalies(self) -> List[Anomaly]:
        """Only the parts an anomaly was actually recorded against."""
        return [a for a in self.anomalies if a.is_recorded]

    @property
    def worst_anomaly(self) -> Optional[Anomaly]:
        """The part in the worst condition, which drives the decision."""
        recorded = self.recorded_anomalies
        return max(recorded, key=lambda a: a.worst) if recorded else None

    @property
    def is_rejected(self) -> bool:
        """
        Whether this assessment was rejected.

        Settled by the catalogues: status 4 is REJECTED, and rejection reason 0
        is the literal name NOTREJECTED -- so a `rejectedBy` id on its own means
        somebody reviewed it, not that they refused it.
        """
        return self.status_name == 'REJECTED'
