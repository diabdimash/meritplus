"""
The three bolt-and-insert calls, beside what Merit's own screen sends.

The search wraps its request in `data` like every other search: sent bare,
Merit answers 500 with {"error":"'data'"}, the KeyError this app has met
before on changeInspectionStatus. The browser's "Request Payload" view shows
the inner object, which is how the wrapper was missed the first time. The
response has the list and the total at the top, as captured.
"""

import json
import pathlib
from types import SimpleNamespace

import pytest

from core.api_client import MeritAPIClient, _with_page

FIXTURES = pathlib.Path(__file__).parent / 'fixtures'
SEARCH = json.loads((FIXTURES / 'search_bolts_inspections.json').read_text())
RECORD = json.loads((FIXTURES / 'get_bolts_inspection.json').read_text())
SITE = 'c220e4f2-3c7c-11ea-91fd-0e6ba5b74c62'


class _NoTiming:
    def measure(self, *_a, **_k):
        from contextlib import contextmanager

        @contextmanager
        def _nothing():
            yield SimpleNamespace(ok=True, size=0)

        return _nothing()

    def note_rows(self, *_a, **_k):
        pass


class Reply:
    def __init__(self, code=200, body=None):
        self.status_code = code
        self._body = body if body is not None else {}
        self.content = b'{}'
        self.headers = {}

    def __bool__(self):
        return self.status_code < 400

    @property
    def text(self):
        return json.dumps(self._body)

    def json(self):
        return self._body


@pytest.fixture
def client():
    """A client whose every request is recorded rather than sent."""
    api = MeritAPIClient.__new__(MeritAPIClient)
    api.base_url = 'https://merit.example'
    api.auth = SimpleNamespace(get_session_headers=lambda: {}, cookies={})
    api.sent = []
    api.reply = Reply()
    api._rosters = {}
    api._last_total = None
    api._last_reading = None
    api._local = SimpleNamespace(asking=None)
    api.shortfalls = []
    api.underserved = []
    api.timing = _NoTiming()

    def _make_request(method, url, **kwargs):
        api.sent.append({'method': method, 'url': url, **kwargs})
        return api.reply

    api._make_request = _make_request
    return api


# -- paging follows the payload -------------------------------------------

def test_a_payload_that_keeps_its_page_at_the_top_is_paged_at_the_top():
    asked = _with_page({'term': '', 'page': 1, 'count': 100,
                        'filters': {}}, 3, 100)
    assert asked['page'] == 3 and asked['count'] == 100
    assert 'data' not in asked


def test_a_wrapped_payload_is_still_paged_under_data():
    asked = _with_page({'data': {'page': 1, 'count': 50}}, 2, 50)
    assert asked['data']['page'] == 2
    assert 'page' not in asked


# -- the search -------------------------------------------------------------

def test_the_search_is_shaped_as_merit_sends_it(client):
    client.reply = Reply(body={'inspections': SEARCH['inspections'],
                               'total': 2})
    client.search_bolt_inspections([SITE], asset_type=0)
    sent = client.sent[0]
    assert sent['url'].endswith('/searchBoltsAndInsertsInspections')
    assert set(sent['json']) == {'data'}, \
        'wrapped: sent bare, Merit answers 500 {"error":"\'data\'"}'
    body = sent['json']['data']
    assert body['term'] == '' and body['sortCol'] == 'assettype'
    assert body['sortDir'] == 'asc' and body['page'] == 1
    assert body['filters'] == {
        'state': [], 'status': [], 'type': [], 'submittedAfter': None,
        'siteids': [SITE], 'assettype': 0}


def test_both_kinds_is_asked_as_no_kind(client):
    client.reply = Reply(body={'inspections': [], 'total': 0})
    client.search_bolt_inspections([SITE])
    assert client.sent[0]['json']['data']['filters']['assettype'] is None


