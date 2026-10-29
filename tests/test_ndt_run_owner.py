"""
A filing run takes files only from the session that opened it.

The route checked that the browser was signed in and that the token named an
open run. Any signed-in user holding somebody else's token could therefore
post files into their run, and onto their inspection in Merit.
"""

import asyncio
import io
from types import SimpleNamespace

import pytest

from features.ndt import carry, route


class _Upload:
    filename = 'one.scn'

    def __init__(self):
        self.file = io.BytesIO(b'scan')
        self.closed = False

    async def read(self):
        return self.file.getvalue()

    async def close(self):
        self.closed = True


class _Request:
    def __init__(self, form):
        self._form = form

    async def form(self):
        return self._form


def _browser(monkeypatch, sid, signed_in=True):
    me = SimpleNamespace(id=sid, auth=SimpleNamespace(
        is_authenticated=lambda: signed_in))
    monkeypatch.setattr(carry.session, 'current', lambda: me)
    monkeypatch.setattr(route.session, 'current', lambda: me)
    return me


@pytest.fixture
def carrier(monkeypatch):
    fresh = carry.Carrier()
    monkeypatch.setattr(carry, 'carrier', fresh)
    return fresh


def _post(token, path='a/one.scn'):
    upload = _Upload()
    answer = asyncio.run(route.receive(_Request(
        {'token': token, 'path': path, 'file': upload, 'size': '4'})))
    return answer, upload


# -- the run --------------------------------------------------------------

def test_a_run_belongs_to_the_session_that_opened_it(monkeypatch, carrier):
    _browser(monkeypatch, 'alice-sid')
    run = carrier.open('AMS-001', 'i-1', ['a/one.scn'])
    assert run.owner == 'alice-sid'
    assert run.belongs_to('alice-sid')
    assert not run.belongs_to('bob-sid')


def test_a_run_opened_outside_any_request_is_nobodys(carrier):
    run = carrier.open('AMS-001', 'i-1', ['a'])
    assert run.owner == ''
    assert not run.belongs_to('')
    assert not run.belongs_to('anyone')


# -- the route ------------------------------------------------------------

def test_another_signed_in_session_cannot_post_into_the_run(monkeypatch, carrier):
    _browser(monkeypatch, 'alice-sid')
    run = carrier.open('AMS-001', 'i-1', ['a/one.scn'])

    _browser(monkeypatch, 'bob-sid')
    sent_to_merit = []
    monkeypatch.setattr(route, 'MeritAPIClient', lambda auth: SimpleNamespace(
        upload_inspection_file=lambda name, handle: sent_to_merit.append(name)))

    answer, upload = _post(run.token)

    assert answer.status_code == 403
    assert sent_to_merit == []
    assert upload.closed, 'a refused upload left its spooled file behind'
    assert run.sent == 0


def test_the_owner_still_can(monkeypatch, carrier):
    _browser(monkeypatch, 'alice-sid')
    run = carrier.open('AMS-001', 'i-1', ['a/one.scn'])
    monkeypatch.setattr(route.session, 'get_auth', lambda: object())
    monkeypatch.setattr(route, 'MeritAPIClient', lambda auth: SimpleNamespace(
        upload_inspection_file=lambda name, handle: 'stored-name'))

    answer, _upload = _post(run.token)

    assert answer.status_code == 200
    assert run.stored == {'a/one.scn': 'stored-name'}


def test_a_signed_out_browser_is_refused_before_anything_else(monkeypatch, carrier):
    _browser(monkeypatch, 'alice-sid')
    run = carrier.open('AMS-001', 'i-1', ['a/one.scn'])
    _browser(monkeypatch, 'alice-sid', signed_in=False)

    answer, _upload = _post(run.token)
    assert answer.status_code == 401
