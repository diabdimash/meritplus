"""
Translating Merit's responses into the model.

The model was derived from the code that consumes Merit, not from captured
responses -- none exist in this repo. These tests pin what that code is observed
to read, so the translation is stated once instead of guessed per feature.
Terms follow CONTEXT.md.
"""

from domain import Condition, Inspection, InspectionType, Riser, Site, SubComponent


# --- serial number casing -------------------------------------------------

def test_serial_number_is_read_whichever_way_it_is_spelled():
    """
    Merit sends camelCase; the logs only ever show `serialNumber`. hmh.py also
    reads `serialnumber` off the same object, which yields "Unknown" -- it
    survives only because its method has no callers. Tolerated here so the
    mistake cannot be repeated.
    """
    assert Riser.from_merit({'id': '1', 'serialNumber': '20091485-10632'}).serial_number \
        == '20091485-10632'
    assert Riser.from_merit({'id': '1', 'serialnumber': '20091485-10632'}).serial_number \
        == '20091485-10632'


def test_riser_fields_are_stripped():
    riser = Riser.from_merit({'id': '1', 'jointNumber': '  AMS-106 ', 'serialNumber': ' X '})
    assert riser.joint_number == 'AMS-106'
    assert riser.serial_number == 'X'


def test_buoyancy_is_a_flag_not_a_rating():
    """
    cvd.py reads `riser_info.get('buoyancy') == 1`. The "8000" on a COS letter
    is a rating supplied with the certificate data -- a different thing that an
    earlier version of this model conflated with Merit's flag.
    """
    assert Riser.from_merit({'id': '1', 'buoyancy': 1}).has_buoyancy is True
    assert Riser.from_merit({'id': '1', 'buoyancy': 0}).has_buoyancy is False
    assert Riser.from_merit({'id': '1'}).has_buoyancy is False


def test_riser_carries_the_fields_the_live_code_reads():
    riser = Riser.from_merit({
        'id': 'r1', 'waterDepth': '3000',
        'site': {'name': 'Amaralina Star'}, 'status': {'name': 'In Service'},
        'account': {'name': 'Transocean'},
    })
    assert riser.water_depth == '3000'
    assert riser.site_name == 'Amaralina Star'
    assert riser.status == 'In Service'
    assert riser.account == 'Transocean'


def test_water_depth_is_blank_when_merit_sends_null():
    assert Riser.from_merit({'id': 'r1', 'waterDepth': None}).water_depth == ''


def test_riser_has_no_invented_fields():
    """
    The model is built from what the working code reads, not from what Merit
    might send. A guessed field that silently reads None is worse than an
    absent one, because callers trust it.
    """
    for invented in ('riser_type', 'buoyancy_rating'):
        assert not hasattr(Riser(id='x'), invented)


def test_inspection_date_is_parsed_from_any_field_merit_uses():
    """Ported from the working HMH date filter: four names, epoch or ISO."""
    from datetime import datetime
    assert Inspection.from_merit({'id': 'i', 'dateCreated': 1770000000}).date is not None
    assert Inspection.from_merit(
        {'id': 'i', 'inspectionDate': '2026-02-12T00:00:00Z'}).date.year == 2026
    assert Inspection.from_merit({'id': 'i', 'createdAt': '2026-03-01'}).date ==         datetime(2026, 3, 1)


def test_absent_or_unparsable_date_is_none():
    assert Inspection.from_merit({'id': 'i'}).date is None
    assert Inspection.from_merit({'id': 'i', 'date': 'not a date'}).date is None


def test_missing_riser_is_none():
    """
    Absent and empty both mean 'no riser'.

    Distinguishing them would be over-precise -- and an empty Riser is the
    dangerous option, because it would put a blank joint number onto a
    certificate rather than failing visibly.
    """
    assert Riser.from_merit(None) is None
    assert Riser.from_merit({}) is None


# --- condition ------------------------------------------------------------

def test_grade_is_read_from_either_condition_field():
    """Merit sends generalCondition or condition depending on the inspection."""
    assert SubComponent.from_merit('c', 's', {'generalCondition': {'id': 4}}).grade == 4
    assert SubComponent.from_merit('c', 's', {'condition': {'id': 4}}).grade == 4


def test_general_condition_wins_when_both_are_present():
    sub = SubComponent.from_merit('c', 's', {
        'generalCondition': {'id': 5}, 'condition': {'id': 2},
    })
    assert sub.grade == 5


def test_absent_condition_grades_zero_but_is_distinguishable():
    sub = SubComponent.from_merit('c', 's', {})
    assert sub.condition is None
    assert sub.grade == 0


def test_a_zero_grade_is_a_real_condition():
    """
    0 must not be confused with 'not recorded'. Merit's catalogues name it
    "Access Not Permitted" -- a recorded fact that nobody could reach the
    sub-component, not the mildest grade.
    """
    sub = SubComponent.from_merit('c', 's', {'condition': {'id': 0}})
    assert sub.grade == 0
    assert sub.was_graded is True
    assert sub.access_not_permitted is True
    assert 'Access Not Permitted' in sub.condition.name


