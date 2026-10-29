"""
Operations: the wells a rig drills, and a day of readings from each.

Merit calls a well an *operation*. One belongs to a rig (Merit's "site"),
runs from the day the riser is latched to the day it is unlatched, and
carries a row per day of the conditions the riser was worked in -- wave
height, current, mud weight, riser angle, overpull.

That data is already in this app's hands second-hand. An assessment's
`AssetSummary` carries `days_wet`, `avg_mud_weight`, `max_max_wave_height`,
`avg_max_riser_angle` and the fatigue life computed from them: Merit
aggregates these daily rows into the summary an engineer then signs. The
rows behind the summary have never been readable here, so a figure could be
read but not checked.

The certificates this app files say the programme requires "operations data
monitoring". This is that data.

Times
-----
Merit stores unix seconds and this app reads them in local time, which the
container fixes to America/Chicago -- see the note in the Dockerfile, where
a container left on UTC turned an inspection at 22:00 Central into the
following day. Every other date in this codebase is read the same way, and a
report joining a daily report to an inspection must not mix the two.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional


def _epoch(value) -> Optional[datetime]:
    """A Merit timestamp, read the way the rest of this app reads them."""
    if value in (None, ''):
        return None
    try:
        return datetime.fromtimestamp(float(value))
    except (TypeError, ValueError, OSError, OverflowError):
        return None


def _number(value) -> Optional[float]:
    """
    A reading, or nothing.

    Nothing and zero are different answers here: a day with no wave height
    recorded is not a day of flat sea, and averaging the second into a
    fatigue figure would be inventing calm weather.
    """
    if value in (None, ''):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _int(value) -> Optional[int]:
    if value in (None, ''):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _text(value) -> str:
    return '' if value is None else str(value).strip()


def _inner(value, key: str):
    """Merit sends some references as `{"id": 3}` and some as `3`."""
    if isinstance(value, dict):
        return value.get(key)
    return value


@dataclass
class Operation:
    """
    One well, as the search over a rig lists it.

    Enough to say which well, whose it is and when the riser was on it.
    The rig-level geometry -- BOP height, slip joint, RKB distances -- is
    only on the detail, which is a call each, so it is not here.
    """

    id: str
    well_name: str = ''
    well_api_number: str = ''
    rig_id: str = ''
    rig_name: str = ''
    #: When the riser was latched to the wellhead, and let go again. No
    #: unlatch date means the well is still running.
    latched: Optional[datetime] = None
    unlatched: Optional[datetime] = None
    #: Merit's Operators catalogue. domain/catalogs.json does not carry it
    #: yet, so this prints as a number until that file is refreshed.
    operator_id: Optional[int] = None
    water_depth: Optional[float] = None
    status: Optional[int] = None

    @property
    def running(self) -> bool:
        """Still latched, as far as Merit knows."""
        return self.latched is not None and self.unlatched is None

    @property
    def days(self) -> Optional[int]:
        """
        How long the riser was on the well, where both ends are known.

        Rounded rather than truncated, and the difference is not cosmetic.
        A latch and an unlatch are dates, which Merit keeps as timestamps,
        and this app reads timestamps in local time. Across the weekend the
        clocks go back, thirty calendar days is twenty-nine days and
        twenty-three hours of local wall clock, and truncating called a
        thirty day well twenty-nine.

        Days wet is an engineering quantity -- it reaches a fatigue
        calculation through an assessment's asset summary -- so being one
        out twice a year is not an acceptable way to be wrong.
        """
        if not self.latched or not self.unlatched:
            return None
        spanned = (self.unlatched - self.latched).total_seconds() / 86400
        return max(0, round(spanned))

    @classmethod
    def from_merit(cls, body: Dict[str, Any]) -> 'Operation':
        site = body.get('site') if isinstance(body.get('site'), dict) else {}
        rig = body.get('rig') if isinstance(body.get('rig'), dict) else {}
        where = site or rig
        return cls(
            id=_text(body.get('id')),
            # The search spells it wellAPINumber and the detail spells it
            # wellApiNumber. Both are read so one parser serves both.
            well_name=_text(body.get('wellName')),
            well_api_number=_text(body.get('wellAPINumber')
                                  or body.get('wellApiNumber')),
            rig_id=_text(where.get('id')),
            rig_name=_text(where.get('name')),
            latched=_epoch(body.get('latchDate')),
            unlatched=_epoch(body.get('unlatchDate')),
            operator_id=_int(_inner(body.get('operator'), 'id')),
            water_depth=_number(body.get('waterDepth')),
            status=_int(_inner(body.get('status'), 'id')),
        )


@dataclass
class OperationDetail:
    """
    One well with the geometry Merit only sends on the detail call.

    These are properties of the rig rather than of the well and are the
    same across its operations, which is why Merit's own editor copies
    them forward from the last one.
    """

    operation: Operation
    bop_height: Optional[float] = None
    slip_joint_length: Optional[float] = None
    slip_joint_stroke: Optional[float] = None
    rkb_to_wellhead: Optional[float] = None
    rkb_to_flexball: Optional[float] = None
    flexball_to_telescope: Optional[float] = None
    field_name: str = ''
    latitude: Optional[float] = None
    longitude: Optional[float] = None

    @classmethod
    def from_merit(cls, source: Dict[str, Any]) -> 'OperationDetail':
        if isinstance(source.get('data'), dict):
            source = source['data']
        body = (source.get('operation')
                if isinstance(source.get('operation'), dict) else source)
        return cls(
            operation=Operation.from_merit(body),
            bop_height=_number(body.get('bopHeight')),
            slip_joint_length=_number(body.get('slipJointLength')),
            slip_joint_stroke=_number(body.get('slipJointStroke')),
            rkb_to_wellhead=_number(body.get('rkbToWellhead')),
            rkb_to_flexball=_number(body.get('rkbToFlexball')),
            flexball_to_telescope=_number(body.get('flexballToTelescope')),
            field_name=_text(body.get('fieldName')),
            latitude=_number(body.get('latitude')),
            longitude=_number(body.get('longitude')),
        )


#: What a day of a well records. Named here because a report picking
#: columns needs the list, and because the split matters: the first group
#: is the sea and the second is what the rig did in it.
SEA_FIELDS = ('max_surface_current', 'max_seabed_current', 'current_duration',
              'max_wave_height', 'wave_period')
RIG_FIELDS = ('max_riser_angle', 'max_overpull', 'min_overpull',
              'mud_weight', 'vessel_offset')


@dataclass
class DailyReport:
    """
    One day of one well.

    Every reading is optional and a missing one stays missing. Merit's own
    rows are routinely part-filled -- the weather may be logged by one
    system and the overpull typed by a person at the end of a tour -- and
    a zero substituted for either would travel into an assessment's
    averages as a real measurement.
    """

    id: str
    operation_id: str = ''
    day: Optional[datetime] = None

    max_surface_current: Optional[float] = None
    max_seabed_current: Optional[float] = None
    current_duration: Optional[float] = None
    max_wave_height: Optional[float] = None
    wave_period: Optional[float] = None

    max_riser_angle: Optional[float] = None
    max_overpull: Optional[float] = None
    min_overpull: Optional[float] = None
    mud_weight: Optional[float] = None
    vessel_offset: Optional[float] = None

    #: Free text, written by whoever was on the rig.
    abnormalities: str = ''
    #: Everything Merit sent for the day, as sent, so a reading this does
    #: not name yet still reaches a report -- see `everything`.
    sent: Dict[str, Any] = field(default_factory=dict)

    #: The keys read into fields above, or that are not readings.
    NAMED = ('id', 'operationId', 'date', 'maxSurfaceCurrent',
             'maxSeabedCurrent', 'currentDuration', 'maxWaveHeight',
             'wavePeriod', 'maxRiserAngle', 'maxOverpull', 'minOverpull',
             'mudWeight', 'vesselOffset', 'abnormalities')

    @property
    def everything(self) -> Dict[str, Any]:
        """
        Every value Merit sent for the day that is not already a field of
        its own, by its key spelled out -- the column that becomes as many
        columns as the run finds.
        """
        from domain.recorded import flat
        return flat({key: value for key, value in self.sent.items()
                     if key not in self.NAMED})

    @property
    def recorded(self) -> bool:
        """Whether this day carries any reading at all."""
        return any(getattr(self, name) is not None
                   for name in SEA_FIELDS + RIG_FIELDS)

    @classmethod
    def from_merit(cls, body: Dict[str, Any],
             operation_id: str = '') -> 'DailyReport':
        return cls(
            id=_text(body.get('id')),
            operation_id=_text(body.get('operationId') or operation_id),
            day=_epoch(body.get('date')),
            max_surface_current=_number(body.get('maxSurfaceCurrent')),
            max_seabed_current=_number(body.get('maxSeabedCurrent')),
            current_duration=_number(body.get('currentDuration')),
            max_wave_height=_number(body.get('maxWaveHeight')),
            wave_period=_number(body.get('wavePeriod')),
            max_riser_angle=_number(body.get('maxRiserAngle')),
            max_overpull=_number(body.get('maxOverpull')),
            min_overpull=_number(body.get('minOverpull')),
            mud_weight=_number(body.get('mudWeight')),
            vessel_offset=_number(body.get('vesselOffset')),
            abnormalities=_text(body.get('abnormalities')),
            sent=dict(body),
        )
