"""
Bolts and inserts, and their inspections.

The flange hardware that holds a riser string together, tracked in Merit as
assets of their own with their own inspections. See tests/fixtures/README
for the three spellings of one asset Merit uses: the search row is
camelCase with `tagtwo` and `status` as `{"id": n}`, getBoltInsert is
camelCase with `tagTwo` and a bare `status`, and an inspection's embedded
asset is lowercase.

The search row carries what decides things -- kind, state, condition, the
next inspection -- and the detail adds what describes the part: material,
part number, size, and the riser it is fitted to.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Dict, Optional

from domain import catalog
from domain.moments import moment


def _code(value) -> Optional[int]:
    if isinstance(value, dict):
        value = value.get('id')
    if value in (None, ''):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _name(value) -> str:
    if isinstance(value, dict):
        return str(value.get('name') or '').strip()
    return str(value or '').strip()


def _number(value) -> Optional[float]:
    if value in (None, ''):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _upper(value) -> str:
    """A catalogue name spelt as the catalogue spells it: "Ad Hoc" is ADHOC."""
    return _name(value).upper().replace(' ', '')


@dataclass(frozen=True)
class BoltInsert:
    """One bolt or insert."""

    id: str
    serial_number: str = ''
    tag: str = ''
    #: Bolt or Insert, from the AssetTypes catalogue.
    kind: str = ''
    rig: str = ''
    account: str = ''
    #: Active, Preserved, ... -- the riser states catalogue, which Merit
    #: uses for these too.
    state: str = ''
    #: NONE..SEVERE.
    condition: str = ''
    riser_model: str = ''
    next_inspection: Optional[datetime] = None
    next_inspection_type: str = ''
    certificate_issued: Optional[datetime] = None
    certificate_expires: Optional[datetime] = None
    # The detail's.
    material: str = ''
    part_number: str = ''
    nominal_diameter: Optional[float] = None
    nominal_length: Optional[float] = None
    riser_serial: str = ''
    flange_position: str = ''
    manufacturer: str = ''
    heat_number: str = ''
    marking: str = ''
    hardness_min: Optional[float] = None
    hardness_max: Optional[float] = None
    hardness_units: str = ''
    manufactured: Optional[datetime] = None
    rfid: str = ''

    @classmethod
    def from_merit(cls, source: Optional[Dict]) -> Optional['BoltInsert']:
        if not isinstance(source, dict):
            return None
        body = source.get('boltInsert') if isinstance(
            source.get('boltInsert'), dict) else source
        if not body.get('id'):
            return None
        riser = body.get('riser') if isinstance(body.get('riser'), dict) \
            else {}
        return cls(
            id=str(body['id']),
            serial_number=str(body.get('serialNumber')
                              or body.get('serialnumber') or '').strip(),
            tag=str(body.get('tagTwo') or body.get('tagtwo') or '').strip(),
            kind=catalog.name_of('AssetTypes', _code(
                body.get('assetType', body.get('assettype')))),
            rig=_name(body.get('rig') or body.get('site')),
            account=_name(body.get('account')),
            state=catalog.riser_state_name(_code(body.get('boltInsertState'))),
            condition=catalog.riser_status_name(_code(body.get('status'))),
            riser_model=str(body.get('riserModel') or '').strip(),
            next_inspection=moment(body.get('nextInspectionDate')),
            next_inspection_type=_upper(body.get('nextInspectionType')),
            certificate_issued=moment(body.get('certificateIssueDate')),
            certificate_expires=moment(body.get('certificateExpirationDate')),
            material=str(body.get('boltInsertMaterial') or '').strip(),
            part_number=str(body.get('partNumber') or '').strip(),
            nominal_diameter=_number(body.get('nominalDiameter')),
            nominal_length=_number(body.get('nominalLength')),
            riser_serial=str(riser.get('serialNumber') or '').strip(),
            flange_position=str(body.get('riserFlangePosition') or '').strip(),
            manufacturer=str(body.get('riserManufacturer') or '').strip(),
            heat_number=str(body.get('heatNumber') or '').strip(),
            marking=str(body.get('markingInformation') or '').strip(),
            hardness_min=_number(body.get('minimumHardnessRequired')),
            hardness_max=_number(body.get('maximumHardnessRequired')),
            hardness_units=str(body.get('unitsOfMeasurement') or '').strip(),
            manufactured=moment(body.get('boltInsertManufactureDate')),
            rfid=str(body.get('rfid') or '').strip(),
        )


@dataclass(frozen=True)
class BoltInspection:
    """One inspection of a bolt or an insert."""

    id: str
    bolt_id: str = ''
    serial_number: str = ''
    kind: str = ''
    rig: str = ''
    #: The date the record was made. Like a riser inspection's search row,
    #: this one carries no other date.
    date: Optional[datetime] = None
    #: MAJOR / ANNUAL / ADHOC.
    type: str = ''
    #: DRAFT / PENDING / CONFIRMED / REJECTED.
    status: str = ''
    created_by: str = ''
    confirmed_by: str = ''
    #: The asset's kind as Merit's code -- 0 Bolt, 1 Insert -- beside `kind`,
    #: its name. What a search is narrowed by.
    asset_type: Optional[int] = None
    #: The asset's tag and its rig's id, as the search row carries them.
    rfid: str = ''
    site_id: str = ''
    #: The inspection's type as Merit words it, "Major" or "Ad Hoc", beside
    #: `type`, which is spelt as the catalogue spells it. What a person reads.
    type_name: str = ''

    @classmethod
    def from_merit(cls, source: Optional[Dict]) -> Optional['BoltInspection']:
        if not isinstance(source, dict):
            return None
        body = source.get('inspection') if isinstance(
            source.get('inspection'), dict) else source
        if not body.get('id'):
            return None
        asset = body.get('boltInsert') if isinstance(
            body.get('boltInsert'), dict) else {}
        where = asset.get('site') or asset.get('rig')
        # The search row spells it assetType and the full record assettype;
        # either may be present and empty, so the second is asked for too.
        code = _code(asset.get('assetType'))
        if code is None:
            code = _code(asset.get('assettype'))
        return cls(
            id=str(body['id']),
            bolt_id=str(asset.get('id') or ''),
            serial_number=str(asset.get('serialNumber')
                              or asset.get('serialnumber') or '').strip(),
            kind=catalog.name_of('AssetTypes', code),
            rig=_name(where),
            date=moment(body.get('dateCreated')),
            type=_upper(body.get('type')),
            status=_upper(body.get('status')),
            created_by=str(body.get('createdBy') or '').strip(),
            confirmed_by=str(body.get('confirmedBy') or '').strip(),
            asset_type=code,
            rfid=str(asset.get('rfid') or '').strip(),
            site_id=str(where.get('id') or '').strip()
            if isinstance(where, dict) else '',
            type_name=_name(body.get('type')),
        )
