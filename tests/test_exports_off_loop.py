"""
Workbooks are built in a worker, not on the event loop.

openpyxl over a fleet, a site's gaps or a campaign's files is seconds, and on
the loop those seconds are every browser on the server standing still. Each
export now takes what is on screen on the loop, builds in a worker, and is a
coroutine so NiceGUI awaits it in the page's slot and the download still
reaches the browser that asked.
"""
import asyncio
import threading
from datetime import datetime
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

    def write(out, rigs, records, chosen, **_settings):
        built.append(threading.current_thread())
        return out

    monkeypatch.setattr(page.export, 'write', write)
    monkeypatch.setattr(page.settings, 'OUTPUTS_DIR', tmp_path)
    monkeypatch.setattr(page, 'ui', SimpleNamespace(download=SimpleNamespace(
        file=lambda path, name: handed.append(threading.current_thread()))))
    state = {'rigs': [page.questions.RigStanding(site_id='s', name='Rig')],
             'records': [], 'note': SimpleNamespace(text='')}

    async def run():
        await page._export(state)
        return threading.current_thread()

    loop = asyncio.run(run())
    assert built and built[0] is not loop
    assert handed == [loop]
    assert state['note'].text.startswith('Exported')


def _on_which_thread(coroutine):
    """Run a handler as NiceGUI would, and say which thread was the loop."""
    async def run():
        await coroutine
        return threading.current_thread()
    return asyncio.run(run())


def test_the_ndt_workbook_is_written_in_a_worker(monkeypatch):
    from features.ndt import excel
    built, handed = [], []

    def write(rows, **_k):
        built.append(threading.current_thread())
        return b'xlsx'

    monkeypatch.setattr(excel.sheet, 'write', write)
    monkeypatch.setattr(excel.answer, 'shown_joints', lambda state: [])
    monkeypatch.setattr(excel.tomerit, 'say', lambda *a, **k: None)
    monkeypatch.setattr(excel, 'ui', SimpleNamespace(
        download=lambda blob, name: handed.append(threading.current_thread())))
    loop = _on_which_thread(excel.to_excel(None))
    assert built and built[0] is not loop
    assert handed == [loop], 'and handed to the browser from the loop'


def test_the_ndt_workbook_is_read_in_a_worker(monkeypatch):
    import base64
    from features.ndt import excel
    opened, said = [], []

    def read(blob):
        opened.append((blob, threading.current_thread()))
        return SimpleNamespace(ok=False, trouble='No Path column.')

    monkeypatch.setattr(excel.sheet, 'read', read)
    monkeypatch.setattr(excel.tomerit, 'say',
                        lambda state, words, **k: said.append(
                            (words, threading.current_thread())))
    sent = {'name': 'x.xlsx',
            'data': 'base64,' + base64.b64encode(b'PK-bytes').decode()}
    loop = _on_which_thread(excel.from_excel(None, sent))
    assert opened and opened[0][0] == b'PK-bytes'
    assert opened[0][1] is not loop
    assert said == [('No Path column.', loop)]


def test_the_bolt_assets_workbook_is_built_in_a_worker(monkeypatch):
    from features.bolts import assets
    built, handed = [], []

    def write(rows, names):
        built.append((list(rows), threading.current_thread()))
        return b'xlsx'

    monkeypatch.setattr(assets.sheet, 'write', write)
    monkeypatch.setattr(assets.sites, 'options', lambda: {'s': 'Rig'})
    monkeypatch.setattr(assets, '_draw_sheet_box', lambda state: None)
    monkeypatch.setattr(assets, 'ui', SimpleNamespace(
        download=lambda blob, name: handed.append(
            (name, threading.current_thread()))))
    state = {'assets': dict(assets.fresh(), rows=[{'id': 'a1'}])}
    loop = _on_which_thread(assets._download(state, filled=True))
    assert built == [([{'id': 'a1'}], built[0][1])] and built[0][1] is not loop
    assert handed and handed[0][1] is loop
    assert handed[0][0].startswith('bolt-insert-assets-')
    assert state['assets']['took_sheet'] is True

    built.clear()
    handed.clear()
    _on_which_thread(assets._download(state, filled=False))
    assert built[0][0] == [], 'a blank sheet carries no rows'
    assert handed[0][0] == 'bolt-insert-assets-template.xlsx'


