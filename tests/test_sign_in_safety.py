"""
Signing in: what counts as Merit saying yes, and what is left behind after.

A 200 from Merit's login whose body said neither yes nor no used to be read as
yes. It is now asked of the session instead -- one call only a signed-in
session can make -- because requiring an explicit flag would lock everybody
out the day Merit's real reply turns out not to carry one.

At sign in the session moves to a new id, and the log gets a hash and a
domain rather than the address.
"""

import asyncio
import contextlib
import logging
from datetime import datetime, timedelta
from unittest import mock

import pytest
from nicegui import app

from core import session
from core.auth import AuthManager
from core.logger import _dated, file_handler, who, LOG_DAYS_KEPT


# -- a Merit that answers whatever the test says ---------------------------

class _Reply:
    def __init__(self, status=200, body=None, text=''):
        self.status_code = status
        self._body = body
        self.text = text

    def json(self):
        if self._body is None:
            raise ValueError('not JSON')
        return self._body


class _Merit:
    """A stand-in requests.Session. Records every post it is sent."""

    def __init__(self, login, sites=None):
        self.login_reply = login
        self.sites_reply = sites or _Reply(401, text='Unauthorized')
        self.cookies = {'JSESSIONID': 'fresh'}
        self.posts = []

    def get(self, url, **_):
        return _Reply(200, text='<html>login</html>')

    def post(self, url, **_):
        self.posts.append(url.rsplit('/', 1)[-1])
        return self.login_reply if url.endswith('/login') else self.sites_reply

    def close(self):
        pass


def _signing_in(login, sites=None):
    auth = AuthManager()
    auth.session = _Merit(login, sites)
    return auth, auth.login('alice@example.com', 'hunter2')


# -- what Merit's reply says ----------------------------------------------

def test_an_explicit_success_is_believed_without_asking_again():
    auth, ok = _signing_in(_Reply(body={'success': True}))
    assert ok and auth.is_authenticated()
    assert auth.session.posts == ['login']


@pytest.mark.parametrize('body', [
    {'success': False},
    {'error': 'Invalid credentials'},
    {'status': 'failure'},
    {'message': 'Invalid email or password'},
])
def test_an_explicit_failure_is_a_failure(body):
    auth, ok = _signing_in(_Reply(body=body),
                           sites=_Reply(body={'success': True, 'data': {}}))
    assert not ok and not auth.is_authenticated()
    # Not even asked: a refusal is not overruled by a session that works.
    assert auth.session.posts == ['login']


def test_the_login_form_coming_back_is_a_failure():
    auth, ok = _signing_in(_Reply(text='<form action="/login">'))
    assert not ok


@pytest.mark.parametrize('login', [
    _Reply(body={}),
    _Reply(body={'user': {'id': 7}}),
    _Reply(text='<html>Welcome</html>'),
])
def test_an_unclear_reply_signs_in_only_if_the_session_works(login):
    auth, ok = _signing_in(login,
                           sites=_Reply(body={'success': True, 'data': {}}))
    assert ok and auth.is_authenticated()
    assert auth.session.posts == ['login', 'searchSites']


@pytest.mark.parametrize('sites', [
    _Reply(401, text='Unauthorized'),
    _Reply(200, text='<html>please log in</html>'),
    _Reply(200, body={'success': False}),
    _Reply(200, body={}),
])
def test_an_unclear_reply_with_a_session_that_does_not_work_is_refused(sites):
    """What used to be 'Login appears successful (unclear JSON response)'."""
    auth, ok = _signing_in(_Reply(body={}), sites=sites)
    assert not ok and not auth.is_authenticated()
    assert auth.get_user_email() is None
    assert auth.cookies == {}


# -- the session id -------------------------------------------------------

@contextlib.contextmanager
def as_browser(store: dict):
    with mock.patch.object(type(app.storage), 'user',
                           property(lambda self: store)):
        yield


@pytest.fixture
def registry():
    session._sessions.clear()
    yield session._sessions
    session._sessions.clear()


def test_signing_in_moves_the_session_to_a_new_id(registry):
    browser = {}
    with as_browser(browser):
        before = session.current()
        old = browser['sid']
        before.auth._is_authenticated = True

        after = session.rotate(before.auth)

        assert browser['sid'] != old
        assert after is before and after.id == browser['sid']
        assert old not in registry and registry[browser['sid']] is after
        assert session.get_auth().is_authenticated()


def test_a_session_swept_mid_login_keeps_the_login(registry):
    browser = {}
    with as_browser(browser):
        auth = session.get_auth()
        auth._is_authenticated = True
        registry.clear()

        session.rotate(auth)

        assert session.get_auth() is auth


def test_the_sign_in_screen_rotates_and_does_not_log_the_address(
        registry, monkeypatch, caplog):
    from ui import login

    browser = {}
    monkeypatch.setattr(login.sites, 'refresh', lambda auth: None)
    monkeypatch.setattr(login.ui.navigate, 'to', lambda where: None)
    with as_browser(browser):
        auth = session.get_auth()
        old = browser['sid']

        def accepted(email, password, remember):
            auth._is_authenticated = True
            return True
        monkeypatch.setattr(auth, 'login', accepted)

        with caplog.at_level(logging.INFO, logger='RiserSuite'):
            asyncio.run(login._sign_in('alice@example.com', 'pw', False,
                                       None, None, '/'))

    assert browser['sid'] != old
    assert 'alice@example.com' not in caplog.text
    assert who('alice@example.com') in caplog.text


# -- the log --------------------------------------------------------------

def test_an_address_is_logged_as_a_hash_and_a_domain():
    said = who('Alice@Example.com ')
    assert 'alice' not in said.lower()
    assert 'example.com' in said
    assert said == who('alice@example.com')
    assert said != who('bob@example.com')


def test_logging_in_does_not_log_the_address(caplog):
    with caplog.at_level(logging.INFO, logger='RiserSuite'):
        _signing_in(_Reply(body={'success': True}))
    assert 'alice@example.com' not in caplog.text


def test_a_rolled_log_keeps_a_name_that_opens(tmp_path):
    assert _dated(str(tmp_path / 'riser_suite.log.2026-10-28')) == \
        str(tmp_path / 'riser_suite_2026-10-28.log')


def test_the_log_rolls_at_midnight_and_keeps_two_weeks(tmp_path):
    handler = file_handler(tmp_path)
    try:
        assert handler.when == 'MIDNIGHT'
        assert handler.backupCount == LOG_DAYS_KEPT == 14
        today = datetime(2026, 10, 29)
        for back in range(1, 21):
            day = (today - timedelta(days=back)).strftime('%Y-%m-%d')
            (tmp_path / f'riser_suite_{day}.log').write_text('x')
        (tmp_path / 'notes.txt').write_text('not a log')

        going = sorted(p.rsplit('riser_suite_', 1)[-1]
                       for p in handler.getFilesToDelete())

        # The six oldest of twenty, and nothing that is not one of its own.
        assert going == [f'2026-10-{d:02d}.log' for d in range(9, 15)]
    finally:
        handler.close()
