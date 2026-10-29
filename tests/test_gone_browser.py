"""
Work started for a browser stops when that browser is gone for good.

Nothing cancels a task when a client is deleted. Gap Analysis went on
reading every pair on the site -- two requests a joint -- for a page nobody
had, and the analytics shape sweep read the whole fleet and then died about
thirty seconds later with an unhandled exception, redrawing into a deleted
client. Both now ask between steps and stop quietly.

The analytics sweep also redrew the whole workspace after every twelve
risers -- about 0.4 s of the event loop each on a 4,000-joint fleet, some
three hundred and thirty times -- and wrote its JSON cache on the loop as
often. Redraws are now every few seconds and the cache is written from a
worker.
"""
import asyncio
import threading
from types import SimpleNamespace

from nicegui import Client

from domain import comparison as compare
from features.analytics import riser_facts
from features.gap import page as gap_page


# -- gap analysis ------------------------------------------------------------

def test_a_client_that_is_not_registered_is_gone():
    here = SimpleNamespace(id='gap-test-client')
    assert gap_page._gone(here)
    Client.instances[here.id] = here
    try:
        assert not gap_page._gone(here)
    finally:
        del Client.instances[here.id]
    assert not gap_page._gone(None), 'no handler to ask is never gone'


def test_the_gap_read_stops_between_batches_once_the_browser_is_gone(
        monkeypatch):
    here = SimpleNamespace(id='gap-read-client')
    Client.instances[here.id] = here
    pairs = [(f'riser-{n}', SimpleNamespace(id=f'a{n}'),
              SimpleNamespace(id=f'b{n}')) for n in range(gap_page.AT_A_TIME * 5)]
    batches = []

    def details(api, group):
        batches.append(len(group))
        Client.instances.pop(here.id, None)     # the browser goes mid-read
        return []

    monkeypatch.setattr(gap_page, '_this_client', lambda: here)
    monkeypatch.setattr(gap_page, '_details', details)
    monkeypatch.setattr(gap_page.session, 'get_auth', lambda: object())
    monkeypatch.setattr(gap_page, 'MeritAPIClient', lambda auth: SimpleNamespace(
        inspection_rows=lambda sites: []))
    monkeypatch.setattr(gap_page.compare, 'pair_up',
                        lambda rows, confirmed: compare.Pairing(pairs, []))
    drawn = []
    monkeypatch.setattr(gap_page, '_draw_find', lambda st: drawn.append('find'))
    monkeypatch.setattr(gap_page, '_draw_right', lambda st: drawn.append('right'))

    state = gap_page._fresh()
    state['sites'] = ['site-a']

    async def run():
        gap_page._read(state)
        for _ in range(500):
            if not state['busy']:
                return
            await asyncio.sleep(0.01)

    try:
        asyncio.run(run())
    finally:
        Client.instances.pop(here.id, None)
    assert batches == [gap_page.AT_A_TIME], 'it read on for nobody'
    assert state['busy'] == ''


# -- the analytics shape sweep -------------------------------------------------

def _fleet(n):
    joints = [SimpleNamespace(riser_id=f'r{i}') for i in range(n)]
    return [SimpleNamespace(joints=joints)]


class _Merit:
    def __init__(self, auth):
        self.asked = []

    def get_riser_info(self, riser_id):
        self.asked.append(riser_id)
        return {'length': 75, 'buoyancy': 1}


def _quietly(monkeypatch, tmp_path):
    made = {}

    def client(auth):
        made['api'] = _Merit(auth)
        return made['api']

    monkeypatch.setattr(riser_facts, 'MeritAPIClient', client)
    monkeypatch.setattr(riser_facts, 'SHAPES_FILE', tmp_path / 'shapes.json')
    return made


def test_the_sweep_stops_quietly_once_the_page_is_gone(monkeypatch, tmp_path):
    made = _quietly(monkeypatch, tmp_path)
    state = {'rigs': _fleet(60), 'proto_shapes': {}}
    open_ = {'yes': True}
    drawn = []

    def redraw():
        drawn.append(1)

    async def run():
        task = asyncio.ensure_future(riser_facts.keep_learning(
            state, object(), redraw, batch=12, alive=lambda: open_['yes']))
        while len(made.get('api', _Merit(None)).asked) < 12:
            await asyncio.sleep(0.005)
        open_['yes'] = False
        await asyncio.wait_for(task, 5)     # returns, does not raise

    asyncio.run(run())
    assert len(made['api'].asked) <= 13, 'it read on for nobody'
    assert drawn == [], 'it drew into a page that had gone'
    # What it learned is kept all the same: it is true of the joints.
    assert (tmp_path / 'shapes.json').exists()


def test_the_sweep_redraws_every_few_seconds_not_every_batch(
        monkeypatch, tmp_path):
    _quietly(monkeypatch, tmp_path)
    monkeypatch.setattr(riser_facts, 'REDRAW_EVERY', 3600.0)
    monkeypatch.setattr(riser_facts, 'KEEP_EVERY', 3600.0)
    state = {'rigs': _fleet(120), 'proto_shapes': {}}
    drawn = []
    written_on = []
    real_keep = riser_facts._keep_shapes

    def keep(known):
        written_on.append(threading.current_thread())
        real_keep(known)

    monkeypatch.setattr(riser_facts, '_keep_shapes', keep)
    monkeypatch.setattr(riser_facts.asyncio, 'sleep',
                        _no_wait(asyncio.sleep))

    async def run():
        await riser_facts.keep_learning(state, object(),
                                        lambda: drawn.append(1), batch=12)
        return threading.current_thread()

    loop_thread = asyncio.run(run())
    assert len(state['proto_shapes']) == 120
    # Ten batches, one redraw at the end rather than ten.
    assert drawn == [1]
    assert written_on and all(t is not loop_thread for t in written_on), \
        'the shapes were written on the event loop'


def _no_wait(real):
    async def sleep(seconds, *a, **k):
        return await real(0)
    return sleep
