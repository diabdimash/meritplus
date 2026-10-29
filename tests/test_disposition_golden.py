"""
The two customer disposition workbooks, cell for cell.

These reports had no baseline: nothing said what a Transocean or an HMH
workbook should contain, so any change to how they are read -- such as
reading the inspections in parallel rather than one after another -- could
only be checked by eye. Here both are built from a fake Merit (the captured
fixtures, varied across fourteen inspections of five risers, so risers repeat
the way they do on a real rig) and every cell of every sheet is compared
with tests/golden/.

The goldens were written by the one-at-a-time code before it was changed.
To rewrite them after an intended change to a workbook, run with
UPDATE_GOLDEN=1 and read the diff before committing it.

The fake answers at the transport, `_make_request`, so the real client
methods run, and it counts what it is asked: a riser repeated across
inspections is read once.
"""
import copy
import json
import os
import threading
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import openpyxl
import pytest

from config.settings import settings
from core.job_manager import Job
from features.disposition import hmh as hmh_module
from features.disposition.cvd import DispositionModule
from features.disposition.hmh import HMHDispositionModule

HERE = Path(__file__).parent
FIXTURES = HERE / 'fixtures'
GOLDEN = HERE / 'golden'

TYPES = [{'id': 3, 'name': 'Ad Hoc'}, {'id': 2, 'name': 'Annual'},
         {'id': 1, 'name': 'Major'}]
INSPECTIONS, RISERS = 14, 5


def _noon(year, month, day):
    # Noon UTC, so the day a stamp is rendered as is the same day in any
    # timezone the suite is run in.
    return int(datetime(year, month, day, 12, tzinfo=timezone.utc).timestamp())


def _row(n):
    r = n % RISERS
    return {
        'confirmedBy': 'A. Checker', 'createdBy': 'A. Inspector',
        'dateCreated': _noon(2026, 1 + n % 11, 2 + n),
        'id': f'insp-{n:02d}',
        'riser': {
            'account': {'id': 'acct', 'name': 'Transocean'},
            'id': f'riser-{r}', 'jointNumber': f'{r + 1}',
            'serialNumber': f'11053607-001-7619{r}',
            'riserState': 3,
            'site': {'id': 'site-1', 'name': 'Deepwater Aquila'},
            'status': {'id': 1 + (n * 2) % 5},
        },
        'status': ({'id': 2, 'name': 'PENDING'} if n % 4 == 3
                   else {'id': 3, 'name': 'CONFIRMED'}),
        'type': TYPES[n % 3],
    }


class FakeMerit:
    """getInspection, getRiser and searchInspections, from the fixtures."""

    def __init__(self):
        self.inspection = json.loads(
            (FIXTURES / 'get_inspection_full.json').read_text())['inspection']
        self.riser = json.loads(
            (FIXTURES / 'get_riser.json').read_text())['riser']
        self.rows = [_row(n) for n in range(INSPECTIONS)]
        self.asked = Counter()
        self.lock = threading.Lock()

    def __call__(self, method, url, **kw):
        endpoint = url.rsplit('/', 1)[-1].split('?')[0]
        query = dict(part.split('=', 1) for part in
                     url.split('?', 1)[1].split('&')) if '?' in url else {}
        with self.lock:
            self.asked[endpoint] += 1
        if endpoint == 'searchInspections':
            body = {'data': {'inspections': copy.deepcopy(self.rows),
                             'total': len(self.rows)}, 'success': True}
        elif endpoint == 'getInspection':
            body = {'data': {'inspection': self._detail(query['id'])},
                    'success': True}
        elif endpoint == 'getRiser':
            body = {'data': {'riser': self._riser(query['riserid'])},
                    'success': True}
        else:
            raise AssertionError(f'unexpected request {url}')
        return SimpleNamespace(status_code=200, json=lambda: body,
                               headers={}, content=b'')

    def _detail(self, inspection_id):
        n = int(inspection_id.split('-')[1])
        row = self.rows[n]
        made = copy.deepcopy(self.inspection)
        made.update(id=row['id'], dateCreated=row['dateCreated'],
                    type=row['type'], status=row['status'])
        made['riser'].update(id=row['riser']['id'],
                             serialnumber=row['riser']['serialNumber'])
        k = 0
        for component in made['components'].values():
            for sub in component.get('subComponents', {}).values():
                if isinstance(sub.get('condition'), dict):
                    grade = 1 + (n + k) % 5
                    sub['condition']['id'] = str(grade)
                    if sub.get('notes'):
                        sub['notes'] = (f'Condition {grade}: seen on '
                                        f'{row["id"]}.\n{sub["notes"]}')
                k += 1
        return made

    def _riser(self, riser_id):
        r = int(riser_id.split('-')[1])
        made = copy.deepcopy(self.riser)
        made.update(id=riser_id, jointNumber=str(r + 1), buoyancy=r % 2,
                    waterDepth=None if r == 3 else 1000 + 250 * r)
        return made


