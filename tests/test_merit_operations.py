"""
Reading Merit's operations: the wells a rig drills, and their daily rows.

This branch of Merit had never been read here, although its consequences
had: an assessment's AssetSummary is these daily rows aggregated -- days
wet, average mud weight, worst wave height, and the fatigue life computed
from them -- so an engineer could read the figure and never the readings
behind it.

The wire format is taken from a working Merit integration rather than
guessed, which is why the payload shape is asserted here field by field: if
searchOperations is sent siteids inside `filters` where it wants them beside
them, Merit answers with every rig the user can see rather than refusing,
and a report would quietly cover the wrong fleet.
"""
from datetime import datetime
from unittest import mock

import pytest

from core.api_client import MeritAPIClient
from domain.operations import DailyReport, Operation, OperationDetail


class FakeAuth:
    """Enough of an AuthManager for the client to make a request through."""

    def __init__(self):
        self.cookies = {'session': 'abc'}
        self.session = mock.Mock()

    def get_session_headers(self):
        return {'Content-Type': 'application/json'}

    def answer(self, status=200, body=None):
        response = mock.Mock(status_code=status)
        response.json = lambda: (body if body is not None else {'success': True})
        self.session.request.return_value = response
        return response


@pytest.fixture
def auth():
    return FakeAuth()


@pytest.fixture
def client(auth):
    return MeritAPIClient(auth)


def sent(auth):
    """The JSON body of the last request."""
    return auth.session.request.call_args.kwargs.get('json')


def url_of(auth):
    args = auth.session.request.call_args.args
    return args[1] if len(args) > 1 else \
        auth.session.request.call_args.kwargs.get('url', '')


AN_OPERATION = {
    'id': 'op-1', 'wellName': 'Whale 4', 'wellAPINumber': '608174019900',
    'site': {'id': 'rig-1', 'name': 'Tidal Action'},
    'latchDate': 1761912000, 'unlatchDate': None,
    'operator': {'id': 7}, 'waterDepth': '1890.5', 'status': 2,
}


# -- searching a rig's wells ---------------------------------------------

def test_the_search_asks_merit_the_way_merit_expects(client, auth):
    auth.answer(body={'success': True,
                      'data': {'operations': [AN_OPERATION], 'total': 1}})
    client.search_operations(['rig-1'])

    body = sent(auth)['data']
    assert body['siteids'] == ['rig-1'], \
        'siteids sits beside filters, not inside them'
    assert body['filters'] == {'confirmedWells': [], 'latchedWells': []}
    assert body['sortCol'] == 'latchdate' and body['sortDir'] == 'desc'
    assert 'searchOperations' in url_of(auth)


def test_the_wells_come_back_as_rows(client, auth):
    auth.answer(body={'success': True,
                      'data': {'operations': [AN_OPERATION], 'total': 1}})
    rows = client.search_operations(['rig-1'])
    assert [row['id'] for row in rows] == ['op-1']


def test_a_caller_can_narrow_on_merits_own_filters(client, auth):
    auth.answer(body={'success': True, 'data': {'operations': [], 'total': 0}})
    client.search_operations(['rig-1'], latchedWells=['op-9'])
    assert sent(auth)['data']['filters']['latchedWells'] == ['op-9']
    assert sent(auth)['data']['filters']['confirmedWells'] == []


def test_a_refused_search_is_no_rows_rather_than_a_crash(client, auth):
    auth.answer(status=500, body={'error': 'nope'})
    assert client.search_operations(['rig-1']) == []


# -- one well, whole ------------------------------------------------------

DETAIL = {'success': True, 'data': {'operation': {
    **AN_OPERATION,
    'wellApiNumber': '608174019900',      # the detail spells it differently
    'rig': {'id': 'rig-1', 'name': 'Tidal Action'},
    'bopHeight': '18.3', 'slipJointLength': '55.1', 'slipJointStroke': '15',
    'rkbToWellhead': '1925.2', 'rkbToFlexball': '1900',
    'flexballToTelescope': '12.5', 'fieldName': 'Whale',
    'latitude': '27.1', 'longitude': '-90.4',
}, 'canEditOperation': True}}


def test_the_detail_carries_the_rig_geometry(client, auth):
    auth.answer(body=DETAIL)
    got = OperationDetail.from_merit(client.get_operation('op-1'))
    assert got.bop_height == 18.3
    assert got.slip_joint_stroke == 15.0
    assert got.rkb_to_wellhead == 1925.2
    assert got.field_name == 'Whale'
    assert got.operation.well_name == 'Whale 4'


def test_asking_for_no_operation_makes_no_request(client, auth):
    assert client.get_operation('') is None
    auth.session.request.assert_not_called()


def test_a_detail_merit_will_not_give_is_none(client, auth):
    auth.answer(status=404, body={})
    assert client.get_operation('op-1') is None


# -- the daily rows -------------------------------------------------------

A_DAY = {
    'id': 'day-1', 'operationId': 'op-1', 'date': 1761912000,
    'maxSurfaceCurrent': 1.2, 'maxWaveHeight': 3.4, 'wavePeriod': 8.0,
    'maxSeabedCurrent': 0.3, 'currentDuration': 6,
    'maxRiserAngle': 1, 'maxOverpull': 120, 'minOverpull': 80,
    'mudWeight': 12.5, 'vesselOffset': 1.1, 'abnormalities': 'Squall 0400',
}


def test_the_daily_rows_come_back_for_one_operation(client, auth):
    auth.answer(body={'success': True, 'data': {'dailyReports': [A_DAY]}})
    rows = client.get_daily_reports('op-1')
    assert [row['id'] for row in rows] == ['day-1']
    assert 'operationid=op-1' in url_of(auth)
    assert 'days=365' in url_of(auth), 'a year by default'