def test_the_bolt_inspections_workbook_is_built_in_a_worker(monkeypatch):
    from features.bolts import page
    built, handed = [], []
    real = page._inspections_sheet

    def sheet(group):
        built.append(threading.current_thread())
        return real(group)

    monkeypatch.setattr(page, '_inspections_sheet', sheet)
    one = SimpleNamespace(when=None, site='Rig', serial='=1+1', rfid='',
                          asset='', kind='', status_said='', created_by='',
                          confirmed_by='', id='i1')
    monkeypatch.setattr(page, '_deletable', lambda state: [one])
    monkeypatch.setattr(page, 'ui', SimpleNamespace(
        download=lambda blob, name: handed.append(
            (blob, threading.current_thread()))))

    async def run():
        await page._export({})
        return threading.current_thread()

    loop = asyncio.run(run())
    assert built and built[0] is not loop
    assert handed and handed[0][0][:2] == b'PK' and handed[0][1] is loop


def test_the_bolt_search_reading_is_taken_in_the_worker(monkeypatch):
    """
    The client's last reading is per thread. Asked on the loop after the
    worker had searched, it was the loop's -- whatever the client did last
    anywhere -- rather than this search's.
    """
    from features.bolts import page
    asked = {}

    class Api:
        def __init__(self, _auth):
            pass

        def search_bolt_inspections(self, sites):
            asked['search'] = threading.current_thread()
            return []

        @property
        def last_reading(self):
            asked['reading'] = threading.current_thread()
            return SimpleNamespace(complete=True, trouble='')

    monkeypatch.setattr(page, 'MeritAPIClient', Api)
    monkeypatch.setattr(page.session, 'get_auth', lambda: None)
    for drawer in ('_draw_find', '_draw_right', '_draw_reset', '_draw_facets',
                   '_draw_date_note'):
        monkeypatch.setattr(page, drawer, lambda state: None)
    state = page._fresh()
    state['sites'] = ['s-1']

    async def run():
        page._find(state)
        await asyncio.gather(*(asyncio.all_tasks() - {asyncio.current_task()}))
        return threading.current_thread()

    loop = asyncio.run(run())
    assert asked['search'] is not loop
    assert asked['reading'] is asked['search'], 'read on the searching thread'
    assert state['found'] and state['whole']


def test_the_cos_sheets_and_zip_are_built_in_a_worker(monkeypatch, tmp_path):
    from features.cos import downloads, joint_list, sheet
    from features.cos.state import CosState
    monkeypatch.setattr(downloads.settings, 'OUTPUTS_DIR', tmp_path)
    monkeypatch.setattr(downloads.settings, 'TEMP_DIR', tmp_path / 'temp')
    built, handed = [], []
    for module, name in ((downloads, '_write_template'),
                         (downloads, '_write_sheet'), (downloads, '_zip'),
                         (joint_list, '_keep_and_read')):
        real = getattr(module, name)

        def spy(*a, _real=real, _name=name, **k):
            built.append((_name, threading.current_thread()))
            return _real(*a, **k)

        monkeypatch.setattr(module, name, spy)
    monkeypatch.setattr(downloads.ui.download, 'file',
                        lambda path, name: handed.append(
                            threading.current_thread()))
    monkeypatch.setattr(joint_list, '_after_change', lambda state: None)
    for module in (downloads, joint_list):
        monkeypatch.setattr(module, '_say', lambda *a, **k: None)
    for n in range(2):
        (tmp_path / f'COS Letter_{n}.pdf').write_bytes(b'%PDF')
    blank = tmp_path / 'blank.xlsx'
    sheet.write_new([sheet.blank_row()], blank)

    upload = SimpleNamespace(name='joints.xlsx', content=SimpleNamespace(
        read=lambda: blank.read_bytes()))
    state = CosState(rows=[sheet.blank_row()],
                     sheet_note=SimpleNamespace(text=''))
    job = SimpleNamespace(created_at=datetime(2026, 1, 1))

    async def run():
        await downloads._download_template(state)
        await downloads._download_sheet(state)
        await downloads._download_all(
            [tmp_path / 'COS Letter_0.pdf', tmp_path / 'COS Letter_1.pdf'], job)
        await joint_list._load_sheet(state, upload)
        return threading.current_thread()

    loop = asyncio.run(run())
    assert sorted(name for name, _t in built) == [
        '_keep_and_read', '_write_sheet', '_write_template', '_zip']
    assert all(thread is not loop for _n, thread in built)
    assert handed == [loop, loop, loop]
    assert state.sheet is not None, 'the upload was read'
