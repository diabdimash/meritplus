"""
Fixtures must match the responses they were captured from.

A fixture is ground truth for the model; the tests are only as trustworthy as
it is. Two fields -- `riserType` and `riserdatecreated` -- were once added to
the getRiser fixture by hand and are not in that response at all, which made
the model appear verified for fields Merit never sends there.

The field lists below are transcribed from the captured responses. Trimming a
fixture (fewer attachments, fewer sub-components) is fine; adding a key Merit
did not send is not.
"""

import json
import pathlib

import pytest

FIXTURES = pathlib.Path(__file__).parent / 'fixtures'

# Exactly as returned by GET /getRiser.
GET_RISER_FIELDS = set("""account attachment auxiliaryLines buoyancy buoyancyManufacturer
dateAssigned dryWeight exteriorCoating flangeId flangeOd id inTransit interiorCoating
jointNumber length monitoringSystem nominalDiameter numberOfBuoyancyModules
preservationDaysTotal rfid1 rfid2 rig riserManufacturer riserMaterial riserModel scrapState
serialNumber status tagDescription1 tagDescription2 wallThickness waterDepth
wetDaysTotal""".split())

# The riser embedded in GET /getInspection -- a different, smaller shape.
INSPECTION_RISER_FIELDS = set("""account buoyancy id manufacturer riserType riserdatecreated
serialnumber site tag1""".split())

GET_INSPECTION_FIELDS = set("""components createdBy dateCreated id preserved rejectedBy
rejectionNotes rejectionReason riser status type""".split())


def load(name):
    return json.loads((FIXTURES / name).read_text())


@pytest.mark.parametrize('name', ['get_riser.json', 'get_riser_mr6h.json'])
def test_get_riser_fixtures_invent_nothing(name):
    fields = set(load(name)['riser'])
    invented = fields - GET_RISER_FIELDS
    assert not invented, f"getRiser does not send {sorted(invented)}"


def test_two_getriser_samples_agree_on_the_shape():
    """
    Two risers of different connector families -- an FT-H and an MR6H-SE, from
    different accounts -- return the same 33 fields. That is what makes the
    absence of riserType a property of the endpoint rather than of one riser.
    """
    a = set(load('get_riser.json')['riser'])
    b = set(load('get_riser_mr6h.json')['riser'])
    assert a == b
    assert 'riserType' not in a


def test_the_two_riser_shapes_really_do_differ():
    """
    This is why the model tolerates both spellings. getRiser has jointNumber and
    serialNumber; the embedded one has serialnumber and no joint number at all.
    """
    assert 'jointNumber' in GET_RISER_FIELDS
    assert 'jointNumber' not in INSPECTION_RISER_FIELDS
    assert 'serialNumber' in GET_RISER_FIELDS
    assert 'serialnumber' in INSPECTION_RISER_FIELDS


def test_riser_type_is_only_on_the_embedded_riser():
    """
    riserType appears on the riser inside an inspection or assessment, and not
    on getRiser -- which is itself a reason to be careful with it, on top of its
    value (2) not being in the RiserTypes catalogue.
    """
    assert 'riserType' in INSPECTION_RISER_FIELDS
    assert 'riserType' not in GET_RISER_FIELDS

    assert 'riserType' not in load('get_riser.json')['riser']
    assert 'riserType' not in load('get_riser_mr6h.json')['riser']
    assert load('get_inspection.json')['inspection']['riser']['riserType'] == 2


def test_riser_type_is_not_in_its_catalogue():
    """
    Merit lists RiserTypes 0 and 1 only. A real riser reports 2, so the field
    means something the catalogue does not describe -- it stays unmodelled.
    """
    from domain import catalog
    assert catalog.name_of('RiserTypes', 0) == 'Flange'
    assert catalog.name_of('RiserTypes', 1) == 'MR6H-SE'
    assert catalog.name_of('RiserTypes', 2) == '', "2 now resolves; revisit GAPS.md"


def test_lp_only_appears_alongside_dimensional_readings():
    """
    `lP` has no catalogue. The one pattern in the data: it is present exactly on
    the sub-components that also carry seal or bore measurements, and absent
    from inspections that record none. A clue, not a meaning.
    """
    inspections = load('get_assessment.json')['inspections']
    measured_fields = ('innerSealDepth', 'throughBoreId', 'preRepairReading', 'liftingToolId')

    for inspection in inspections:
        for component in inspection['components'].values():
            for sub in component['subComponents'].values():
                has_lp = 'lP' in sub
                has_measurements = any(f in sub for f in measured_fields)
                assert has_lp == has_measurements, (
                    f"{sub.get('name')}: lP={has_lp} but measurements={has_measurements}"
                )