class _Frozen(datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 10, 1, 9, 30)


def _plain(value):
    if isinstance(value, str) and value.startswith('DATE: '):
        # The HMH header carries the day it was printed, from a
        # `datetime.now()` imported inside the function.
        return 'DATE: (the day it was made)'
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def _cells(path):
    """Every sheet, every row, every value, trailing blanks trimmed."""
    book = openpyxl.load_workbook(path)
    out = {}
    for sheet in book.worksheets:
        rows = []
        for row in sheet.iter_rows():
            values = [_plain(cell.value) for cell in row]
            while values and values[-1] is None:
                values.pop()
            rows.append(values)
        while rows and not rows[-1]:
            rows.pop()
        out[sheet.title] = rows
    return out


def _against_golden(name, cells):
    path = GOLDEN / f'{name}.json'
    if os.environ.get('UPDATE_GOLDEN'):
        GOLDEN.mkdir(exist_ok=True)
        path.write_text(json.dumps(cells, indent=1, ensure_ascii=False) + '\n',
                        encoding='utf-8')
    expected = json.loads(path.read_text(encoding='utf-8'))
    assert list(cells) == list(expected), 'the sheets differ'
    for title in expected:
        assert cells[title] == expected[title], f'sheet {title!r} differs'


@pytest.fixture
def outputs(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, 'OUTPUTS_DIR', tmp_path)
    monkeypatch.setattr(settings, 'TEMP_DIR', tmp_path / 'temp')
    monkeypatch.setattr(hmh_module, 'datetime', _Frozen)
    return tmp_path


def _module(cls):
    made = cls(SimpleNamespace(get_session_headers=lambda: {}, cookies={}))
    fake = FakeMerit()
    made.api._make_request = fake
    return made, fake


def test_the_transocean_workbook_is_unchanged(outputs):
    module, fake = _module(DispositionModule)
    path = module.run_disposition_report(
        job=Job(id='golden', name='golden'), site_ids=['site-1'],
        year_filter=True, start_date=datetime(2026, 1, 1),
        end_date=datetime(2026, 12, 31), condition_filter=True,
        min_condition=2, sub_component_condition=2,
        template_path=str(settings.TEMPLATE_FILE), output_stem='Golden',
        include_images=False, confirmed_only=False)
    _against_golden('disposition_transocean', _cells(path))


def test_the_hmh_workbook_is_unchanged(outputs):
    module, fake = _module(HMHDispositionModule)
    path = module.run_hmh_report(
        job=Job(id='golden', name='golden'), site_ids=['site-1'],
        template_path=str(settings.HMH_TEMPLATE_FILE),
        output_filename='Golden_HMH.xlsx',
        start_date=datetime(2026, 1, 1), end_date=datetime(2026, 12, 31),
        min_notes_condition=2)
    _against_golden('disposition_hmh', _cells(path))


def test_each_riser_is_read_once_however_many_inspections_it_has(outputs):
    module, fake = _module(DispositionModule)
    module.run_disposition_report(
        job=Job(id='golden', name='golden'), site_ids=['site-1'],
        year_filter=True, start_date=datetime(2026, 1, 1),
        end_date=datetime(2026, 12, 31), condition_filter=False,
        min_condition=1, sub_component_condition=1,
        template_path=str(settings.TEMPLATE_FILE), output_stem='Golden',
        include_images=False)
    assert fake.asked['getRiser'] == RISERS
    assert fake.asked['getInspection'] == INSPECTIONS


def test_the_details_are_read_at_once_not_one_after_another(outputs):
    """Each detail waits on a barrier only several readers can pass together."""
    module, fake = _module(HMHDispositionModule)
    gate = threading.Barrier(2, timeout=2)
    real = fake.__call__
    broken = []

    def slow(method, url, **kw):
        if 'getInspection' in url:
            try:
                gate.wait()      # never passes if asked one at a time
            except threading.BrokenBarrierError:
                broken.append(url)
                gate.reset()
        return real(method, url, **kw)

    module.api._make_request = slow
    module.run_hmh_report(
        job=Job(id='golden', name='golden'), site_ids=['site-1'],
        template_path=str(settings.HMH_TEMPLATE_FILE),
        output_filename='Golden_HMH.xlsx',
        start_date=datetime(2026, 1, 1), end_date=datetime(2026, 12, 31),
        min_notes_condition=2)
    # Thirteen of the fourteen pair up (an odd one out waits alone).
    assert len(broken) <= 1, f'{len(broken)} details were read alone'
