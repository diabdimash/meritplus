"""
Three ways concurrent users used to interfere with each other.

All three were invisible on a laptop, where one process serves one person.
"""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

import pytest

from core.files import reserve_unique_path
from core.job_manager import JobManager, JobStatus


# --------------------------------------------------------------------------
# Reports are listed per session
# --------------------------------------------------------------------------

@pytest.fixture
def manager():
    return JobManager(max_workers=1)


def test_jobs_are_listed_per_owner(manager):
    mine = manager.create_job('My Report', owner='session-a')
    theirs = manager.create_job('Their Report', owner='session-b')

    assert manager.get_jobs_for('session-a') == [mine]
    assert manager.get_jobs_for('session-b') == [theirs]


def test_unowned_jobs_are_not_visible_to_anyone(manager):
    """An unclaimed job stays private rather than becoming everyone's."""
    manager.create_job('Orphan')  # no owner

    assert manager.get_jobs_for(None) == []
    assert manager.get_jobs_for('session-a') == []
    assert len(manager.get_all_jobs()) == 1  # still there for diagnostics


def test_owner_survives_status_changes(manager):
    job = manager.create_job('Report', owner='session-a')
    job.status = JobStatus.COMPLETED
    job.result = '/outputs/report.xlsx'

    assert manager.get_jobs_for('session-a') == [job]
    assert manager.get_jobs_for('session-b') == []


def _finished_long_ago(manager, owner, count):
    from datetime import datetime, timedelta
    for n in range(count):
        job = manager.create_job(f'Old {n}', owner=owner)
        job.status = JobStatus.COMPLETED
        job.completed_at = datetime.now() - timedelta(days=30)


def test_listing_jobs_while_the_sweep_removes_them_does_not_raise(manager):
    """
    The housekeeping sweep runs cleanup_old_jobs on a worker thread while the
    pages' timers list jobs on the event loop. Iterating the dict itself while
    the sweep deleted from it raised "dictionary changed size during
    iteration" in the middle of drawing somebody's list.
    """
    import threading
    import time

    failures = []
    stop = time.monotonic() + 0.6

    def sweeping():
        while time.monotonic() < stop:
            _finished_long_ago(manager, 'session-a', 200)
            manager.cleanup_old_jobs(hours=1)

    sweeper = threading.Thread(target=sweeping)
    sweeper.start()
    try:
        while time.monotonic() < stop:
            try:
                manager.get_jobs_for('session-a')
                manager.get_active_jobs()
                manager.get_all_jobs()
            except RuntimeError as exc:
                failures.append(exc)
                break
    finally:
        sweeper.join()
    assert failures == []


def test_a_listing_is_a_copy_the_sweep_cannot_change(manager):
    _finished_long_ago(manager, 'session-a', 3)
    listed = manager.get_jobs_for('session-a')
    assert manager.cleanup_old_jobs(hours=1) == 3
    assert len(listed) == 3 and manager.get_jobs_for('session-a') == []


# --------------------------------------------------------------------------
# Each report downloads photos into its own directory
# --------------------------------------------------------------------------

def _handler(tmp_path, name):
    from features.disposition.images import ImageHandler
    return ImageHandler(mock.Mock(), tmp_path / name)


def test_each_job_gets_its_own_image_directory(tmp_path):
    a = _handler(tmp_path, 'images_job_a')
    b = _handler(tmp_path, 'images_job_b')
    assert a.output_dir != b.output_dir


def test_cleanup_does_not_touch_another_jobs_photos(tmp_path):
    """
    The failure this prevents produced a wrong document, not an error: one job
    finishing wiped the shared folder while another was still downloading, and
    that report came out with images silently missing.
    """
    a = _handler(tmp_path, 'images_job_a')
    b = _handler(tmp_path, 'images_job_b')
    (a.output_dir / 'photo1.jpg').write_bytes(b'a')
    (b.output_dir / 'photo2.jpg').write_bytes(b'b')
    (b.output_dir / 'photo3.jpg').write_bytes(b'b')

    a.cleanup()

    assert not a.output_dir.exists()
    assert sorted(p.name for p in b.output_dir.iterdir()) == ['photo2.jpg', 'photo3.jpg']


def test_disposition_module_scopes_images_by_job_id():
    from features.disposition.cvd import DispositionModule

    module = DispositionModule(mock.Mock())
    assert not hasattr(module, 'image_handler'), "a shared handler is the bug"

    job_a, job_b = mock.Mock(id='aaa'), mock.Mock(id='bbb')
    a = module._job_image_handler(job_a)
    b = module._job_image_handler(job_b)

    assert a.output_dir != b.output_dir
    assert 'aaa' in a.output_dir.name and 'bbb' in b.output_dir.name
    a.cleanup()
    b.cleanup()


# --------------------------------------------------------------------------
# Report filenames cannot collide
# --------------------------------------------------------------------------

def test_reserve_unique_path_suffixes_on_collision(tmp_path):
    first = reserve_unique_path(tmp_path, 'report.xlsx')
    second = reserve_unique_path(tmp_path, 'report.xlsx')

    assert first.name == 'report.xlsx'
    assert second.name == 'report_1.xlsx'
    assert first != second


def test_reserve_unique_path_is_safe_under_concurrency(tmp_path):
    """
    Simultaneous runs of the same site used to produce the same path.

    Checking-then-writing is not enough: on Linux the loser overwrites the
    winner with no error, so the name is claimed atomically instead.
    """
    with ThreadPoolExecutor(max_workers=16) as pool:
        paths = list(pool.map(
            lambda _: reserve_unique_path(tmp_path, 'Amaralina_HMH_Disposition.xlsx'),
            range(40),
        ))

    assert len(set(paths)) == 40, "two runs were handed the same path"
    assert len(list(tmp_path.iterdir())) == 40


def test_reserve_unique_path_creates_the_directory(tmp_path):
    target = tmp_path / 'does' / 'not' / 'exist'
    path = reserve_unique_path(target, 'report.xlsx')
    assert path.exists()


def test_reserve_unique_path_keeps_the_extension(tmp_path):
    assert reserve_unique_path(tmp_path, 'a.xlsx').suffix == '.xlsx'
    assert reserve_unique_path(tmp_path, 'b.docx').suffix == '.docx'