def test_the_pages_are_asked_under_data(client):
    """Where the payload keeps its page."""
    asked = _with_page(client_payload(), 4, 100)
    assert asked['data']['page'] == 4
    assert 'page' not in asked


def client_payload():
    return {'data': {'term': '', 'count': 100, 'page': 1, 'filters': {}}}


def test_a_refused_search_says_so_rather_than_finding_nothing(client):
    """
    A search that is refused and one that finds nothing both come back as
    no rows. The page said "0 found, not confirmed whole" over three 500s.
    """
    client.reply = Reply(code=500, body={'error': 'boom'})
    rows = client.search_bolt_inspections([SITE])
    assert rows == []
    reading = client.last_reading
    assert reading.complete is False
    assert 'Merit answered 500' in reading.trouble


def test_the_rows_come_back_and_the_reading_says_it_is_whole(client):
    client.reply = Reply(body={'inspections': SEARCH['inspections'],
                               'total': 2})
    rows = client.search_bolt_inspections([SITE])
    assert [r['boltInsert']['serialNumber'] for r in rows] == \
        ['PE 42-015', 'PE 30-018']
    assert client.last_reading.complete is True


def test_a_short_read_is_never_called_whole(client):
    """
    Two rows of a stated 1,038. This search feeds a deletion, and a list
    that is quietly a page of the answer would delete a page and report
    the site clean.
    """
    client.reply = Reply(body=SEARCH)          # total says 1038
    rows = client.search_bolt_inspections([SITE])
    assert len(rows) == 2
    reading = client.last_reading
    assert reading.complete is False
    assert reading.trouble


# -- one record -------------------------------------------------------------

def test_one_inspection_is_fetched_by_id_and_unwrapped(client):
    client.reply = Reply(body=RECORD)
    held = client.get_bolt_inspection('8fd8cae6-4630-11f0-98a7-0242ac120002')
    sent = client.sent[0]
    assert sent['method'] == 'GET'
    assert sent['url'].endswith('/getBoltsAndInsertsInspection')
    assert sent['params'] == {'id': '8fd8cae6-4630-11f0-98a7-0242ac120002'}
    assert held['boltInsert']['serialnumber'] == 'PE-09-006'


# -- deleting ---------------------------------------------------------------

def test_a_deletion_is_shaped_as_merit_sends_it(client):
    client.reply = Reply(body={'message': '', 'success': True})
    ok, said = client.delete_bolt_inspection('8fd8cae6')
    assert (ok, said) == (True, '')
    sent = client.sent[0]
    assert sent['url'].endswith('/deleteBoltsAndInsertsInspection')
    assert sent['json'] == {'data': {'inspection': {'id': '8fd8cae6'}}}, \
        "wrapped: sent bare, Merit answers 500 with 'data'"


def test_a_deletion_is_asked_once_and_keeps_merits_words(client):
    """
    Asking three times for a record to be deleted is not a retry loop to
    run, and a refusal is an answer worth reading.
    """
    client.reply = Reply(body={'success': False, 'message': 'Not permitted'})
    ok, said = client.delete_bolt_inspection('x')
    assert ok is False and said == 'Not permitted'
    assert client.sent[0]['retries'] == 1
    assert client.sent[0]['keep_errors'] is True


def test_a_500_on_delete_is_a_refusal_not_silence(client):
    client.reply = Reply(code=500, body={'error': 'boom'})
    ok, said = client.delete_bolt_inspection('x')
    assert ok is False
    assert 'Merit returned 500' in said