def test_unparsable_grade_is_treated_as_absent():
    assert Condition.from_merit({'id': 'not a number'}) is None
    assert Condition.from_merit({}) is None
    assert Condition.from_merit(None) is None


# --- photographs ----------------------------------------------------------

def test_photographs_are_the_image_attachments():
    sub = SubComponent.from_merit('c', 's', {'attachments': [
        {'originalFilename': 'P6119372.JPG'},
        {'originalFilename': 'report.pdf'},
        {'originalFilename': 'scan.png'},
    ]})
    assert len(sub.attachments) == 3
    assert [a['originalFilename'] for a in sub.photographs] == ['P6119372.JPG', 'scan.png']


# --- inspection -----------------------------------------------------------

DETAIL = {
    'data': {'inspection': {
        'id': 'insp-1',
        'riser': {'id': 'r1', 'jointNumber': 'AMS-106', 'serialNumber': '2009-1'},
        'type': {'name': 'Annual Inspection'},
        'status': {'name': 'confirmed'},
        'components': {
            'Main Tube': {'subComponents': {
                'Upper': {'generalCondition': {'id': 4}},
                'Lower': {'condition': {'id': 2}},
            }},
            'Flange': {'subComponents': {'Face': {'generalCondition': {'id': 5}}}},
        },
    }}
}


def test_detail_response_is_unwrapped():
    """Callers should not need to know about data.inspection nesting."""
    inspection = Inspection.from_merit(DETAIL)
    assert inspection.id == 'insp-1'
    assert inspection.riser.joint_number == 'AMS-106'


def test_sub_components_are_flattened_across_components():
    inspection = Inspection.from_merit(DETAIL)
    assert len(inspection.sub_components) == 3
    assert {s.component for s in inspection.sub_components} == {'Main Tube', 'Flange'}


def test_sub_components_can_be_filtered_by_threshold():
    inspection = Inspection.from_merit(DETAIL)
    assert len(inspection.sub_components_at_least(4)) == 2
    assert len(inspection.sub_components_at_least(6)) == 0


def test_status_is_normalised():
    assert Inspection.from_merit(DETAIL).is_confirmed is True
    assert Inspection.from_merit({'id': 'x', 'status': {'name': 'draft'}}).is_confirmed is False


def test_inspection_types_are_recognised():
    assert InspectionType.of('Annual Inspection') == InspectionType.ANNUAL
    assert InspectionType.of('Major 5-Year') == InspectionType.MAJOR
    assert InspectionType.of('Ad Hoc') == InspectionType.AD_HOC


def test_unknown_inspection_type_falls_back_to_ad_hoc():
    """Matches the existing behaviour it replaces."""
    assert InspectionType.of('Something New') == InspectionType.AD_HOC
    assert InspectionType.of('') == InspectionType.AD_HOC


def test_a_search_result_parses_without_the_data_wrapper():
    inspection = Inspection.from_merit({'id': 'i2', 'type': {'name': 'Major'}})
    assert inspection.id == 'i2'
    assert inspection.type == InspectionType.MAJOR


# --- site -----------------------------------------------------------------

def test_site_label_includes_the_account():
    site = Site.from_merit({'id': 'x', 'name': 'Deepwater Luanda (DSL) - Onshore',
                            'account': 'Transocean'})
    assert site.label == 'Deepwater Luanda (DSL) - Onshore (Transocean)'


def test_site_label_omits_an_empty_account():
    assert Site.from_merit({'id': 'x', 'name': 'Rig'}).label == 'Rig'


def test_site_short_name_is_filename_safe():
    site = Site.from_merit({'id': 'x', 'name': 'Amaralina Star (AMS)'})
    assert site.short_name == 'Amaralina_Star'


# --- against real Merit responses -----------------------------------------
#
# tests/fixtures/ holds trimmed captures of getInspection and getRiser. Before
# these existed the model was written from the code that consumes Merit, and
# that guessing was wrong in both directions -- inventing fields Merit does not
# send, and "correcting" a spelling that Merit really does use.

import json
import pathlib

FIXTURES = pathlib.Path(__file__).parent / 'fixtures'


def load(name):
    return json.loads((FIXTURES / name).read_text())


def test_get_inspection_response_parses():
    inspection = Inspection.from_merit(load('get_inspection.json'))

    assert inspection.id == 'cbe05260-927a-11f1-a0e6-0242ac120002'
    assert inspection.type == InspectionType.ANNUAL
    assert inspection.status == 'PENDING'
    assert inspection.is_confirmed is False
    assert inspection.created_by == 'Dinmukhammed Abdimash'
    assert inspection.date.year == 2026


