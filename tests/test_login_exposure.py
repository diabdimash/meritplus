"""
What an unauthenticated visitor can see, and what is kept on disk.

Two behaviours are pinned here:

1. The site roster names real customers and rigs. It used to be loaded while
   the page was being built, before any authentication check, so opening the
   URL showed the client list to anyone. The gate now lives once, in
   core.sites.roster(), rather than as a copy inside each page module.

2. Email and password were written to a shared config/credentials.json and
   replayed as an automatic login on page load. On a server that signs every
   visitor in as whoever's password the file holds. Only the address is
   remembered now, per browser.
"""

import contextlib
import json
from unittest import mock

import pytest
from nicegui import app

from core import session
from config.settings import settings


@contextlib.contextmanager
def as_browser(store: dict):
    with mock.patch.object(type(app.storage), 'user', property(lambda self: store)):
        yield


@pytest.fixture(autouse=True)
def clean_registry():
    session._sessions.clear()
    yield
    session._sessions.clear()


@pytest.fixture
def roster(tmp_path, monkeypatch):
    """A stand-in sites.json holding recognisably sensitive names."""
    path = tmp_path / 'sites.json'
    path.write_text(json.dumps([
        {'id': 'x', 'name': 'Deepwater Somewhere', 'account': 'A Real Customer'},
    ]))
    monkeypatch.setattr(settings, 'SITES_FILE', path)
    return path


def test_site_roster_hidden_before_login(roster):
    """
    The gate used to be copied into all three page modules. It now exists once,
    so this is a single test rather than one per page -- which is the point:
    a fix cannot land in one copy and miss the other two.
    """
    from core import sites
    with as_browser({}):
        assert sites.roster() == []
        assert sites.options() == {}


def test_site_roster_visible_after_login(roster):
    from core import sites
    with as_browser({}):
        session.get_auth()._is_authenticated = True
        found = sites.roster()
        options = sites.options()

    assert len(found) == 1
    assert found[0]['account'] == 'A Real Customer'
    assert options == {'x': 'Deepwater Somewhere (A Real Customer)'}


def test_no_page_module_defines_its_own_roster_loader():
    """Guards against the duplication coming back."""
    import importlib
    for name in ('ui.pages.disposition', 'ui.pages.cos_generator', 'ui.pages.databook_page'):
        page = importlib.import_module(name)
        for gone in ('load_sites', 'fetch_and_save_sites', 'refresh_sites'):
            assert not hasattr(page, gone), f"{name} still defines {gone}"


def test_remembered_email_is_per_browser():
    alice, bob = {}, {}
    with as_browser(alice):
        session.remember_email('alice@example.com')
    with as_browser(bob):
        assert session.remembered_email() is None
    with as_browser(alice):
        assert session.remembered_email() == 'alice@example.com'


def test_remembered_email_survives_logout():
    """Logout should still leave the address to pre-fill; only the login goes."""
    store = {}
    with as_browser(store):
        session.remember_email('alice@example.com')
        session.get_auth()._is_authenticated = True
        session.end_current()
        assert session.remembered_email() == 'alice@example.com'
        assert not session.get_auth().is_authenticated()


def test_auth_manager_cannot_persist_credentials():
    """The file-backed credential helpers are gone, not merely unused."""
    from core.auth import AuthManager
    for gone in ('_save_credentials', 'load_saved_credentials',
                 'clear_saved_credentials', 'credentials_file'):
        assert not hasattr(AuthManager, gone), f"AuthManager still exposes {gone}"

    auth = AuthManager()
    assert not hasattr(auth, 'credentials_file')


def test_login_does_not_write_a_credentials_file(tmp_path, monkeypatch):
    """A login with remember=True must not leave a password on disk."""
    from core.auth import AuthManager
    monkeypatch.setattr(settings, 'CONFIG_DIR', tmp_path)

    auth = AuthManager()
    with mock.patch.object(auth.session, 'get') as get, \
         mock.patch.object(auth.session, 'post') as post:
        get.return_value.status_code = 200
        post.return_value.status_code = 200
        post.return_value.json.return_value = {'success': True}
        auth.login('alice@example.com', 'hunter2', remember=True)

    written = list(tmp_path.iterdir())
    assert written == [], f"login wrote {[p.name for p in written]}"
