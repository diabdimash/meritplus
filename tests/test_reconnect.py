"""
How long a browser may be away before it loses the page it was working on.

NiceGUI deletes a client that has been disconnected for `reconnect_timeout`.
The browser's own script then refuses to carry on:

    window.socket.emit("handshake", args, (ok) => {
      if (!ok) {
        console.log("reloading because handshake failed for clientId " + ...);
        window.location.reload();

and a reload runs the page function again, so the state dict it built -- which
is where every page except the NDT loader keeps everything somebody has done
-- is a fresh empty one. NiceGUI's default for that is three seconds, which is
a lid closed and opened, a lift, or one slow reply from Merit.

Proven against the running app by scratch harness `reconnect_loop.py`: at the
stock three seconds a browser away for 3.5s came back to a reloaded page, and
at thirty it did not.
"""
import os
import pathlib
import re
import subprocess
import sys

import pytest

import main
from config.settings import settings
from core import connections


def test_the_app_sets_a_reconnect_timeout_at_all(monkeypatch):
    """Left unset, it is NiceGUI's three seconds."""
    ran = {}
    monkeypatch.setattr(main, 'init_app', lambda: None)
    monkeypatch.setattr(main, 'register_feature_routes', lambda: None)
    monkeypatch.setattr(main.ui, 'run', lambda **kw: ran.update(kw))
    main.main()
    assert ran['reconnect_timeout'] == settings.RECONNECT_TIMEOUT


def test_a_browser_may_be_away_far_longer_than_nicegui_allows_by_default():
    assert settings.RECONNECT_TIMEOUT >= 15, (
        'three seconds is a laptop lid; anything this short loses work to a '
        'blink of the network')


def test_it_is_not_so_long_that_an_idle_socket_looks_dead_to_a_proxy():
    """
    The timeout sets the ping cadence as well as the forgetting.

        sio.eio.ping_interval = max(app.config.reconnect_timeout * 0.8, 4)
        sio.eio.ping_timeout = max(app.config.reconnect_timeout * 0.4, 2)

    So it cannot simply be made enormous: proxies cut sockets that go quiet,
    commonly at sixty seconds, and a server pinging every forty-eight would
    be relying on never being a moment late.
    """
    ping_interval = max(settings.RECONNECT_TIMEOUT * 0.8, 4)
    assert ping_interval <= 30, (
        f'a ping every {ping_interval:g}s leaves an idle socket quiet long '
        f'enough for a proxy to cut it')


def test_the_timeout_can_be_moved_without_a_deploy():
    """
    A guess about somebody's network is worth being able to change. The
    settings are read once, when the module is imported, so a fresh process
    is asked rather than this one's settings reloaded under everybody else.
    """
    root = pathlib.Path(__file__).resolve().parent.parent
    said = subprocess.run(
        [sys.executable, '-c', 'from config.settings import settings; '
                               'print(settings.RECONNECT_TIMEOUT)'],
        cwd=root, capture_output=True, text=True, timeout=60,
        env=dict(os.environ, RECONNECT_TIMEOUT='45'))
    assert said.returncode == 0, said.stderr
    assert float(said.stdout.strip().splitlines()[-1]) == 45.0


# -- the log that says which of the two reasons it was -------------------

def test_both_reasons_a_page_reloads_are_logged(monkeypatch):
    registered = []
    monkeypatch.setattr(connections.app, 'on_startup',
                        lambda fn: registered.append(('startup', fn)))
    monkeypatch.setattr(connections.app, 'on_disconnect',
                        lambda fn: registered.append(('disconnect', fn)))
    connections.watch()
    assert ('startup', connections._say_hello) in registered
    assert ('disconnect', connections._forget) in registered


def test_the_startup_line_says_whether_the_secret_survives_a_restart(
        caplog, monkeypatch):
    """
    An unset STORAGE_SECRET is generated per process, so every restart signs
    everybody out -- which is one of the two things being told apart here,
    and is invisible until something says so.
    """
    monkeypatch.delenv('STORAGE_SECRET', raising=False)
    with caplog.at_level('INFO'):
        connections._say_hello()
    assert 'GENERATED' in caplog.text

    caplog.clear()
    monkeypatch.setenv('STORAGE_SECRET', 'x' * 32)
    with caplog.at_level('INFO'):
        connections._say_hello()
    assert 'GENERATED' not in caplog.text
    assert 'secret set' in caplog.text


class _Page:
    path = '/gap'


class _Client:
    page = _Page()


@pytest.fixture(autouse=True)
def _forget_nothing_yet():
    connections._forgotten.clear()
    yield
    connections._forgotten.clear()


def test_one_browser_forgotten_reads_as_one_browser(caplog):
    with caplog.at_level('INFO'):
        connections._forget(_Client())
    assert 'forgot a browser on /gap' in caplog.text
    assert 'which is the server' not in caplog.text
    assert not [r for r in caplog.records if r.levelname == 'WARNING']


def test_several_at_once_reads_as_the_server(caplog):
    """
    A stalled event loop cannot answer the socket pings, so every browser on
    it is dropped inside the same few seconds. That is a different problem
    from one person's wifi and the log should not make them look alike.
    """
    with caplog.at_level('INFO'):
        for _ in range(connections.TOGETHER_ENOUGH):
            connections._forget(_Client())
    assert 'which is the server' in caplog.text
    assert [r for r in caplog.records if r.levelname == 'WARNING']


def test_the_count_only_covers_the_recent_past(monkeypatch, caplog):
    """Two an hour apart are two people, however many the day totals."""
    clock = [1000.0]
    monkeypatch.setattr(connections.time, 'monotonic', lambda: clock[0])
    for _ in range(connections.TOGETHER_ENOUGH):
        connections._forget(_Client())
    clock[0] += connections.TOGETHER_WINDOW + 1
    caplog.clear()
    with caplog.at_level('INFO'):
        connections._forget(_Client())
    assert 'which is the server' not in caplog.text


def test_the_boot_id_is_on_both_lines(caplog):
    """Two different ids across one complaint means the process restarted."""
    assert re.fullmatch(r'[0-9a-f]{8}', connections.BOOT_ID)
    with caplog.at_level('INFO'):
        connections._say_hello()
        connections._forget(_Client())
    lines = [r.getMessage() for r in caplog.records]
    assert len(lines) == 2
    for line in lines:
        assert connections.BOOT_ID in line, line
