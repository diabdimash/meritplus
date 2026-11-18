"""
A Transocean report with photos, and the server it runs on.

On 12 Nov 2026 two such reports -- some 2,750 photos from Merit, five
megabytes apiece -- ran the server out of memory: each photo was re-encoded
as a full-size PNG and held until the workbook was saved, and the app stood
dead for six days. Here: photos are made small as they arrive, the workbook
does not copy them into memory, one photo report runs at a time, and a part
with no notes no longer costs its joint a sheet.
"""
import io
import threading
import zipfile
import time
from datetime import datetime
from pathlib import Path

import openpyxl
import pytest
from PIL import Image as PILImage

from config.settings import settings
from core import watchdog
from core.job_manager import Job
from features.disposition import cvd, images
from features.disposition.cvd import DispositionModule

from test_disposition_golden import FakeMerit, _module


def _photo(path: Path, size=(4000, 3000), kind='JPEG', mode='RGB'):
    PILImage.new(mode, size, (90, 120, 150, 255)[:len(mode)]).save(
        path, format=kind)
    return path


# -- a photo is made small as it lands --------------------------------------

def test_a_camera_photo_is_shrunk_to_a_size_anybody_looks_at(tmp_path):
    big = _photo(tmp_path / 'a.jpg')
    before = big.stat().st_size
    images.shrink(big)
    with PILImage.open(big) as img:
        assert max(img.size) == images.LONGEST_SIDE
        assert img.size == (1600, 1200), 'the same shape'
        assert img.format == 'JPEG'
    assert big.stat().st_size < before


def test_a_photo_already_small_is_left_alone(tmp_path):
    small = _photo(tmp_path / 'b.jpg', size=(800, 600))
    held = small.read_bytes()
    images.shrink(small)
    assert small.read_bytes() == held


def test_a_png_with_transparency_stays_a_png(tmp_path):
    clear = _photo(tmp_path / 'c.png', size=(3000, 2000), kind='PNG',
                   mode='RGBA')
    images.shrink(clear)
    with PILImage.open(clear) as img:
        assert img.format == 'PNG' and max(img.size) == images.LONGEST_SIDE


def test_a_file_that_cannot_be_shrunk_is_kept_as_it_came(tmp_path):
    odd = tmp_path / 'd.jpg'
    odd.write_bytes(b'not a picture')
    images.shrink(odd)
    assert odd.read_bytes() == b'not a picture'


# -- the whole report ----------------------------------------------------------

@pytest.fixture
def outputs(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, 'OUTPUTS_DIR', tmp_path)
    monkeypatch.setattr(settings, 'TEMP_DIR', tmp_path / 'temp')
    return tmp_path


def _with_photos(module, monkeypatch):
    """Every attachment a 12-megapixel camera JPEG, as Merit hands them out."""
    fetched = []

    def download_file(file_id, out):
        fetched.append(file_id)
        _photo(Path(out))
        return True

    monkeypatch.setattr(module.api, 'download_file', download_file)
    detail = FakeMerit._detail

    def with_attachments(self, inspection_id):
        made = detail(self, inspection_id)
        for component in made['components'].values():
            for sub in component.get('subComponents', {}).values():
                sub['attachments'] = [
                    {'id': f'{inspection_id}-{n}',
                     'originalFilename': f'{inspection_id}-{n}.jpg'}
                    for n in range(2)]
        return made

    monkeypatch.setattr(FakeMerit, '_detail', with_attachments)
    return fetched


def _run(module, **more):
    return module.run_disposition_report(
        job=Job(id='photos', name='photos'), site_ids=['site-1'],
        year_filter=True, start_date=datetime(2026, 1, 1),
        end_date=datetime(2026, 12, 31), condition_filter=True,
        min_condition=2, sub_component_condition=2,
        template_path=str(settings.TEMPLATE_FILE), output_stem='Photos',
        include_images=True, confirmed_only=False, **more)


def test_the_workbook_carries_the_photos_small(outputs, monkeypatch):
    module, _fake = _module(DispositionModule)
    fetched = _with_photos(module, monkeypatch)
    path = _run(module)
    assert fetched, 'photos were downloaded'
    # Read from the file itself: openpyxl re-encodes what it loads. The
    # template's logo is a small PNG on every sheet; the photos are the rest.
    with zipfile.ZipFile(path) as book:
        stored = [book.read(name) for name in book.namelist()
                  if name.startswith('xl/media/')]
    photos = []
    for blob in stored:
        with PILImage.open(io.BytesIO(blob)) as kept:
            if max(kept.size) > 600:
                photos.append((kept.format, kept.size, len(blob)))
    assert photos, 'and put in the workbook'
    for kind, size, weight in photos:
        assert kind == 'JPEG', 'not re-encoded as a PNG'
        assert max(size) <= images.LONGEST_SIDE
        assert weight < 1_000_000