def test_get_inspection_envelope_needs_no_data_wrapper():
    """The real response is {"inspection": ...} -- not {"data": {"inspection": ...}}."""
    raw = load('get_inspection.json')
    assert 'data' not in raw
    assert Inspection.from_merit(raw).id != ''


def test_riser_embedded_in_an_inspection_uses_lowercase_serial():
    """
    Merit really does send `serialnumber` here, and `serialNumber` from
    getRiser. An earlier version of this model treated the lowercase spelling
    as a bug and nearly removed support for it.
    """
    riser = Inspection.from_merit(load('get_inspection.json')).riser
    assert riser.serial_number == '11053607-001-76192'
    # ...and this shape carries no joint number at all.
    assert riser.joint_number == ''
    assert riser.site_name == 'Deepwater Aquila'
    assert riser.has_buoyancy is True


def test_get_riser_response_parses():
    riser = Riser.from_merit(load('get_riser.json')['riser'])

    assert riser.joint_number == '9'
    assert riser.serial_number == '20084578-2891'
    assert riser.account == 'Transocean'
    assert riser.has_buoyancy is False


def test_get_riser_names_the_rig_where_an_inspection_names_the_site():
    riser = Riser.from_merit(load('get_riser.json')['riser'])
    assert riser.site_name == 'Deepwater Corcovado - Offshore'


def test_integer_status_does_not_crash():
    """
    getRiser sends `status: 4`, an integer, where an inspection sends
    `{"id": 2, "name": "PENDING"}`. Reaching for .name on the integer raised
    AttributeError -- the model could not read a real riser at all.

    The integer is now resolved through Merit's catalogues rather than
    carried as a digit.
    """
    riser = Riser.from_merit(load('get_riser.json')['riser'])
    assert riser.status == 'SIGNIFICANT'


def test_component_and_sub_component_names_are_the_readable_ones():
    """Merit ships "Box-End" beside the key `box`; a report wants the former."""
    subs = Inspection.from_merit(load('get_inspection.json')).sub_components
    assert {s.component for s in subs} == {'Box-End', 'Main Tube', 'Pin-End'}
    assert 'Riser Hardware' in {s.name for s in subs}
    assert 'ariserHardware' not in {s.name for s in subs}


def test_grades_arrive_as_strings():
    """Merit sends `{"id": "3"}`, not `{"id": 3}`."""
    subs = Inspection.from_merit(load('get_inspection.json')).sub_components
    assert any(s.grade == 3 for s in subs)


def test_a_sub_component_without_a_condition_grades_zero():
    """NDT rows carry no condition at all."""
    subs = Inspection.from_merit(load('get_inspection.json')).sub_components
    ndt = next(s for s in subs if s.name == 'NDT')
    assert ndt.condition is None
    assert ndt.grade == 0


def test_self_nested_ids_are_not_read_as_a_grade():
    """
    A real response contains `preRepairThreadCondition: {"id": {"id": {...}}}`.
    int() of a dict would raise; it is not a grade and must not become one.
    """
    from domain import Condition
    assert Condition.from_merit({'id': {'id': {'id': None}}}) is None


def test_notes_survive_the_translation():
    subs = Inspection.from_merit(load('get_inspection.json')).sub_components
    hardware = next(s for s in subs if s.name == 'Riser Hardware')
    assert 'Thrust Collar' in hardware.notes


# --- guarding the known gap -----------------------------------------------

def test_a_sub_component_keeps_the_detailed_condition_fields():
    """
    features/disposition/hmh.py reads sub-component fields the model once
    dropped, so moving the report onto SubComponent would have lost workbook
    columns. domain/GAPS.md says `recorded` now keeps every key Merit sent
    bar the four it names; this is that promise, checked on a part.

    (It was a check that the class's source did not mention the fields --
    which went on passing after `recorded` had closed the gap.)
    """
    from domain.model import SubComponent

    sent = {'name': 'Choke Line', 'notes': 'n', 'attachments': [],
            'condition': {'id': '2'},
            'preRepair': {'wall': {'id': '3'}},
            'preRepairSurfaceFinish': {'pitting': {'A': {'id': '2'}}},
            'postRepairSurfaceFinish': {'pitting': {'A': {'id': '1'}}},
            'liftingToolProfile': {'id': '1'}}
    part = SubComponent.from_merit('Box-End', 'chokeLine', sent)
    for key in ('preRepair', 'preRepairSurfaceFinish',
                'postRepairSurfaceFinish', 'liftingToolProfile'):
        assert part.recorded[key] == sent[key], key
    for named in ('name', 'notes', 'attachments', 'condition'):
        assert named not in part.recorded, named


def test_gaps_are_written_down():
    """A model that looks finished is worse than one that admits its omissions."""
    import pathlib
    gaps = pathlib.Path(__file__).parent.parent / 'domain' / 'GAPS.md'
    assert gaps.exists(), "domain/GAPS.md records what the model does not carry"
