"""
Assessments, checked against a real getAssessment response.

Merit flattens two collections into field names here -- eighteen keys for six
parts' box/pin/remaining-life, six more for three welds. These pin the gathering
back into lists, and the handful of values Merit sends as bare integers whose
meanings it does not send.
"""

import json
import pathlib

import pytest

from domain import Anomaly, Assessment, AssetSummary, Weld

FIXTURES = pathlib.Path(__file__).parent / 'fixtures'


@pytest.fixture
def raw():
    return json.loads((FIXTURES / 'get_assessment.json').read_text())


@pytest.fixture
def assessment(raw):
    return Assessment.from_merit(raw)


# --- the assessment itself ------------------------------------------------

def test_assessment_parses(assessment):
    assert assessment.id == '38b9aaa6-cecf-11ef-9c2a-0242ac120003'
    assert assessment.riser_id == '4ed98cc8-cd2d-11ef-b15e-0242ac120003'
    assert assessment.assessed_date.year == 2025
    assert 'repaired at AFG' in assessment.notes


def test_doubled_spaces_in_the_assessor_name_are_collapsed():
    """Merit sent "Drew  Freeman" with two spaces."""
    a = Assessment.from_merit({'id': 'x', 'assessor': 'Drew  Freeman'})
    assert a.assessor == 'Drew Freeman'


def test_dates_are_epoch_seconds(assessment):
    assert assessment.next_inspection.year == 2025
    assert assessment.last_annual_inspection.year == 2024
    # Nulls stay null rather than becoming the epoch.
    assert assessment.last_major_inspection is None
    assert assessment.current_expiry is None


def test_integer_codes_are_kept_as_integers(assessment):
    """
    Merit sends no names for these. Guessing at meanings would be inventing
    domain language; they are carried through as-is until Merit tells us more.
    """
    assert assessment.status == 3
    assert assessment.riser_state == 3
    assert assessment.present_riser_status == 4
    assert assessment.aux_lines_status == 4
    assert assessment.zone_assessed_against == 1
    assert assessment.next_inspection_type == 1


# --- anomalies ------------------------------------------------------------

def test_flattened_anomaly_fields_become_a_list(assessment):
    """chokeLineBoxAnomaly + chokeLinePinAnomaly + ... -> one Anomaly each."""
    assert [a.part for a in assessment.anomalies] == [
        'Choke Line', 'Hydraulic Line 1', 'Hydraulic Line 2',
        'Kill Line', 'Main Tube', 'Mud Boost',
    ]


def test_anomaly_carries_both_ends(assessment):
    main_tube = next(a for a in assessment.anomalies if a.part == 'Main Tube')
    assert main_tube.box == 3
    assert main_tube.pin == 2


def test_worst_end_drives_the_part(assessment):
    main_tube = next(a for a in assessment.anomalies if a.part == 'Main Tube')
    assert main_tube.worst == 3


def test_worst_anomaly_across_the_riser(assessment):
    """Mud Boost has a pin at 4 -- the worst on this riser."""
    assert assessment.worst_anomaly.part == 'Mud Boost'
    assert assessment.worst_anomaly.worst == 4


def test_unrecorded_anomalies_are_separable():
    a = Assessment.from_merit({'id': 'x', 'chokeLineBoxAnomaly': 2})
    assert len(a.anomalies) == 6           # every part is represented
    assert len(a.recorded_anomalies) == 1  # only one was graded
    assert a.recorded_anomalies[0].part == 'Choke Line'


def test_an_assessment_with_no_anomalies_has_no_worst():
    assert Assessment.from_merit({'id': 'x'}).worst_anomaly is None


def test_zero_is_a_recorded_anomaly_not_an_absent_one():
    a = Assessment.from_merit({'id': 'x', 'mainTubeBoxAnomaly': 0})
    main_tube = next(x for x in a.anomalies if x.part == 'Main Tube')
    assert main_tube.box == 0
    assert main_tube.is_recorded is True


# --- welds ----------------------------------------------------------------

def test_welds_become_a_list(assessment):
    assert [w.name for w in assessment.welds] == ['A', 'B', 'C']
    # None recorded on this riser.
    assert [w for w in assessment.welds if w.is_recorded] == []


def test_a_recorded_weld():
    a = Assessment.from_merit({'id': 'x', 'weldBCondition': 3, 'weldBLife': 12.5})
    weld_b = next(w for w in a.welds if w.name == 'B')
    assert weld_b.condition == 3
    assert weld_b.life == 12.5
    assert weld_b.is_recorded is True


# --- service history ------------------------------------------------------

def test_asset_summary_parses_pascal_case(assessment):
    """assetSummary is the only response using PascalCase keys."""
    summary = assessment.asset_summary
    assert summary.days_wet == 293
    assert summary.zone_days == [402, 0, 0, 0, 0]
    assert summary.max_mud_weight == 11
    assert round(summary.avg_max_wave_height, 2) == 4.61


def test_absent_asset_summary_is_none():
    assert Assessment.from_merit({'id': 'x'}).asset_summary is None


# --- what it hangs off ----------------------------------------------------

def test_the_riser_comes_from_the_response_not_the_inspections(assessment):
    """
    Inspections embedded in an assessment carry no riser of their own -- it
    sits at the top level, so it is read from there.
    """
    assert assessment.riser.joint_number == '17'
    assert assessment.riser.serial_number == '20084471-2885'
    assert assessment.riser.site_name == 'Deepwater Corcovado - Offshore'
    assert all(i.riser is None for i in assessment.inspections)


def test_embedded_inspections_parse(assessment):
    """The riser's history: an Annual and an Ad Hoc, both confirmed."""
    assert len(assessment.inspections) == 2
    assert all(i.status == 'CONFIRMED' for i in assessment.inspections)
    assert {i.type for i in assessment.inspections} == {'annual', 'adhoc'}
    assert assessment.inspections[0].sub_components[0].name == 'Riser Hardware'


def test_a_bare_assessment_body_parses_without_the_envelope(raw):
    """Search results return assessments without the getAssessment wrapper."""
    bare = Assessment.from_merit(raw['assessment'])
    assert bare.id == raw['assessment']['id']
    assert bare.riser is None
    assert bare.asset_summary is None