def test_a_second_photo_report_waits_for_the_first(outputs, monkeypatch):
    module, _fake = _module(DispositionModule)
    _with_photos(module, monkeypatch)
    assert cvd.PHOTO_REPORTS.acquire(blocking=False), 'free to begin with'
    finished = threading.Event()
    worker = threading.Thread(target=lambda: (_run(module), finished.set()),
                              daemon=True)
    worker.start()
    time.sleep(1.0)
    assert not finished.is_set(), 'it waits while another holds the photos'
    cvd.PHOTO_REPORTS.release()
    worker.join(timeout=60)
    assert finished.is_set()
    assert cvd.PHOTO_REPORTS.acquire(blocking=False), 'and lets go after'
    cvd.PHOTO_REPORTS.release()


def test_a_photo_report_that_fails_still_lets_the_next_one_run(outputs,
                                                               monkeypatch):
    module, _fake = _module(DispositionModule)
    _with_photos(module, monkeypatch)

    def broken(*_a, **_k):
        raise RuntimeError('the workbook could not be written')

    monkeypatch.setattr(cvd.ExcelGenerator, 'generate_report', broken)
    with pytest.raises(RuntimeError):
        _run(module)
    assert cvd.PHOTO_REPORTS.acquire(blocking=False)
    cvd.PHOTO_REPORTS.release()


def test_a_part_with_no_notes_does_not_cost_its_joint_a_sheet(outputs,
                                                              monkeypatch):
    """
    Merit sends "notes": null for a part nobody wrote about. The sheet for
    that joint was thrown away by None.strip(), and the customer's workbook
    was a joint short with nothing on it saying so.
    """
    module, _fake = _module(DispositionModule)
    whole =openpyxl.load_workbook(module.run_disposition_report(
        job=Job(id='a', name='a'), site_ids=['site-1'], year_filter=True,
        start_date=datetime(2026, 1, 1), end_date=datetime(2026, 12, 31),
        condition_filter=True, min_condition=2, sub_component_condition=2,
        template_path=str(settings.TEMPLATE_FILE), output_stem='Notes',
        include_images=False, confirmed_only=False)).sheetnames
    detail = FakeMerit._detail

    def unwritten(self, inspection_id):
        made = detail(self, inspection_id)
        for component in made['components'].values():
            for sub in component.get('subComponents', {}).values():
                sub['notes'] = None
        return made

    monkeypatch.setattr(FakeMerit, '_detail', unwritten)
    module, _fake = _module(DispositionModule)
    bare = openpyxl.load_workbook(module.run_disposition_report(
        job=Job(id='b', name='b'), site_ids=['site-1'], year_filter=True,
        start_date=datetime(2026, 1, 1), end_date=datetime(2026, 12, 31),
        condition_filter=True, min_condition=2, sub_component_condition=2,
        template_path=str(settings.TEMPLATE_FILE), output_stem='Notes',
        include_images=False, confirmed_only=False)).sheetnames
    assert bare == whole, 'every joint still has its sheet'


# -- a server that stops answering ends itself --------------------------------

def test_a_loop_that_has_gone_quiet_ends_the_process(monkeypatch):
    ended = []
    monkeypatch.setattr(watchdog, 'BEAT', 0.01)
    watchdog._last[0] = time.monotonic() - 10
    watchdog._watch(1.0, lambda: ended.append(True))
    assert ended == [True]


def test_a_loop_that_keeps_beating_is_left_running(monkeypatch):
    ended = []
    monkeypatch.setattr(watchdog, 'BEAT', 0.01)
    stop = time.monotonic() + 0.3

    def keep_beating():
        while time.monotonic() < stop:
            watchdog._last[0] = time.monotonic()
            time.sleep(0.005)
        # Then fall silent, so the watch returns and the test ends.
        watchdog._last[0] = time.monotonic() - 100

    beater = threading.Thread(target=keep_beating, daemon=True)
    beater.start()
    began = time.monotonic()
    watchdog._watch(0.2, lambda: ended.append(time.monotonic() - began))
    assert ended and ended[0] >= 0.29, 'not while it was beating'
