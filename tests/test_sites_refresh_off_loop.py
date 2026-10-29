"""
Reloading the site list must not hold the event loop while Merit answers.

The disposition page's refresh button called Merit straight from its click
handler. Thirty seconds a try, three tries and the sleeps between them: up
to a minute and a half with the loop held, and past thirty seconds every
browser on the server is dropped, not just the one that clicked.
"""
import asyncio
import inspect
import threading
from types import SimpleNamespace

from core import sites


def test_the_fetch_runs_in_a_worker_and_the_loop_keeps_turning(monkeypatch):
    on = {}
    release = threading.Event()

    def slow_refresh(auth):
        on['thread'] = threading.current_thread()
        release.wait(5)
        return [{'id': 's1', 'name': 'Rig One', 'account': 'Acme'}]

    monkeypatch.setattr(sites, 'refresh', slow_refresh)
    select = SimpleNamespace(options={}, updated=0)
    select.update = lambda: setattr(select, 'updated', select.updated + 1)

    async def go():
        ticks = 0
        job = asyncio.ensure_future(sites.refresh_into(select, object()))
        # The loop is free while the fetch waits: other work gets to run.
        while 'thread' not in on:
            await asyncio.sleep(0.01)
        for _ in range(5):
            await asyncio.sleep(0.01)
            ticks += 1
        release.set()
        found = await job
        return ticks, found, threading.current_thread()

    ticks, found, loop_thread = asyncio.run(go())
    assert ticks == 5
    assert on['thread'] is not loop_thread
    assert found and select.updated == 1
    assert list(select.options) == ['s1']


def test_the_disposition_button_awaits_the_refresh(monkeypatch):
    """
    The click hands NiceGUI a coroutine to await rather than calling Merit
    itself, and the button is held down for exactly as long as it runs.
    """
    from nicegui import ui
    from features.disposition import page
    from page_tree import click, drawn

    monkeypatch.setattr(page.sites, 'options', lambda: {'s1': 'Rig One'})
    monkeypatch.setattr(page.session, 'get_auth', lambda: 'the auth')
    seen = []

    async def refresh_into(select, auth):
        seen.append((select, auth, button.enabled))

    monkeypatch.setattr(page.sites, 'refresh_into', refresh_into)
    held = {}
    made = drawn(lambda: held.update(page._sites_row()))
    button = next(one for one in made.of_type(ui.button)
                  if one.props.get('icon') == 'refresh')
    handed_back = click(button)
    assert seen == [], 'nothing is fetched by the click itself'
    assert len(handed_back) == 1 and inspect.iscoroutine(handed_back[0])
    asyncio.run(handed_back[0])
    assert seen == [(held['sites'], 'the auth', False)], \
        'awaited, with the button held down while it ran'
    assert button.enabled, 'and let go after'
