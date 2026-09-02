"""
The four calls that write NDT files into Merit.

Merit answers a refusal with 200 and ``success: false``, so a status code is
not an answer. A write that reports itself as done when it was not is the
worst thing this module could do, and most of what is here is about that.
"""

from datetime import datetime
from types import SimpleNamespace

import pytest

from core.api_client import MeritAPIClient


class Reply:
    """A requests response, as much of one as these calls read."""

    def __init__(self, code=200, body=None, bad_json=False):
        self.status_code = code
        self._body = body if body is not None else {}
        self._bad = bad_json
        self.content = b'{}'
        self.headers = {}

    def json(self):
        if self._bad:
            raise ValueError('not json')
        return self._body


@pytest.fixture
def client(monkeypatch):
    """A client whose every request is recorded rather than sent."""
    api = MeritAPIClient.__new__(MeritAPIClient)
    api.base_url = 'https://merit.example'
    api.auth = SimpleNamespace(
        get_session_headers=lambda: {'User-Agent': 'test'},
        cookies={})
    api.sent = []
    api.reply = Reply()

    def _make_request(method, url, **kwargs):
        api.sent.append({'method': method, 'url': url, **kwargs})
        return api.reply

    api._make_request = _make_request
    return api


# -- finding somewhere to put them -----------------------------------------

def test_only_adhoc_and_major_are_asked_for(client):
    client.reply = Reply(body={'data': {'inspections': []}})
    client.find_inspections(['s-1'])
    filters = client.sent[0]['json']['data']['filters']
    assert sorted(filters['type']) == [MeritAPIClient.MAJOR,
                                       MeritAPIClient.ADHOC]
    assert filters['siteids'] == ['s-1']


def test_an_annual_is_dropped_even_if_merit_sends_one(client):
    """
    Merit has been seen to ignore the type filter. Filtering again costs
    nothing and means a file can never be offered an annual inspection,
    which is the one outcome that must not happen.
    """
    client.reply = Reply(body={'data': {'inspections': [
        {'id': 'a', 'type': {'id': MeritAPIClient.ANNUAL}},
        {'id': 'b', 'type': {'id': MeritAPIClient.ADHOC}},
    ]}})
    assert [r['id'] for r in client.find_inspections(['s-1'])] == ['b']


def test_the_far_end_of_a_date_range_is_trimmed_here(client):
    """
    searchInspections takes a submittedAfter and nothing for the other end,
    so the far end has to be trimmed from what comes back.
    """
    client.reply = Reply(body={'data': {'inspections': [
        {'id': 'in', 'type': 3, 'dateCreated': 1733119200},   # Dec 2024
        {'id': 'after', 'type': 3, 'dateCreated': 1764655200},  # Dec 2025
    ]}})
    got = client.find_inspections(['s-1'], until=datetime(2025, 1, 1))
    assert [r['id'] for r in got] == ['in']


def test_a_search_that_fails_gives_back_no_inspections(client):
    client.reply = Reply(code=500)
    assert client.find_inspections(['s-1']) == []
    client.reply = Reply(bad_json=True)
    assert client.find_inspections(['s-1']) == []


# -- putting the bytes up --------------------------------------------------

def test_the_stored_name_comes_back(client):
    client.reply = Reply(code=201, body={'data': {
        'Success': True, 'ErrorMessage': None,
        'GeneratedFilename': '314bd53e.CSV'}})
    assert client.upload_inspection_file('a.CSV', b'x,y') == '314bd53e.CSV'
    sent = client.sent[0]
    assert sent['url'].endswith('/inspectionFiles')
    assert sent['files']['file'][0] == 'a.CSV'
    # The session sets application/json and requests has to set multipart
    # itself so that it carries the boundary. Sending both uploads a file
    # Merit cannot read.
    assert 'Content-Type' not in sent['headers']


def test_a_refusal_dressed_as_a_success_is_caught(client):
    """Merit says 200 with Success false. The status code is not an answer."""
    client.reply = Reply(body={'data': {
        'Success': False, 'ErrorMessage': 'file type not allowed',
        'GeneratedFilename': None}})
    assert client.upload_inspection_file('a.exe', b'MZ') is None


def test_an_upload_with_no_stored_name_is_a_failure(client):
    """
    Merit took the file and named no copy of it. The record would point at
    nothing, which reads in Merit as an attachment that will not open.
    """
    client.reply = Reply(body={'data': {'Success': True,
                                        'GeneratedFilename': ''}})
    assert client.upload_inspection_file('a.CSV', b'x') is None


def test_nothing_is_uploaded_for_an_empty_file(client):
    assert client.upload_inspection_file('a.CSV', b'') is None
    assert client.sent == [], 'it should not have asked Merit at all'


# -- writing the record ----------------------------------------------------

def test_the_inspection_goes_up_whole_and_wrapped(client):
    client.reply = Reply(body={'success': True, 'message': ''})
    ok, said = client.save_inspection({'id': 'i-1', 'action': 'update'})
    assert (ok, said) == (True, '')
    sent = client.sent[0]
    assert sent['url'].endswith('/saveInspection')
    assert sent['json'] == {'data': {'inspection': {'id': 'i-1',
                                                    'action': 'update'}}}


def test_a_refused_save_is_not_reported_as_saved(client):
    client.reply = Reply(body={'success': False, 'message': 'no permission'})
    assert client.save_inspection({'id': 'i'}) == (False, 'no permission')


def test_no_answer_at_all_is_not_a_success(client):
    client.reply = None
    ok, said = client.save_inspection({'id': 'i'})
    assert not ok and 'No answer' in said


def test_an_http_error_says_which(client):
    client.reply = Reply(code=403)
    ok, said = client.save_inspection({'id': 'i'})
    assert not ok and '403' in said


def test_a_body_that_is_not_json_is_not_a_success(client):
    client.reply = Reply(bad_json=True)
    assert client.save_inspection({'id': 'i'})[0] is False


# -- moving it through its states ------------------------------------------

def test_the_status_call_is_the_shape_merit_expects(client):
    client.reply = Reply(body={'success': True})
    ok, _ = client.change_inspection_status('i-1', MeritAPIClient.PENDING)
    assert ok
    assert client.sent[0]['json'] == {
        'userToNotify': {'id': '-1'},
        'inspection': {'id': 'i-1', 'status': {'id': 2}}}


def test_nobody_is_notified_unless_somebody_is_named(client):
    client.reply = Reply(body={'success': True})
    client.change_inspection_status('i-1', 3, notify='u-9')
    assert client.sent[0]['json']['userToNotify'] == {'id': 'u-9'}


def test_a_refused_status_change_is_reported(client):
    client.reply = Reply(body={'success': False,
                               'message': 'not yours to confirm'})
    ok, said = client.change_inspection_status('i-1', 3)
    assert not ok and said == 'not yours to confirm'
