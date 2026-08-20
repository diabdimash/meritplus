"""
The COS column rules.

These decide what goes on a certificate that is sent to a customer and that
licenses a riser joint for another year of service, so each rule is pinned
separately and the awkward cases are pinned deliberately: a joint with no
buoyancy, a depth outside the ratings in use, a 29 February inspection, and a
sheet where the serial is missing but the joint number is not.
"""

from datetime import datetime

import pytest

from features.cos import codes, fill
from features.cos.fill import JointFacts


@pytest.fixture(autouse=True)
def known_codes(monkeypatch):
    """The dictionaries as shipped, without touching whatever is on disk."""
    monkeypatch.setattr(codes, '_cache', {
        'customers': {'Transocean': '1001', 'Constellation': '1003'},
        'rigs': {'Deepwater Aquila': 'DAQ'},
    })


def facts(**overrides) -> JointFacts:
    base = dict(serial='11053607-001', joint_number='DAQ-087',
                riser_id='r1', has_buoyancy=False, water_depth=None,
                last_inspection=datetime(2026, 8, 10))
    base.update(overrides)
    return JointFacts(**base)


def row(**overrides) -> dict:
    base = {'certNum': '', 'SerialNum': '', 'RFID': '', 'CustomerRefNum': '',
            'BuoyRating': '', 'Zones': '', 'IssueDate': '', 'NextInspectDate': ''}
    base.update(overrides)
    return base


# -- column F, the buoyancy rating -----------------------------------------

def test_a_joint_with_no_buoyancy_is_slick():
    assert fill.buoyancy_rating(facts(has_buoyancy=False)) == 'Slick'


def test_a_buoyant_joint_takes_the_water_depth_in_feet():
    assert fill.buoyancy_rating(
        facts(has_buoyancy=True, water_depth=6000)) == "6000'"


def test_a_depth_merit_holds_as_a_float_does_not_gain_a_decimal_point():
    assert fill.buoyancy_rating(
        facts(has_buoyancy=True, water_depth=10000.0)) == "10000'"


def test_a_depth_outside_the_ratings_in_use_is_written_as_merit_holds_it():
    """Rounding 7500 up to 8000 would licence a depth the modules are not rated for."""
    rating = fill.buoyancy_rating(facts(has_buoyancy=True, water_depth=7500))
    assert rating == "7500'"
    assert not fill.is_known_rating(rating)


def test_a_buoyant_joint_with_no_depth_gets_no_rating_rather_than_a_guess():
    assert fill.buoyancy_rating(facts(has_buoyancy=True, water_depth=None)) == ''


def test_a_joint_merit_was_never_asked_about_gets_no_rating():
    assert fill.buoyancy_rating(facts(has_buoyancy=None)) == ''


@pytest.mark.parametrize('rating', ['Slick', "2000'", "4000'", "6000'",
                                    "8000'", "10000'"])
def test_the_ratings_in_use_are_recognised(rating):
    assert fill.is_known_rating(rating)


# -- column G, which follows from F ----------------------------------------

def test_a_slick_joint_may_run_in_every_zone():
    assert fill.zones_for('Slick') == 'A, B, C, D, E'


@pytest.mark.parametrize('rating', ["2000'", "4000'", "6000'", "8000'", "10000'"])
def test_a_buoyant_joint_is_limited_to_the_middle_zones(rating):
    assert fill.zones_for(rating) == 'B, C, D'


def test_no_rating_means_no_zones_rather_than_all_of_them():
    assert fill.zones_for('') == ''


# -- columns H and I -------------------------------------------------------

def test_the_next_inspection_is_one_year_on():
    assert fill.next_inspection(datetime(2026, 8, 10)) == datetime(2027, 8, 10)


def test_a_leap_day_inspection_lands_on_the_28th_and_not_on_1_march():
    assert fill.next_inspection(datetime(2028, 2, 29)) == datetime(2029, 2, 28)


def test_a_date_is_written_the_way_a_certificate_writes_it():
    assert fill.format_date(datetime(2026, 8, 10)) == '10-Aug-26'


def test_a_missing_inspection_gives_no_date():
    assert fill.next_inspection(None) is None
    assert fill.format_date(None) == ''


# -- which column identifies the joint -------------------------------------

def test_the_serial_identifies_the_joint_when_it_is_there():
    assert fill.key_of(row(SerialNum='11053607-001')) == 'SerialNum'


def test_the_reference_identifies_it_when_the_serial_is_not():
    assert fill.key_of(row(CustomerRefNum='DAQ-087')) == 'CustomerRefNum'


