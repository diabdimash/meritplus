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


def test_the_disposition_button_awaits_the_refresh():
    from features.disposition import page
    assert inspect.iscoroutinefunction(page._reload_sites)
    assert 'await sites.refresh_into' in inspect.getsource(page._reload_sites)
    assert 'sites.refresh_into(select' not in inspect.getsource(page._sites_row)
