"""
What each column of the COS sheet should contain, and where it comes from.

The sheet has nine columns and only two of them are typed by hand. The rest
follow from the joint, and were being filled by hand anyway, one row at a time,
which is how a certificate ends up with last year's inspection date on it.

    B  Certificate number   built from the codes, the joint and the serial
    C  Serial number        typed, or read from Merit by joint number
    D  RFID                 left alone; Merit does not hold it
    E  Customer reference   the joint number, from Merit
    F  Buoyancy rating      Slick, or the water depth in feet
    G  Zones of use         follows from F
    H  Last inspection      the joint's most recent inspection, in any state
    I  Next inspection by   H plus one year

One of C or E identifies the joint. Whichever is present is the key: it is
never written to, and everything else is derived from it. That is the whole of
"fill everything except the serial or the reference number" -- there is no third
mode, only a different key.

Every rule here is a plain function over plain values. None of them reach for
Merit, a job, or a page, because these decide what goes on a document that is
sent to a customer and that has to be checkable without any of those things.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional

from features.cos import codes, naming

#: The buoyancy ratings in use. A joint with no buoyancy is slick; the others
#: are the depth the modules are rated to.
SLICK = 'Slick'
KNOWN_RATINGS = ("2000'", "4000'", "6000'", "8000'", "10000'")

#: Zones of use. A slick joint can run anywhere in the string; a buoyant one is
#: restricted to the middle, because the rating limits its depth.
SLICK_ZONES = 'A, B, C, D, E'
BUOYANT_ZONES = 'B, C, D'

#: How a date is written on a certificate: 10-Aug-26. The Word generator
#: applies the same format, so a date reaching it as a date comes out right.
DATE_FORMAT = '%d-%b-%y'

#: Columns this fills, in sheet order. D is absent on purpose: Merit holds no
#: RFID, so whatever is in the sheet is the only copy there is.
DERIVED = ('certNum', 'CustomerRefNum', 'BuoyRating', 'Zones',
           'IssueDate', 'NextInspectDate')

#: The two columns either of which can identify a joint.
SERIAL, JOINT = 'SerialNum', 'CustomerRefNum'


@dataclass
class JointFacts:
    """
    What Merit knows about one joint, gathered before any filling begins.

    A value of None means Merit was asked and had nothing, which is different
    from not having asked: the first leaves the cell empty and says why, the
    second is a bug.
    """
    serial: str = ''
    joint_number: str = ''
    riser_id: str = ''
    has_buoyancy: Optional[bool] = None
    water_depth: Optional[float] = None
    last_inspection: Optional[datetime] = None


@dataclass
class FillResult:
    """One row after filling, and anything that could not be filled."""
    row: Dict[str, object]
    changed: List[str] = field(default_factory=list)
    problems: List[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems


# -- the individual rules --------------------------------------------------

def buoyancy_rating(facts: JointFacts) -> str:
    """
    Column F.

    Slick when Merit holds no buoyancy for the joint. Otherwise the water depth
    with a foot mark. A depth outside the five ratings in use is written as
    Merit holds it rather than rounded to a neighbour: the rating is a property
    of the modules fitted, and moving a 7500 foot joint to 8000 on a certificate
    would licence it a depth it is not rated for.
    """
    if facts.has_buoyancy is None:
        return ''
    if not facts.has_buoyancy:
        return SLICK
    if facts.water_depth in (None, ''):
        return ''
    depth = float(facts.water_depth)
    whole = int(depth) if depth == int(depth) else depth
    return f"{whole}'"


def zones_for(rating: str) -> str:
    """
    Column G, which follows entirely from column F.

    A slick joint may run in any zone; a buoyant one is limited to B, C and D.
    """
    if not rating:
        return ''
    return SLICK_ZONES if rating.strip().casefold() == SLICK.casefold() else BUOYANT_ZONES


def is_known_rating(rating: str) -> bool:
    """Whether a rating is one of the five in use. False is a flag, not an error."""
    return bool(rating) and (rating.strip() == SLICK or rating.strip() in KNOWN_RATINGS)


def next_inspection(issue: Optional[datetime]) -> Optional[datetime]:
    """
    Column I: one year after the last inspection.

    A year is added to the calendar rather than 365 days added to the clock, so
    29 February becomes 28 February and not 1 March.
    """
    if not issue:
        return None
    try:
        return issue.replace(year=issue.year + 1)
    except ValueError:
        return issue.replace(year=issue.year + 1, day=28)


def format_date(moment: Optional[datetime]) -> str:
    """A date as a certificate writes it: 10-Aug-26."""
    return moment.strftime(DATE_FORMAT) if moment else ''


def certificate_number(facts: JointFacts, customer: str, rig: str,
                       year=None, revision: int = 1) -> str:
    """
    Column B. Raises `codes.UnknownCode` when either code is missing.

    Deliberately allowed to raise rather than returning a blank: a run over a
    hundred joints with an unknown rig should stop at the first one and say so,
    not produce a hundred rows with an empty certificate number.
    """
    return naming.build(
        codes.customer_code(customer), codes.rig_code(rig),
        facts.joint_number, facts.serial, year=year, revision=revision,
    )


# -- filling a row ---------------------------------------------------------

def key_of(row: Dict) -> Optional[str]:
    """
    Which column identifies this joint, or None if neither does.

    The serial wins when both are present: it is what Merit is searched by, and
    a joint number is only unique within a rig.
    """
    if _present(row.get(SERIAL)):
        return SERIAL
    if _present(row.get(JOINT)):
        return JOINT
    return None


def fill_row(row: Dict, facts: JointFacts, customer: str, rig: str,
             year=None, revision: int = 1, overwrite: bool = False) -> FillResult:
    """
    Fill one row from what Merit knows.

    `overwrite` False fills only the cells that are empty, which is the safe
    pass over a sheet somebody has already worked on. True recomputes every
    derived column, leaving the key column alone in either case.
    """
    filled = dict(row)
    result = FillResult(row=filled)

    key = key_of(row)
    if key is None:
        result.problems.append(
            'Neither a serial number nor a customer reference, so there is '
            'nothing to identify the joint by')
        return result

    def put(column: str, value):
        if column == key:
            return
        if value in (None, ''):
            return
        if not overwrite and _present(filled.get(column)):
            return
        if str(filled.get(column) or '') == str(value):
            return
        filled[column] = value
        result.changed.append(column)

    put(SERIAL, facts.serial)
    put(JOINT, facts.joint_number)

    rating = buoyancy_rating(facts)
    if rating:
        put('BuoyRating', rating)
        if not is_known_rating(rating):
            result.problems.append(
                f'Buoyancy rating {rating} is not one of the ratings in use; '
                f'this is what Merit holds for the joint')
    else:
        result.problems.append('Merit holds no buoyancy for this joint')

    zones = zones_for(rating or str(filled.get('BuoyRating') or ''))
    put('Zones', zones)

    if facts.last_inspection:
        # Dates stay dates. The workbook holds them as dates and renders them
        # through the cell's own format, and the Word generator already writes
        # a date as 10-Aug-26, so formatting here would turn a date into a
        # string in the sheet and gain nothing on the certificate.
        put('IssueDate', facts.last_inspection)
        put('NextInspectDate', next_inspection(facts.last_inspection))
    else:
        result.problems.append('No inspection found for this joint')

    # Last, because it needs the joint number and the serial that were just put
    # in, and because it is the one rule that can refuse.
    for_number = JointFacts(
        serial=str(filled.get(SERIAL) or ''),
        joint_number=str(filled.get(JOINT) or ''),
    )
    if for_number.serial and for_number.joint_number:
        try:
            put('certNum', certificate_number(
                for_number, customer, rig, year=year, revision=revision))
        except codes.UnknownCode as exc:
            result.problems.append(str(exc))
    else:
        result.problems.append(
            'A certificate number needs both the serial and the joint number')

    return result


def _present(value) -> bool:
    return value not in (None, '') and str(value).strip().lower() not in ('', 'nan')