def test_the_retry_loop_quotes_merits_error_body(caplog):
    """
    Three bare "500, attempt n/3" lines said a search was refused and
    nothing about why, and the body that would have said was thrown away.
    """
    import logging
    from core import api_client

    api = MeritAPIClient.__new__(MeritAPIClient)
    api.base_url = 'https://merit.example'
    api.auth = SimpleNamespace(get_session_headers=lambda: {}, cookies={})
    api._local = SimpleNamespace(asking=None, session=None)
    api.timing = _NoTiming()

    class Answered:
        status_code = 500
        text = '{"error":"assettype must be a string"}'
        content = text.encode()
        headers = {}

    api._session = lambda: SimpleNamespace(request=lambda **kw: Answered())
    slept = api_client.time.sleep
    api_client.time.sleep = lambda s: None
    try:
        with caplog.at_level(logging.WARNING, logger='RiserSuite'):
            api._make_request('POST', 'https://merit.example/x', json={},
                              retries=2)
    finally:
        api_client.time.sleep = slept
    said = [r.getMessage() for r in caplog.records]
    assert any('assettype must be a string' in m for m in said)


# -- about how many -----------------------------------------------------

def test_a_count_asks_for_one_row_and_reads_the_total(client):
    """
    Merit states its total beside every page, so one row is enough to know
    the count without carrying the rows. The page says "about 1,038" before
    anybody commits to a find.
    """
    client.reply = Reply(body={'inspections': SEARCH['inspections'][:1],
                               'total': 1038})
    assert client.count_bolt_inspections([SITE]) == 1038
    sent = client.sent[0]['json']['data']
    assert sent['count'] == 1 and sent['page'] == 1
    assert sent['filters']['siteids'] == [SITE]


def test_a_count_merit_will_not_give_is_none_not_nought(client):
    client.reply = Reply(code=500, body={'error': 'boom'})
    assert client.count_bolt_inspections([SITE]) is None


# -- the assets -------------------------------------------------------------

ASSETS = json.loads((FIXTURES / 'search_bolts_inserts.json').read_text())
ASSET = json.loads((FIXTURES / 'get_bolt_insert.json').read_text())


def test_the_asset_search_is_wrapped_and_carries_the_riser_filters(client):
    client.reply = Reply(body={'boltsAndInserts': ASSETS['boltsAndInserts'],
                               'total': 2})
    rows = client.search_bolt_assets([SITE])
    sent = client.sent[0]
    assert sent['url'].endswith('/searchBoltsAndInserts')
    assert set(sent['json']) == {'data'}
    body = sent['json']['data']
    assert body['filters']['state'] == ['3', '1', '2', '0']
    assert body['filters']['siteids'] == [SITE]
    assert isinstance(body['filters']['now'], int)
    assert [r['serialNumber'] for r in rows] == ['NE 42-12', 'NE 25-15']
    assert client.last_reading.complete is True


def test_one_asset_is_fetched_by_its_own_query_name_and_unwrapped(client):
    client.reply = Reply(body=ASSET)
    held = client.get_bolt_asset('a3b9a936')
    sent = client.sent[0]
    assert sent['method'] == 'GET'
    assert sent['url'].endswith('/getBoltInsert')
    assert sent['params'] == {'boltinsertid': 'a3b9a936'}
    assert held['serialNumber'] == 'NE 42-12'
    assert held['partNumber'] == 'H460-13-303'


def test_a_save_goes_bare_asked_once_and_keeps_merits_words(client):
    """
    Bare, unlike its neighbours. Wrapped in `data` it answered 500 with
    {"error":"'action'"}: the endpoint reads `action` off the top of the
    body, so the wrapper hid every field from it.
    """
    client.reply = Reply(body={'message': '', 'success': True})
    ok, said = client.save_bolt_asset({'action': 'update', 'id': 'x',
                                       'markinginformation': 'PE 1'})
    assert (ok, said) == (True, '')
    sent = client.sent[0]
    assert sent['url'].endswith('/saveBoltInsert')
    assert sent['json'] == {'action': 'update', 'id': 'x',
                            'markinginformation': 'PE 1'}
    assert 'data' not in sent['json']
    assert sent['retries'] == 1 and sent['keep_errors'] is True
    client.reply = Reply(body={'success': False, 'message': 'Locked'})
    assert client.save_bolt_asset({'id': 'x'}) == (False, 'Locked')
