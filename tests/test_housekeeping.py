"""
The sweep that keeps a long running process from filling up.

Three things accumulated and nothing removed any of them. Jobs stayed for the
life of the process. Sessions stayed with them, each holding somebody's Merit
cookies long after they had gone. Files were written and never taken away,
which on the machine this was found on had reached 1.7 GB across a thousand
files.

Two of the three already had a sweep written. The job one was commented out at
the call site because it was started before there was an event loop to attach
it to; the session one was never called from anywhere.
"""

import asyncio
from datetime import datetime, timedelta

import pytest

from config.settings import settings
from core import housekeeping, session
from core.job_manager import JobStatus, job_manager

HOUR = timedelta(hours=1)
DAY = timedelta(days=1)


@pytest.fixture
def outputs(tmp_path, monkeypatch):
    """A stand-in outputs tree, so no test can reach the real one."""
    root = tmp_path / 'outputs'
    for name in ('cos_exports', 'temp', 'temp/downloaded_images', 'logs'):
        (root / name).mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(settings, 'OUTPUTS_DIR', root)
    monkeypatch.setattr(settings, 'TEMP_DIR', root / 'temp')
    monkeypatch.setattr(settings, 'IMAGES_DIR', root / 'temp' / 'downloaded_images')
    # A deployment's settings. Unset, nothing is swept at all -- see the
    # keeping-by-default tests at the end.
    monkeypatch.setattr(settings, 'TEMP_RETENTION_HOURS', 24)
    monkeypatch.setattr(settings, 'OUTPUT_RETENTION_HOURS', 24 * 30)
    return root


def aged(path, age):
    """A file that was last written `age` ago."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b'x')
    when = (datetime.now() - age).timestamp()
    import os
    os.utime(path, (when, when))
    return path


# -- working files ---------------------------------------------------------

def test_a_stale_working_file_goes(outputs):
    stale = aged(outputs / 'temp' / 'upload.xlsx', 2 * DAY)
    housekeeping.prune_files()
    assert not stale.exists()


def test_a_working_file_still_in_use_stays(outputs):
    fresh = aged(outputs / 'temp' / 'upload.xlsx', 1 * HOUR)
    housekeeping.prune_files()
    assert fresh.exists()


def test_downloaded_images_below_temp_are_swept_too(outputs):
    """A report's images are the bulk of it, and are worth nothing after."""
    stale = aged(outputs / 'temp' / 'downloaded_images' / 'joint.jpg', 2 * DAY)
    housekeeping.prune_files()
    assert not stale.exists()


# -- deliverables ----------------------------------------------------------

def test_a_report_is_kept_far_longer_than_a_working_file(outputs):
    """Two days old is stale for an upload and current for a report."""
    report = aged(outputs / 'Noble_Voyager_HMH_Disposition.xlsx', 2 * DAY)
    housekeeping.prune_files()
    assert report.exists()


def test_a_report_past_its_time_goes(outputs):
    report = aged(outputs / 'old_report.xlsx', 40 * DAY)
    housekeeping.prune_files()
    assert not report.exists()


def test_certificates_are_swept_on_the_same_terms(outputs):
    recent = aged(outputs / 'cos_exports' / 'COS Letter_new.pdf', 2 * DAY)
    ancient = aged(outputs / 'cos_exports' / 'COS Letter_old.pdf', 40 * DAY)
    housekeeping.prune_files()
    assert recent.exists()
    assert not ancient.exists()


# -- what is never touched -------------------------------------------------

def test_logs_are_never_swept(outputs):
    """Deleting the record of what happened is not housekeeping."""
    old_log = aged(outputs / 'logs' / 'app.log', 400 * DAY)
    housekeeping.prune_files()
    assert old_log.exists()


def test_directories_are_left_alone(outputs):
    aged(outputs / 'temp' / 'upload.xlsx', 2 * DAY)
    housekeeping.prune_files()
    assert (outputs / 'temp').is_dir()
    assert (outputs / 'cos_exports').is_dir()