def test_the_serial_wins_when_both_are_there():
    """A joint number is only unique within a rig; a serial is not."""
    assert fill.key_of(row(SerialNum='1', CustomerRefNum='2')) == 'SerialNum'


def test_a_row_with_neither_cannot_be_filled():
    result = fill.fill_row(row(), facts(), 'Transocean', 'Deepwater Aquila')
    assert not result.ok
    assert 'nothing to identify the joint by' in result.problems[0]


# -- filling ---------------------------------------------------------------

def test_a_row_with_only_a_serial_gets_everything_else():
    result = fill.fill_row(row(SerialNum='11053607-001'), facts(),
                           'Transocean', 'Deepwater Aquila',
                           year=2026, revision=1)
    assert result.ok, result.problems
    assert result.row['CustomerRefNum'] == 'DAQ-087'
    assert result.row['BuoyRating'] == 'Slick'
    assert result.row['Zones'] == 'A, B, C, D, E'
    assert result.row['IssueDate'] == datetime(2026, 8, 10)
    assert result.row['NextInspectDate'] == datetime(2027, 8, 10)
    assert fill.format_date(result.row['IssueDate']) == '10-Aug-26'
    assert result.row['certNum'] == '1001-DAQ-DAQ087-11053607001-26-1'


def test_the_key_column_is_never_written_to():
    """Whatever identified the joint is what the user typed, and it stands."""
    supplied = row(SerialNum='11053607-001')
    result = fill.fill_row(supplied, facts(serial='SOMETHING-ELSE'),
                           'Transocean', 'Deepwater Aquila')
    assert result.row['SerialNum'] == '11053607-001'
    assert 'SerialNum' not in result.changed


def test_a_row_keyed_on_the_reference_gets_its_serial_filled():
    result = fill.fill_row(row(CustomerRefNum='DAQ-087'), facts(),
                           'Transocean', 'Deepwater Aquila', year=2026)
    assert result.ok, result.problems
    assert result.row['SerialNum'] == '11053607-001'
    assert result.row['CustomerRefNum'] == 'DAQ-087'


def test_filling_missing_only_leaves_what_somebody_already_entered():
    already = row(SerialNum='11053607-001', BuoyRating="8000'", Zones='B, C, D')
    result = fill.fill_row(already, facts(has_buoyancy=False),
                           'Transocean', 'Deepwater Aquila', overwrite=False)
    assert result.row['BuoyRating'] == "8000'"
    assert result.row['Zones'] == 'B, C, D'


def test_filling_everything_recomputes_what_somebody_already_entered():
    already = row(SerialNum='11053607-001', BuoyRating="8000'", Zones='B, C, D')
    result = fill.fill_row(already, facts(has_buoyancy=False),
                           'Transocean', 'Deepwater Aquila', overwrite=True)
    assert result.row['BuoyRating'] == 'Slick'
    assert result.row['Zones'] == 'A, B, C, D, E'


def test_rfid_is_never_touched_because_merit_does_not_hold_it():
    supplied = row(SerialNum='11053607-001', RFID='E280-1160-6000')
    result = fill.fill_row(supplied, facts(), 'Transocean', 'Deepwater Aquila',
                           overwrite=True)
    assert result.row['RFID'] == 'E280-1160-6000'
    assert 'RFID' not in result.changed


def test_a_joint_with_no_inspection_gets_no_dates_and_says_so():
    result = fill.fill_row(row(SerialNum='11053607-001'),
                           facts(last_inspection=None),
                           'Transocean', 'Deepwater Aquila')
    assert result.row['IssueDate'] == ''
    assert not result.ok
    assert any('No inspection' in p for p in result.problems)


def test_an_unknown_rig_stops_the_row_rather_than_inventing_a_code():
    result = fill.fill_row(row(SerialNum='11053607-001'), facts(),
                           'Transocean', 'Rig That Was Never Added')
    assert result.row['certNum'] == ''
    assert any('never guessed' in p for p in result.problems)


def test_an_odd_rating_fills_the_cell_and_still_flags_the_row():
    result = fill.fill_row(row(SerialNum='11053607-001'),
                           facts(has_buoyancy=True, water_depth=7500),
                           'Transocean', 'Deepwater Aquila')
    assert result.row['BuoyRating'] == "7500'"
    assert result.row['Zones'] == 'B, C, D'
    assert any('not one of the ratings in use' in p for p in result.problems)


def test_filling_reports_which_columns_it_touched():
    result = fill.fill_row(row(SerialNum='11053607-001'), facts(),
                           'Transocean', 'Deepwater Aquila', year=2026)
    assert set(result.changed) == {'CustomerRefNum', 'BuoyRating', 'Zones',
                                   'IssueDate', 'NextInspectDate', 'certNum'}