def test_the_lookback_can_be_widened(client, auth):
    auth.answer(body={'success': True, 'data': {'dailyReports': []}})
    client.get_daily_reports('op-1', days=1000)
    assert 'days=1000' in url_of(auth)


def test_no_operation_asks_merit_nothing(client, auth):
    assert client.get_daily_reports('') == []
    auth.session.request.assert_not_called()


@pytest.mark.parametrize('body', [
    {'success': True, 'data': {}},
    {'success': True, 'data': {'dailyReports': None}},
    {},
])
def test_a_shape_that_is_not_rows_is_no_rows(client, auth, body):
    auth.answer(body=body)
    assert client.get_daily_reports('op-1') == []


# -- reading them ---------------------------------------------------------

def test_an_operation_reads_off_the_search_row():
    got = Operation.from_merit(AN_OPERATION)
    assert got.id == 'op-1'
    assert got.well_name == 'Whale 4'
    assert got.well_api_number == '608174019900'
    assert got.rig_name == 'Tidal Action'
    assert got.operator_id == 7
    assert got.water_depth == 1890.5, 'Merit sends numbers as strings'
    assert got.status == 2


def test_both_spellings_of_the_api_number_are_read():
    """The search says wellAPINumber and the detail says wellApiNumber."""
    assert Operation.from_merit({'wellAPINumber': 'A'}).well_api_number == 'A'
    assert Operation.from_merit({'wellApiNumber': 'B'}).well_api_number == 'B'


def test_an_operator_sent_bare_reads_the_same_as_one_in_an_object():
    assert Operation.from_merit({'operator': 7}).operator_id == 7
    assert Operation.from_merit({'operator': {'id': 7}}).operator_id == 7


def test_a_well_with_no_unlatch_date_is_still_running():
    assert Operation.from_merit(AN_OPERATION).running is True
    assert Operation.from_merit({**AN_OPERATION,
                           'unlatchDate': 1761912000 + 86400 * 30}).running \
        is False


def test_how_long_the_riser_was_on_the_well():
    thirty = {**AN_OPERATION, 'unlatchDate': 1761912000 + 86400 * 30}
    assert Operation.from_merit(thirty).days == 30
    assert Operation.from_merit(AN_OPERATION).days is None, 'still running'


def test_a_well_spanning_the_clock_change_is_not_a_day_short():
    """
    Caught by the first run of the test above: 31 Oct to 30 Nov is thirty
    calendar days and, read in local time either side of the clocks going
    back, twenty-nine days and twenty-three hours. Truncating made a thirty
    day well twenty-nine, and days wet reaches a fatigue calculation.
    """
    import time
    if time.localtime(1761912000).tm_isdst == time.localtime(
            1761912000 + 86400 * 30).tm_isdst:
        pytest.skip('this machine is not on a clock that changes here')
    across = {**AN_OPERATION, 'unlatchDate': 1761912000 + 86400 * 30}
    got = Operation.from_merit(across)
    assert (got.unlatched - got.latched).days == 29, 'the trap is still there'
    assert got.days == 30, 'and it is handled'


def test_a_daily_row_reads_every_reading():
    got = DailyReport.from_merit(A_DAY)
    assert got.id == 'day-1' and got.operation_id == 'op-1'
    assert got.max_wave_height == 3.4
    assert got.wave_period == 8.0
    assert got.max_riser_angle == 1.0
    assert got.mud_weight == 12.5
    assert got.abnormalities == 'Squall 0400'


def test_a_missing_reading_stays_missing_rather_than_becoming_zero():
    """
    A day with no wave height recorded is not a day of flat sea. Merit's
    rows are routinely part-filled -- weather from one system, overpull
    typed by a person -- and a zero would travel into an assessment's
    averages as a real measurement.
    """
    got = DailyReport.from_merit({'id': 'd', 'date': 1761912000,
                            'maxWaveHeight': None, 'mudWeight': ''})
    assert got.max_wave_height is None
    assert got.mud_weight is None
    assert got.max_riser_angle is None


def test_a_zero_reading_is_kept_as_a_zero():
    got = DailyReport.from_merit({'id': 'd', 'maxRiserAngle': 0})
    assert got.max_riser_angle == 0.0
    assert got.max_riser_angle is not None


def test_a_day_with_nothing_on_it_says_so():
    assert DailyReport.from_merit({'id': 'd', 'date': 1761912000}).recorded is False
    assert DailyReport.from_merit(A_DAY).recorded is True


def test_the_operation_id_is_taken_from_the_call_when_the_row_omits_it():
    got = DailyReport.from_merit({'id': 'd'}, operation_id='op-2')
    assert got.operation_id == 'op-2'


def test_dates_are_read_the_way_the_rest_of_this_app_reads_them():
    """
    Local time, which the container fixes to America/Chicago. Every other
    date here is read the same way and a report joining a daily row to an
    inspection must not mix two conventions.
    """
    expected = datetime.fromtimestamp(1761912000)
    assert Operation.from_merit(AN_OPERATION).latched == expected
    assert DailyReport.from_merit(A_DAY).day == expected


# -- what an operator is called -------------------------------------------

def test_the_operator_catalogue_is_not_here_yet_and_says_nothing():
    """
    Merit sends `operator` as a bare id and the names live in the Operators
    catalogue, which /getAllCatalogs returns beside the twenty-three
    already in domain/catalogs.json. That file was captured before anything
    here read operations, so this is blank until it is refreshed -- blank
    rather than the number, because a column headed Operator showing 7
    reads as data and a blank reads as something missing.
    """
    from domain import catalog
    assert catalog.operator_name(7) == ''
    assert catalog.operator_name(None) == ''
    assert 'Operators' not in catalog.catalogs(), \
        'refresh catalogs.json and this test should be rewritten'