def test_a_file_that_will_not_delete_does_not_stop_the_sweep(outputs, monkeypatch):
    """Open in Excel, on Windows. One locked file is not a failed sweep."""
    first = aged(outputs / 'temp' / 'locked.xlsx', 2 * DAY)
    second = aged(outputs / 'temp' / 'deletable.xlsx', 2 * DAY)

    real_unlink = type(first).unlink

    def refuse(self, *a, **kw):
        if self.name == 'locked.xlsx':
            raise PermissionError('in use by another process')
        return real_unlink(self, *a, **kw)

    monkeypatch.setattr(type(first), 'unlink', refuse)
    housekeeping.prune_files()
    assert first.exists()
    assert not second.exists()


def test_a_missing_outputs_tree_is_not_an_error(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, 'OUTPUTS_DIR', tmp_path / 'nothing here')
    monkeypatch.setattr(settings, 'TEMP_DIR', tmp_path / 'nothing here' / 'temp')
    assert housekeeping.prune_files() == {}


# -- the invariant that makes a download button safe -----------------------

def test_a_file_always_outlives_the_job_that_downloads_it(outputs):
    """
    A finished job shows a download button for as long as it is listed. If the
    file could go first the button would be there and broken.
    """
    assert housekeeping.output_retention() > timedelta(
        hours=settings.JOB_CLEANUP_HOURS)


def test_the_sweep_refuses_to_run_if_that_stops_being_true(outputs, monkeypatch):
    monkeypatch.setattr(settings, 'JOB_CLEANUP_HOURS', 24 * 365)
    with pytest.raises(AssertionError, match='outlive'):
        housekeeping.prune_files()


# -- jobs and sessions -----------------------------------------------------

def test_a_finished_job_past_its_time_goes(outputs):
    job = job_manager.create_job('Old report', owner='sweep-test',
                                 kind='disposition')
    job.status = JobStatus.COMPLETED
    job.completed_at = datetime.now() - timedelta(
        hours=settings.JOB_CLEANUP_HOURS + 1)
    try:
        assert housekeeping.sweep()['jobs'] >= 1
        assert job.id not in job_manager.jobs
    finally:
        job_manager.jobs.pop(job.id, None)


def test_a_running_job_is_left_alone_however_old(outputs):
    job = job_manager.create_job('Still going', owner='sweep-test', kind='cos')
    job.status = JobStatus.RUNNING
    job.completed_at = datetime.now() - timedelta(days=400)
    try:
        housekeeping.sweep()
        assert job.id in job_manager.jobs
    finally:
        job_manager.jobs.pop(job.id, None)


def test_an_idle_session_goes(outputs, monkeypatch):
    held = session.UserSession('sweep-test-session')
    held.last_seen = datetime.now() - timedelta(days=400)
    monkeypatch.setitem(session._sessions, 'sweep-test-session', held)
    assert housekeeping.sweep()['sessions'] >= 1
    assert 'sweep-test-session' not in session._sessions


def test_a_session_still_in_use_stays(outputs, monkeypatch):
    held = session.UserSession('active-session')
    held.last_seen = datetime.now()
    monkeypatch.setitem(session._sessions, 'active-session', held)
    housekeeping.sweep()
    assert 'active-session' in session._sessions


# -- the loop --------------------------------------------------------------

def test_one_sweep_failing_does_not_stop_the_others(outputs, monkeypatch):
    """A sweep that raises used to be no sweep at all."""
    monkeypatch.setattr(job_manager, 'cleanup_old_jobs',
                        lambda *a, **kw: (_ for _ in ()).throw(RuntimeError('nope')))
    aged(outputs / 'temp' / 'upload.xlsx', 2 * DAY)
    done = housekeeping.sweep()
    assert done['jobs'] == 0
    assert done['files'] == 1


def test_the_sweep_never_raises(outputs, monkeypatch):
    for name in ('cleanup_old_jobs',):
        monkeypatch.setattr(job_manager, name,
                            lambda *a, **kw: (_ for _ in ()).throw(OSError('disk')))
    monkeypatch.setattr(session, 'prune',
                        lambda *a, **kw: (_ for _ in ()).throw(OSError('disk')))
    monkeypatch.setattr(housekeeping, 'prune_files',
                        lambda *a, **kw: (_ for _ in ()).throw(OSError('disk')))
    assert housekeeping.sweep() == {'jobs': 0, 'sessions': 0, 'files': 0}


