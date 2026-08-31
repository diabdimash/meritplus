"""
Merit's six figures in one request instead of six.

Six filtered searches were made every read to arrive at the same six numbers.
Measured on a real fleet they were 4.8 seconds of a 5.7 second read, and one
of them -- searchRisers with `overdue` -- took 3.98 seconds to count
fifty-nine joints. Merit's own screens do not do that; they ask
searchStatusDashboard once.
"""
import json
import pathlib
from types import SimpleNamespace

import pytest

from core.api_client import MeritAPIClient
from features.analytics import merit

HERE = pathlib.Path(__file__).parent / 'fixtures'
CAPTURED = json.loads((HERE / 'search_status_dashboard.json')
                      .read_text(encoding='utf-8'))


class FakeResponse:
    def __init__(self, body, status=200):
        self.status_code = status
        self._body = body

    def json(self):
        return self._body


def client(body, status=200):
    api = MeritAPIClient(SimpleNamespace())
    api.asked = []

    def request(method, url, json=None, **kw):
        # `_asking` is read here, at request time, because that is when the
        # real _make_request reads it -- and the fake has replaced the very
        # method that does the timing, so the ledger stays empty.
        api.asked.append({'url': url, 'json': json,
                          'as': getattr(api._local, 'asking', None)})
        return FakeResponse(body, status)

    api._make_request = request
    return api


def test_the_captured_answer_gives_every_one_of_the_six():
    """
    Read off Merit's own payload rather than guessed. `duecount` 42 and
    `overduecount` 59 are the same numbers the two slow searches returned
    for the same fleet, which is what says the mapping is right.
    """
    found = merit.from_dashboard(
        {'sites': CAPTURED['data']['sitesWithStatusInfo']})
    assert set(found) == set(merit.BY_KEY)
    assert found['assessments_due'].total == 42
    assert found['inspections_due'].total == 59
    assert found['assessments_new_draft'].total == 0
    assert found['assessments_pending'].total == 0
    assert found['inspections_draft'].total == 0
    assert found['inspections_pending'].total == 0
    assert all(one.known for one in found.values())


def test_a_figure_off_the_dashboard_is_still_a_way_in():
    """
    Counts arrive without rows -- that is what makes it one request. A
    figure of forty-two that opened nothing would look broken.
    """
    found = merit.from_dashboard(
        {'sites': CAPTURED['data']['sitesWithStatusInfo']})
    due = found['assessments_due']
    assert due.rows == [] and due.counted_only
    assert due.openable, 'forty-two joints and no way to see which'
    assert not found['assessments_pending'].openable, 'nought opens nothing'


def test_sites_are_added_up():
    """
    Merit answered three site ids with one entry, so it may be aggregating
    already. Summing is right either way and stays right if it starts
    sending one entry per site.
    """
    one = CAPTURED['data']['sitesWithStatusInfo'][0]
    found = merit.from_dashboard({'sites': [one, one, one]})
    assert found['assessments_due'].total == 126
    assert found['inspections_due'].total == 177


def test_a_figure_merit_did_not_send_is_unknown_not_nought():
    """
    Nought reads as good news. "No assessments are due" is the most
    expensive wrong answer this page can give.
    """
    found = merit.from_dashboard({'sites': [{'assessments': {'duecount': 4}}]})
    assert found['assessments_due'].total == 4
    assert found['inspections_due'].total is None
    assert not found['inspections_due'].known


def test_an_empty_answer_gives_nothing_rather_than_six_noughts():
    assert merit.from_dashboard({}) == {}
    assert merit.from_dashboard({'sites': []}) == {}


def test_one_request_where_it_used_to_be_six():
    api = client(CAPTURED)
    found = merit.read(None, ['s-1', 's-2', 's-3'], api=api)
    assert len(api.asked) == 1, [one['url'] for one in api.asked]
    assert api.asked[0]['url'].endswith('/searchStatusDashboard')
    assert api.asked[0]['json'] == {
        'data': {'filters': {'status': [],
                             'siteids': ['s-1', 's-2', 's-3']}}}
    assert found['inspections_due'].total == 59


def test_a_narrowed_filter_falls_back_to_the_searches():
    """
    The dashboard takes site ids and nothing else. Answering "assessments
    due on condition 5" with the unnarrowed number would be worse than
    taking longer over it.
    """
    api = client({'assessments': [], 'total': 0})
    merit.read(None, ['s-1'],
               merit.Filters(conditions=(5,)), api=api)
    assert len(api.asked) == 6, 'the dashboard cannot answer that question'
    assert not any(one['url'].endswith('/searchStatusDashboard')
                   for one in api.asked)


def test_a_dashboard_that_answers_for_four_of_six_is_not_used():
    """
    A page cannot be built on two figures nobody knows. Better to spend the
    requests than to guess at them.
    """
    api = client({'data': {'sitesWithStatusInfo': [
        {'assessments': {'draftcount': 0, 'pendingcount': 0, 'duecount': 42}}]},
        'success': True})
    merit.read(None, ['s-1'], api=api)
    assert len(api.asked) == 7, 'one dashboard try, then all six searches'


def test_a_dashboard_that_fails_falls_back_rather_than_failing():
    """Six slow right answers beat one fast absent one."""
    api = client({}, status=500)
    found = merit.read(None, ['s-1'], api=api)
    assert len(api.asked) == 7
    assert set(found) == set(merit.BY_KEY)


def test_nothing_is_asked_when_no_rig_is_picked():
    api = client(CAPTURED)
    assert merit.read(None, []) == {}
    assert merit.read(None, [], api=api) == {}
    assert api.asked == []


def test_opening_one_figure_searches_for_that_one_only():
    api = client({'risers': [{'id': 'r-1'}], 'total': 1})
    tally = merit.rows_behind(None, 'assessments_due', ['s-1'], api=api)
    assert len(api.asked) == 1
    assert api.asked[0]['url'].endswith('/searchRisers')
    assert api.asked[0]['json']['data']['filters']['assessmentDue'] is True
    assert [row['id'] for row in tally.rows] == ['r-1']


def test_opening_a_figure_that_is_not_one_of_the_six_asks_nothing():
    api = client({})
    assert not merit.rows_behind(None, 'nonsense', ['s-1'], api=api).known
    assert api.asked == []


@pytest.mark.parametrize('key,expected', [
    ('assessments_due', 'searchRisers'),
    ('inspections_due', 'searchRisers'),
    ('assessments_pending', 'searchAssessments'),
    ('inspections_draft', 'searchInspections'),
])
def test_the_timings_can_tell_the_six_apart(key, expected):
    """
    Two figures are the same endpoint with different filters, and one of
    them cost 3.98s while the other cost 431ms. A report that only knew
    they were both searchRisers could not say which to take up with Merit.
    """
    assert merit._endpoint(merit.BY_KEY[key]) == expected
    api = client({'risers': [], 'total': 0})
    merit.rows_behind(None, key, ['s-1'], api=api)
    assert api.asked[0]['as'] == f'{expected} ({key})'
