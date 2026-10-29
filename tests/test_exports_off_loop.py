"""
Workbooks are built in a worker, not on the event loop.

openpyxl over a fleet, a site's gaps or a campaign's files is seconds, and on
the loop those seconds are every browser on the server standing still. Each
export now takes what is on screen on the loop, builds in a worker, and is a
coroutine so NiceGUI awaits it in the page's slot and the download still
reaches the browser that asked.
"""
import asyncio
import inspect
import threading
from types import SimpleNamespace

from domain import comparison as compare


def test_the_gap_workbook_is_built_in_a_worker(monkeypatch):
    from features.gap import page
    built, handed = [], []

    def write(site, kept, lone, confirmed_only, now):
        built.append(threading.current_thread())
        return b'xlsx'

    monkeypatch.setattr(page.export, 'write', write)
    monkeypatch.setattr(page.sites, 'options', lambda: {'s': 'Rig'})
    monkeypatch.setattr(page, 'ui', SimpleNamespace(
        download=lambda blob, name: handed.append((blob, threading.current_thread()))))
    gap = compare.Gap(riser_id='r1', joint='R1', serial='S', site='Rig',
                      latest=compare.Seen('i2'), previous=compare.Seen('i1'),
                      shifts=[])
    state = page._fresh()
    state.update(sites=['s'], gaps=[gap], pairing=compare.Pairing([], []))

    async def run():
        await page._export(state)
        return threading.current_thread()

    loop = asyncio.run(run())
    assert built and built[0] is not loop
    assert handed and handed[0][0] == b'xlsx' and handed[0][1] is loop


def test_the_analytics_workbook_is_built_in_a_worker(monkeypatch, tmp_path):
    from features.analytics import page
    built, handed = [], []

    def write(out, rigs, records, chosen):
        built.append(threading.current_thread())
        return out

    monkeypatch.setattr(page.export, 'write', write)
    monkeypatch.setattr(page.settings, 'OUTPUTS_DIR', tmp_path)
    monkeypatch.setattr(page, 'ui', SimpleNamespace(download=SimpleNamespace(
        file=lambda path, name: handed.append(threading.current_thread()))))
    state = {'rigs': [SimpleNamespace(joints=[])], 'records': [],
             'filters': {}, 'note': SimpleNamespace(text='')}

    async def run():
        await page._export(state)
        return threading.current_thread()

    loop = asyncio.run(run())
    assert built and built[0] is not loop
    assert handed == [loop]
    assert state['note'].text.startswith('Exported')


def test_the_ndt_and_bolt_workbooks_are_built_in_a_worker():
    from features.bolts import assets
    from features.ndt import page as ndt
    for fn, call in ((ndt._to_excel, 'sheet.write'),
                     (ndt._from_excel, 'sheet.read'),
                     (assets._download, 'sheet.write')):
        assert inspect.iscoroutinefunction(fn), fn.__name__
        body = inspect.getsource(fn)
        assert 'asyncio.to_thread(' in body, fn.__name__
        assert call in body.split('asyncio.to_thread(', 1)[1][:80], fn.__name__
