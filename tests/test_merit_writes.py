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


class _NoTiming:
    """The timing ledger, doing nothing. These tests are about payloads."""

    def measure(self, *_a, **_k):
        from contextlib import contextmanager

        @contextmanager
        def _nothing():
            yield SimpleNamespace(ok=True, size=0)

        return _nothing()


class Reply:
    """A requests response, as much of one as these calls read."""

    def __init__(self, code=200, body=None, bad_json=False):
        self.status_code = code
        self._body = body if body is not None else {}
        self._bad = bad_json
        self.content = b'{}'
        self.headers = {}

    def __bool__(self):
        """
        As requests defines it: a response is true when it is `ok`.

        Pinned here because it is a trap and this suite exists to catch
        exactly this. A 500 response is falsy, so `if not response` reads a
        refusal as no answer at all, and the reason Merit gave never reaches
        anybody.
        """
        return self.status_code < 400

    @property
    def text(self):
        import json as _json
        try:
            return _json.dumps(self._body)
        except Exception:                                     # noqa: BLE001
            return ''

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
    # Enough of what __init__ builds for the paged reads to run. Built by
    # hand rather than through __init__ so no real session is opened.
    api._rosters = {}
    api._last_total = None
    api._last_reading = None
    api._local = SimpleNamespace(asking=None)
    api.shortfalls = []
    api.underserved = []
    api.timing = _NoTiming()

    def _make_request(method, url, **kwargs):
        one = {'method': method, 'url': url, **kwargs}
        # A streamed body is read here, as the real request would, because
        # the caller closes it the moment the call returns.
        body = one.get('data')
        if hasattr(body, 'read'):
            one['body'] = body.read()
        api.sent.append(one)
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
    # The body is built here and streamed, rather than handed to requests to
    # encode: requests reads a file whole and then holds the encoded copy
    # beside it, which is eighty megabytes for a forty megabyte scan.
    kind = sent['headers']['Content-Type']
    assert kind.startswith('multipart/form-data; boundary=')
    body = sent['body']
    assert kind.split('boundary=')[1].encode() in body, 'the boundary matches'
    assert b'name="file"; filename="a.CSV"' in body
    assert body.endswith(b'--\r\n')
    assert b'\r\n\r\nx,y\r\n' in body, 'the bytes, between the wrappers'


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

def test_the_status_call_is_wrapped_the_way_merit_asked(client):
    """
    Sent bare on a capture that showed only the inner body, Merit answered
    {"error": "'data'"} -- a key error out of its own handler, which is as
    clear as an API ever is about what it wanted.
    """
    client.reply = Reply(body={'success': True})
    ok, _ = client.change_inspection_status('i-1', MeritAPIClient.PENDING)
    assert ok
    assert client.sent[0]['json'] == {'data': {
        'userToNotify': {'id': '-1'},
        'inspection': {'id': 'i-1', 'status': {'id': 2}}}}


def test_every_write_is_wrapped_the_same_way(client):
    client.reply = Reply(body={'success': True})
    client.save_inspection({'id': 'i'})
    client.change_inspection_status('i', 2)
    for sent in client.sent:
        assert list(sent['json']) == ['data'], sent['url']


def test_nobody_is_notified_unless_somebody_is_named(client):
    client.reply = Reply(body={'success': True})
    client.change_inspection_status('i-1', 3, notify='u-9')
    assert client.sent[0]['json']['data']['userToNotify'] == {'id': 'u-9'}


def test_a_refusal_is_an_answer_not_a_silence(client):
    """
    requests defines a response's truth as its `ok`, so a 500 is falsy. Read
    with `if not response` it was reported as no answer at all, and the
    reason Merit gave -- the only thing that explained the failure -- never
    reached the person filing.
    """
    client.reply = Reply(code=500, body={'error': "'data'"})
    ok, said = client.change_inspection_status('i-1', 2)
    assert not ok
    assert 'No answer' not in said
    assert '500' in said
    assert "'data'" in said, 'Merit said what was wrong; it has to be shown'


def test_a_refused_status_change_is_reported(client):
    client.reply = Reply(body={'success': False,
                               'message': 'not yours to confirm'})
    ok, said = client.change_inspection_status('i-1', 3)
    assert not ok and said == 'not yours to confirm'


# -- the roster the filenames are matched against --------------------------

