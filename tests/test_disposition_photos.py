"""
A Transocean report with photos, and the server it runs on.

On 12 Nov 2026 two such reports -- some 2,750 photos from Merit, five
megabytes apiece -- ran the server out of memory: each photo was re-encoded
as a full-size PNG and held until the workbook was saved, and the app stood
dead for six days. Here: photos go into the workbook at full resolution from
their files rather than copied into memory, without the camera's rotation tag
the PNG used to drop, one photo report runs at a time, and a part with no
notes no longer costs its joint a sheet.
"""
import io
import threading
import zipfile
import time
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import openpyxl
import pytest
from PIL import Image as PILImage

from config.settings import settings
from core import watchdog
from core.job_manager import Job
from features.disposition import cvd, images
from features.disposition.cvd import DispositionModule

from test_disposition_golden import FakeMerit, _module

#: The camera's "held this way up" tag, and the value for "turned right".
ORIENTATION, TURNED = 0x0112, 6


def _photo(path: Path, size=(4000, 3000)):
    """A camera photo: a JPEG with the camera's tags, rotation among them."""
    img = PILImage.effect_noise(size, 64).convert('RGB')
    tags = PILImage.Exif()
    tags[ORIENTATION] = TURNED
    img.save(path, format='JPEG', quality=90, exif=tags)
    return path


def _pixels(path):
    with PILImage.open(path) as img:
        return img.size, img.tobytes()


# -- a photo keeps every pixel and loses only its tags -----------------------

def test_a_photo_keeps_its_full_resolution_and_every_pixel(tmp_path):
    photo = _photo(tmp_path / 'a.jpg')
    before = _pixels(photo)
    images.without_camera_tags(photo)
    assert _pixels(photo) == before, 'not shrunk, not re-compressed'


def test_the_cameras_rotation_tag_is_taken_out(tmp_path):
    photo = _photo(tmp_path / 'b.jpg')
    with PILImage.open(photo) as img:
        assert img.getexif().get(ORIENTATION) == TURNED
    images.without_camera_tags(photo)
    with PILImage.open(photo) as img:
        assert img.getexif().get(ORIENTATION) is None, \
            'shown the way up it always was, as the PNG showed it'


def test_a_photo_with_no_tags_is_left_byte_for_byte(tmp_path):
    plain = tmp_path / 'c.jpg'
    PILImage.new('RGB', (300, 200), (90, 120, 150)).save(plain, format='JPEG')
    held = plain.read_bytes()
    images.without_camera_tags(plain)
    assert plain.read_bytes() == held


def test_anything_but_a_jpeg_is_left_as_it_came(tmp_path):
    png, odd = tmp_path / 'd.png', tmp_path / 'e.jpg'
    PILImage.new('RGBA', (300, 200)).save(png, format='PNG')
    odd.write_bytes(b'not a picture')
    held = png.read_bytes()
    images.without_camera_tags(png)
    images.without_camera_tags(odd)
    assert png.read_bytes() == held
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


def test_the_workbook_carries_each_photo_at_full_resolution(outputs,
                                                           monkeypatch):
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
                photos.append((kept.format, kept.size,
                               kept.getexif().get(ORIENTATION)))
    assert photos, 'and put in the workbook'
    for kind, size, turned in photos:
        assert size == (4000, 3000), 'as large as the camera took it'
        assert kind == 'JPEG', 'not converted to a PNG'
        assert turned is None, 'and the right way up, as before'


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


# -- a report the disk cannot hold is stopped before it starts ----------------

def test_a_report_too_big_for_the_disk_stops_before_downloading(outputs,
                                                                monkeypatch):
    module, _fake = _module(DispositionModule)
    fetched = _with_photos(module, monkeypatch)
    sized = FakeMerit._detail

    def five_megabytes_each(self, inspection_id):
        made = sized(self, inspection_id)
        for component in made['components'].values():
            for sub in component.get('subComponents', {}).values():
                for one in sub.get('attachments') or []:
                    one['sizeInBytes'] = 5 * 1024 ** 2
        return made

    monkeypatch.setattr(FakeMerit, '_detail', five_megabytes_each)
    monkeypatch.setattr(cvd.shutil, 'disk_usage',
                        lambda _p: SimpleNamespace(free=1024 ** 3))
    with pytest.raises(Exception, match='Not enough room on the server'):
        _run(module)
    assert fetched == [], 'nothing was downloaded'
    assert cvd.PHOTO_REPORTS.acquire(blocking=False), 'the next one can run'
    cvd.PHOTO_REPORTS.release()


def test_the_room_needed_is_the_photos_twice_over_and_some_spare(tmp_path,
                                                                 monkeypatch):
    subs = [{'attachments': [
        {'originalFilename': 'a.jpg', 'sizeInBytes': 3 * 1024 ** 3},
        {'originalFilename': 'report.pdf', 'sizeInBytes': 50 * 1024 ** 3}]}]
    need = 2 * 3 * 1024 ** 3 + cvd.SPARE_BYTES
    monkeypatch.setattr(cvd.shutil, 'disk_usage',
                        lambda _p: SimpleNamespace(free=need))
    assert cvd.room_for_photos(subs, tmp_path) == 3 * 1024 ** 3, \
        'only photos count'
    monkeypatch.setattr(cvd.shutil, 'disk_usage',
                        lambda _p: SimpleNamespace(free=need - 1))
    with pytest.raises(Exception, match='3.0 GB'):
        cvd.room_for_photos(subs, tmp_path)
