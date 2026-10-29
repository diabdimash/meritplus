"""
Session isolation: one process, several browsers, one Merit login each.

These guard the property that made the app unsafe to host. Every page module
used to build its own AuthManager at import time, so a single Merit session was
shared by everyone connected: the second person to open the app was already
logged in as the first, and documents uploaded to Merit were attributed to
whoever had logged in most recently.

app.storage.user is patched per "browser" because that dict is what the signed
session cookie resolves to at runtime.
"""

import contextlib
import threading
from unittest import mock

import pytest
from nicegui import app

from core import session


@contextlib.contextmanager
def as_browser(store: dict):
    """Run the block as a browser whose session cookie maps to `store`."""
    with mock.patch.object(type(app.storage), 'user', property(lambda self: store)):
        yield


@pytest.fixture(autouse=True)
def clean_registry():
    session._sessions.clear()
    yield
    session._sessions.clear()


@pytest.fixture
def alice():
    return {}


@pytest.fixture
def bob():
    return {}


def _sign_in(auth, email, cookie):
    """Stand in for AuthManager.login without touching the network."""
    auth._is_authenticated = True
    auth._user_email = email
    auth.cookies = {'merit': cookie}


def test_each_browser_gets_its_own_auth_manager(alice, bob):
    with as_browser(alice):
        a = session.get_auth()
    with as_browser(bob):
        b = session.get_auth()
    assert a is not b


def test_second_browser_does_not_inherit_the_first_login(alice, bob):
    with as_browser(alice):
        _sign_in(session.get_auth(), 'alice@example.com', 'alice-cookie')

    with as_browser(bob):
        auth = session.get_auth()
        assert not auth.is_authenticated()
        assert auth.get_user_email() is None
        assert auth.cookies == {}


def test_logging_in_does_not_displace_another_browser(alice, bob):
    """The failure that would misattribute uploads in Merit."""
    with as_browser(alice):
        _sign_in(session.get_auth(), 'alice@example.com', 'alice-cookie')
    with as_browser(bob):
        _sign_in(session.get_auth(), 'bob@example.com', 'bob-cookie')

    with as_browser(alice):
        auth = session.get_auth()
        assert auth.get_user_email() == 'alice@example.com'
        assert auth.cookies == {'merit': 'alice-cookie'}


def test_session_is_stable_across_requests(alice):
    with as_browser(alice):
        first = session.get_auth()
    with as_browser(alice):
        assert session.get_auth() is first


def test_logout_is_scoped_to_one_browser(alice, bob):
    with as_browser(alice):
        _sign_in(session.get_auth(), 'alice@example.com', 'alice-cookie')
    with as_browser(bob):
        _sign_in(session.get_auth(), 'bob@example.com', 'bob-cookie')

    with as_browser(alice):
        session.end_current()

    with as_browser(bob):
        assert session.get_auth().get_user_email() == 'bob@example.com'
    assert len(session._sessions) == 1


def test_report_modules_are_held_per_session(alice, bob):
    sentinel = object()
    with as_browser(alice):
        session.current().disposition_module = sentinel
    with as_browser(bob):
        assert session.current().disposition_module is None


def test_worker_thread_without_request_context_raises(alice):
    """
    Background work must not silently fall back to another user's session.

    Anything crossing onto a thread has to capture the AuthManager first; if it
    reaches for the session instead, that is a bug and should be loud.
    """
    captured = []

    def worker():
        try:
            session.get_auth()
        except session.NoRequestContext:
            captured.append('raised')
        except Exception as exc:  # pragma: no cover - diagnostic only
            captured.append(f'unexpected: {type(exc).__name__}')

    # Established first, then left: a job outlives the request that started it,
    # so the thread runs with no request context at all. (Starting the thread
    # inside as_browser would not model this -- the patch is process-wide, so
    # the thread would still see a storage dict.)
    with as_browser(alice):
        session.get_auth()

    thread = threading.Thread(target=worker)
    thread.start()
    thread.join()

    assert captured == ['raised']


def test_prune_drops_idle_sessions_only(alice, bob):
    from datetime import timedelta

    with as_browser(alice):
        session.current().last_seen -= timedelta(hours=48)
    with as_browser(bob):
        session.current()

    removed = session.prune(idle_timeout=timedelta(hours=12))

    assert removed == 1
    assert len(session._sessions) == 1
    with as_browser(bob):
        assert session.current() is not None


# --- the app shell ---------------------------------------------------------

def test_no_page_defines_its_own_sign_in_flow():
    """
    The login dialog, its handler and logout lived in all three pages as
    near-identical copies. Signing in is now one screen, and the shell carries
    identity, so no page may grow its own again.
    """
    import importlib
    for name in ('features.disposition.page', 'features.cos.page',
                 'features.databook.page'):
        page = importlib.import_module(name)
        for gone in ('show_login_dialog', 'do_login', 'async_do_login',
                     'async_login', 'async_login_and_refresh_sites', 'handle_logout'):
            assert not hasattr(page, gone), f"{name} still defines {gone}"


def test_signing_out_ends_only_the_calling_session(alice, bob):
    """What the sidebar's Sign out does."""
    from ui import layout

    with as_browser(alice):
        _sign_in(session.get_auth(), 'alice@example.com', 'alice-cookie')
    with as_browser(bob):
        _sign_in(session.get_auth(), 'bob@example.com', 'bob-cookie')

    with as_browser(alice):
        session.end_current()

    with as_browser(bob):
        assert session.get_auth().get_user_email() == 'bob@example.com'
    assert len(session._sessions) == 1
    assert callable(layout._sign_out)


def test_the_shell_reports_the_calling_browsers_identity(alice, bob):
    with as_browser(alice):
        _sign_in(session.get_auth(), 'alice@example.com', 'alice-cookie')
        assert session.get_auth().is_authenticated() is True

    with as_browser(bob):
        assert session.get_auth().is_authenticated() is False


def test_avatar_initials_come_from_the_address():
    from ui.theme import initials
    assert initials('di.abdimash@mertonriser.com') == 'DA'
    assert initials('alice@example.com') == 'AL'
    assert initials('') == '?'