def test_merits_own_default_leaves_two_states_out(client):
    """
    Pinned because it is right for the pages that ask what the working fleet
    owes, and wrong for anything matching filenames. Knowing which is which
    is the whole of the next test.
    """
    client.reply = Reply(body={'data': {'risers': [], 'total': 0}})
    client.search_risers(['s-1'])
    state = client.sent[0]['json']['data']['filters']['state']
    assert sorted(state) == ['0', '1', '2', '3']
    assert '4' not in state and '5' not in state


def test_every_state_asks_for_the_whole_roster(client):
    """
    A scan taken before a joint was scrapped is still that joint's scan. On
    Merit's default those joints were not found at all, and their files went
    to the "not on this rig" pile with nothing saying why.
    """
    client.reply = Reply(body={'data': {'risers': [], 'total': 0}})
    client.search_risers(['s-1'], state=MeritAPIClient.EVERY_STATE)
    state = client.sent[0]['json']['data']['filters']['state']
    assert sorted(state) == ['0', '1', '2', '3', '4', '5']


def test_nothing_else_narrows_the_roster(client):
    """
    State was the only filter dropping joints, and it is worth knowing if a
    second one ever appears beside it.
    """
    client.reply = Reply(body={'data': {'risers': [], 'total': 0}})
    client.search_risers(['s-1'], state=MeritAPIClient.EVERY_STATE)
    filters = client.sent[0]['json']['data']['filters']
    assert filters['status'] == []
    assert filters['certBefore'] is None
    assert filters['inspectionBefore'] is None
    for flag in ('assessmentDue', 'overdue', 'valid', 'expired'):
        assert filters[flag] is False, flag


def test_a_refused_upload_is_not_logged_as_silence(client, caplog):
    """The same trap, in the call that carries seventy gigabytes past here."""
    client.reply = Reply(code=500, body={'error': 'disk full'})
    assert client.upload_inspection_file('a.CSV', b'x') is None
    assert 'no response' not in caplog.text
    assert '500' in caplog.text


def test_a_file_is_streamed_rather_than_read_into_memory(client):
    """
    requests encodes a multipart body in memory, twice over for a file: once
    reading it and once holding the result. Forty megabytes became eighty,
    three uploads at once became two hundred and forty, and a small container
    has not got that. The body is built on disk and streamed from there.
    """
    import io
    client.reply = Reply(code=201, body={'data': {'Success': True,
                                                  'GeneratedFilename': 'x'}})
    handle = io.BytesIO(b'a' * 5000)
    assert client.upload_inspection_file('big.scn', handle) == 'x'
    sent = client.sent[0]
    assert 'files' not in sent, 'requests is never asked to encode it'
    # What goes to requests is a file it can stream and measure.
    assert hasattr(sent['data'], 'read'), 'a file requests can stream'
    assert len(sent['body']) > 5000, 'and the whole scan is in it'


def test_the_body_is_read_from_the_start_wherever_the_handle_was(client):
    """A spooled upload arrives already read to its end."""
    import io
    client.reply = Reply(code=201, body={'data': {'Success': True,
                                                  'GeneratedFilename': 'x'}})
    handle = io.BytesIO(b'hello')
    handle.read()                      # as FastAPI leaves it
    client.upload_inspection_file('a.scn', handle)
    assert b'hello' in client.sent[0]['body']


def test_an_empty_file_is_refused_before_merit_is_asked(client):
    import io
    assert client.upload_inspection_file('a.CSV', b'') is None
    assert client.upload_inspection_file('a.CSV', io.BytesIO(b'')) is None
    assert client.sent == [], 'it should not have asked Merit at all'


def test_a_filename_cannot_break_out_of_the_body(client):
    """
    The names come off somebody else's disk. A quote or a newline in one
    would end the header early and put whatever followed into the envelope.
    """
    client.reply = Reply(code=201, body={'data': {'Success': True,
                                                  'GeneratedFilename': 'x'}})
    client.upload_inspection_file('a"; name="other\r\nX: y.scn', b'z')
    body = client.sent[0]['body']
    header = body.split(b'\r\n\r\n')[0]
    # One part, one disposition, and the whole name inside its quotes:
    # the quote that would have closed it early and the newline that
    # would have started a header of its own are both gone.
    assert header.count(b'Content-Disposition') == 1
    assert b'filename="a; name=otherX: y.scn"' in header
    assert b'\r\nX: y' not in body, 'nothing became a header'
