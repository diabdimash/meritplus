"""
The leg nothing else can see: this server sending a file up to Merit.

The browser watches its own bytes reach this server and then waits. Whether
Merit is slow or stuck is only knowable from here, and a run of one 175 MB
file sat at "waiting for Merit to take it" with nothing anywhere saying how
long that had been, whether it would time out, or what would happen if it
did.
"""

import io
import json
import logging
from types import SimpleNamespace

import requests

from core import api_client
from core.api_client import MeritAPIClient, _patience_for


class _NoTiming:
    def measure(self, *_a, **_k):
        from contextlib import contextmanager

        @contextmanager
        def _nothing():
            yield SimpleNamespace(ok=True, size=0)

        return _nothing()


def bare_client():
    """A client with no session behind it, for watching what it sends."""
    api = MeritAPIClient.__new__(MeritAPIClient)
    api.base_url = 'https://merit.example'
    api.auth = SimpleNamespace(get_session_headers=lambda: {'User-Agent': 't'},
                               cookies={}, session=None)
    api._local = SimpleNamespace(asking=None, session=None)
    api.timing = _NoTiming()
    api._rosters, api._last_total, api._last_reading = {}, None, None
    api.shortfalls, api.underserved = [], []
    return api


def answered(body: dict, status: int = 200) -> requests.Response:
    out = requests.Response()
    out.status_code = status
    out._content = json.dumps(body).encode()
    return out


GOOD = {'success': True, 'data': {'Success': True, 'ErrorMessage': None,
                                  'GeneratedFilename': 'stored-1.scn'}}


# -- a retry sends the whole file ------------------------------------------

def test_a_retry_sends_the_whole_body_again(monkeypatch):
    """
    The envelope is a file, and a retry used to send it from wherever the
    last attempt had left it -- the end. A timeout on a 175 MB upload was
    followed by two more attempts that each sent nothing at all.
    """
    api = bare_client()
    monkeypatch.setattr(api_client.time, 'sleep', lambda s: None)
    seen = []

    class Merit:
        def request(self, **kw):
            seen.append(len(kw['data'].read()))
            if len(seen) == 1:
                raise requests.exceptions.Timeout('slow')
            return answered(GOOD)

    api._session = lambda: Merit()
    got = api.upload_inspection_file('big.scn', b'x' * 5000)
    assert got == 'stored-1.scn'
    assert len(seen) == 2
    assert seen[0] == seen[1] > 5000, 'the second attempt sent it all again'


# -- and waits as long as the file warrants ---------------------------------

def test_an_upload_waits_in_proportion_to_its_size():
    """
    A flat thirty seconds is right for a search and wrong for a scan: Merit
    answers only once it has the lot, at whatever rate its storage allows.
    """
    assert _patience_for(0) == 120
    assert _patience_for(175 * 1048576) == 60 + 350
    assert _patience_for(1024 ** 3) == 60 + 2048


def test_the_upload_carries_that_timeout_and_not_the_flat_one():
    api = bare_client()
    sent = []

    def _make_request(method, url, **kw):
        body = kw.get('data')
        if hasattr(body, 'read'):
            body.read()
        sent.append(kw)
        return answered(GOOD)

    api._make_request = _make_request
    api.upload_inspection_file('a.scn', b'x' * 100)
    connect, read = sent[0]['timeout']
    assert read == 120
    assert connect == api_client.settings.REQUEST_TIMEOUT


# -- and the log says when it started and when it finished ------------------

def test_the_log_brackets_the_merit_leg(caplog):
    """
    Said at both ends with the size and the time, because this is the leg
    nothing else can see. With the log silent from the moment the browser
    finished sending, "stuck" and "slow" were the same thing.
    """
    api = bare_client()

    def _make_request(method, url, **kw):
        body = kw.get('data')
        if hasattr(body, 'read'):
            body.read()
        return answered(GOOD)

    api._make_request = _make_request
    with caplog.at_level(logging.INFO, logger='RiserSuite'):
        api.upload_inspection_file('scan.scn', io.BytesIO(b'x' * 2048))
    said = [r.getMessage() for r in caplog.records]
    assert any(m.startswith('Sending scan.scn to Merit, ') for m in said)
    assert any(m.startswith('Merit took scan.scn in ') and 'MB/s' in m
               for m in said)


def test_a_failure_says_how_long_it_took(caplog):
    api = bare_client()

    def _make_request(method, url, **kw):
        body = kw.get('data')
        if hasattr(body, 'read'):
            body.read()
        return answered({'error': 'no'}, status=500)

    api._make_request = _make_request
    with caplog.at_level(logging.ERROR, logger='RiserSuite'):
        assert api.upload_inspection_file('scan.scn', b'x' * 10) is None
    assert any('failed after' in r.getMessage() for r in caplog.records)


# -- and the browser counts the seconds -------------------------------------

def test_the_browser_shows_how_long_merit_has_had_the_file():
    """
    "Waiting for Merit to take it" said the same thing at five seconds and
    at five minutes. Only the number tells slow from stuck.
    """
    from features.ndt import report
    assert 'var handedAt = 0, ticking = null' in report.WIRING
    assert "Math.round((Date.now() - handedAt) / 1000) + ' s)'" \
        in report.WIRING
    assert 'clearInterval(ticking)' in report.WIRING