def test_starting_without_a_loop_says_so_rather_than_raising():
    """
    The previous attempt was started from a synchronous function that runs
    before ui.run, so there was no loop to attach the task to. It was commented
    out instead of moved, and nothing was swept for the life of the process.
    """
    assert housekeeping.start() is None


def test_starting_on_a_loop_gives_a_running_task():
    async def go():
        task = housekeeping.start()
        assert task is not None
        task.cancel()
        return True

    assert asyncio.run(go())


def test_it_is_registered_where_a_loop_exists():
    import main
    source = (main.__file__)
    with open(source, encoding='utf-8') as handle:
        text = handle.read()
    assert 'app.on_startup(housekeeping.start)' in text
    assert '# asyncio.create_task(job_manager.start_cleanup_task())' not in text


# -- keeping, which is what an unconfigured checkout does ------------------

def test_nothing_is_swept_unless_a_retention_is_set(tmp_path, monkeypatch):
    """
    A checkout on somebody's machine must not start deleting the work already
    in it because the code learned how.
    """
    root = tmp_path / 'outputs'
    (root / 'temp').mkdir(parents=True)
    monkeypatch.setattr(settings, 'OUTPUTS_DIR', root)
    monkeypatch.setattr(settings, 'TEMP_DIR', root / 'temp')
    monkeypatch.setattr(settings, 'TEMP_RETENTION_HOURS', 0)
    monkeypatch.setattr(settings, 'OUTPUT_RETENTION_HOURS', 0)

    ancient = aged(root / 'temp' / 'upload.xlsx', 400 * DAY)
    report = aged(root / 'report.xlsx', 400 * DAY)

    assert housekeeping.prune_files() == {}
    assert ancient.exists() and report.exists()


def test_that_is_the_shipped_default():
    from config.settings import Settings
    assert Settings.TEMP_RETENTION_HOURS == 0
    assert Settings.OUTPUT_RETENTION_HOURS == 0


def test_working_files_can_be_swept_while_deliverables_are_kept(outputs, monkeypatch):
    """
    The whole leak was working files. Somebody may want the deliverables kept
    for ever and still not want a gigabyte of read uploads.
    """
    monkeypatch.setattr(settings, 'OUTPUT_RETENTION_HOURS', 0)
    working = aged(outputs / 'temp' / 'upload.xlsx', 40 * DAY)
    report = aged(outputs / 'old_report.xlsx', 400 * DAY)

    housekeeping.prune_files()
    assert not working.exists()
    assert report.exists()


def test_jobs_and_sessions_are_swept_even_when_no_files_are(outputs, monkeypatch):
    """They are memory, not anybody's files. Nothing is lost by dropping them."""
    monkeypatch.setattr(settings, 'TEMP_RETENTION_HOURS', 0)
    monkeypatch.setattr(settings, 'OUTPUT_RETENTION_HOURS', 0)

    job = job_manager.create_job('Old', owner='sweep-test', kind='cos')
    job.status = JobStatus.COMPLETED
    job.completed_at = datetime.now() - timedelta(days=400)
    held = session.UserSession('idle-session')
    held.last_seen = datetime.now() - timedelta(days=400)
    monkeypatch.setitem(session._sessions, 'idle-session', held)

    try:
        done = housekeeping.sweep()
        assert done['jobs'] >= 1 and done['sessions'] >= 1
        assert done['files'] == 0
    finally:
        job_manager.jobs.pop(job.id, None)


def test_a_bad_retention_in_the_environment_falls_back_to_keeping(monkeypatch):
    from config.settings import _env_hours
    monkeypatch.setenv('SOME_RETENTION', 'later')
    assert _env_hours('SOME_RETENTION', 0) == 0
    monkeypatch.setenv('SOME_RETENTION', '-5')
    assert _env_hours('SOME_RETENTION', 0) == 0
    monkeypatch.setenv('SOME_RETENTION', '6')
    assert _env_hours('SOME_RETENTION', 0) == 6
