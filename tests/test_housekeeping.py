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
from pathlib import Path

import pytest

from config.settings import settings
from core import housekeeping, session
from core.job_manager import JobStatus, job_manager

HOUR = timedelta(hours=1)
DAY = timedelta(days=1)


@pytest.fixture(autouse=True)
def never_the_real_storage(tmp_path, monkeypatch):
    """
    No test may reach the real .nicegui, whether it says storage or not.

    Written after a test that only asked for the `outputs` fixture called
    sweep(), which reaches every sweep there is, and removed ninety-six files
    from the checkout it was running in. The `outputs` fixture has guarded
    against exactly this since it was written; the storage sweep arrived later
    and was only guarded where it was named.
    """
    somewhere_else = tmp_path / 'not-the-real-nicegui'
    somewhere_else.mkdir()
    monkeypatch.setattr(housekeeping, '_storage_dir', lambda: somewhere_else)
    return somewhere_else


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


def test_analytics_exports_are_swept_on_the_same_terms(outputs):
    """Written by every analytics export, and once kept for ever."""
    recent = aged(outputs / 'analytics' / 'recent.xlsx', 2 * DAY)
    ancient = aged(outputs / 'analytics' / 'ancient.xlsx', 40 * DAY)
    nested = aged(outputs / 'some_new_feature' / 'deep' / 'old.pdf', 40 * DAY)
    housekeeping.prune_files()
    assert recent.exists()
    assert not ancient.exists() and not nested.exists()


def test_working_files_keep_their_own_retention_inside_outputs(outputs, monkeypatch):
    """temp is below outputs, and is not swept on the outputs' terms."""
    monkeypatch.setattr(settings, 'TEMP_RETENTION_HOURS', 0)
    working = aged(outputs / 'temp' / 'upload.xlsx', 40 * DAY)
    report = aged(outputs / 'old_report.xlsx', 40 * DAY)
    housekeeping.prune_files()
    assert working.exists()
    assert not report.exists()


def test_an_empty_upload_folder_of_a_session_long_gone_goes(outputs):
    import os
    holder = outputs / 'temp' / 'cos_uploads'
    old, busy, new = holder / ('a' * 32), holder / ('b' * 32), holder / ('c' * 32)
    for folder in (old, busy, new):
        folder.mkdir(parents=True)
    aged(busy / 'COS Letter_x.pdf', 1 * HOUR)
    when = (datetime.now() - 3 * DAY).timestamp()
    os.utime(old, (when, when))

    housekeeping.prune_files()

    assert not old.exists()
    assert busy.exists() and new.exists()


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
    monkeypatch.setattr(housekeeping, 'prune_user_storage',
                        lambda *a, **kw: (_ for _ in ()).throw(OSError('disk')))
    assert housekeeping.sweep() == {'jobs': 0, 'sessions': 0, 'files': 0,
                                    'storage': 0}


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


# -- browser storage -------------------------------------------------------
#
# NiceGUI writes one file per browser session into .nicegui/ and removes it for
# none of them. It prunes the tab storage beside it and not this. The checkout
# these tests were written in had a hundred and twelve, ten holding an email
# address, none of which anything would ever have taken off the disk.

@pytest.fixture
def storage(never_the_real_storage, monkeypatch):
    """The stand-in .nicegui, with a deployment's settings on it."""
    from nicegui import app
    monkeypatch.setattr(housekeeping, '_live_sessions', set)
    monkeypatch.setattr(settings, 'USER_STORAGE_RETENTION_HOURS', 30 * 24)
    assert app is not None          # the import is the point: it must exist
    return never_the_real_storage


def stored(root, sid, held, age):
    """A browser storage file holding `held`, last written `age` ago."""
    import json
    import os
    path = root / f'storage-user-{sid}.json'
    path.write_text(json.dumps(held), encoding='utf-8')
    when = (datetime.now() - age).timestamp()
    os.utime(path, (when, when))
    return path


def test_a_pointer_to_a_session_that_has_gone_is_swept(storage):
    """
    `sid` indexes core.session's table, which is memory: it is emptied after
    twelve idle hours and by every restart. A file holding nothing else points
    at something that has already gone.
    """
    dead = stored(storage, 'aaa', {'sid': 'aaa'}, 2 * DAY)
    assert housekeeping.prune_user_storage() == 1
    assert not dead.exists()


def test_a_pointer_is_kept_while_what_it_points_at_could_live(storage):
    fresh = stored(storage, 'bbb', {'sid': 'bbb'}, HOUR)
    assert housekeeping.prune_user_storage() == 0
    assert fresh.exists()


def test_a_remembered_email_is_kept_far_longer_than_a_pointer(storage):
    """Past the session timeout, well short of the retention."""
    known = stored(storage, 'ccc', {'sid': 'ccc', 'email': 'a@b.c'}, 5 * DAY)
    assert housekeeping.prune_user_storage() == 0
    assert known.exists()


def test_a_remembered_email_goes_in_the_end(storage):
    old = stored(storage, 'ddd', {'sid': 'ddd', 'email': 'a@b.c'}, 400 * DAY)
    assert housekeeping.prune_user_storage() == 1
    assert not old.exists()


def test_a_file_that_will_not_parse_is_worth_nothing_to_anyone(storage):
    """NiceGUI reads it, fails the same way, and carries on with an empty dict."""
    broken = storage / 'storage-user-eee.json'
    broken.write_text('{not json', encoding='utf-8')
    import os
    when = (datetime.now() - 2 * DAY).timestamp()
    os.utime(broken, (when, when))
    assert housekeeping.prune_user_storage() == 1
    assert not broken.exists()


def test_a_session_this_process_is_holding_open_is_left_alone(storage, monkeypatch):
    """Sweeping a file in use is work done to have NiceGUI write it again."""
    live = stored(storage, 'fff', {'sid': 'fff'}, 400 * DAY)
    monkeypatch.setattr(housekeeping, '_live_sessions', lambda: {'fff'})
    assert housekeeping.prune_user_storage() == 0
    assert live.exists()


def test_the_general_storage_is_never_swept(storage):
    """It is the app's own, not a browser's, however old it gets."""
    import os
    shared = storage / 'storage-general.json'
    shared.write_text('{"anything": 1}', encoding='utf-8')
    when = (datetime.now() - 400 * DAY).timestamp()
    os.utime(shared, (when, when))
    housekeeping.prune_user_storage()
    assert shared.exists()


def test_a_retention_of_zero_keeps_everything(storage, monkeypatch):
    monkeypatch.setattr(settings, 'USER_STORAGE_RETENTION_HOURS', 0)
    kept = stored(storage, 'ggg', {'sid': 'ggg'}, 400 * DAY)
    assert housekeeping.prune_user_storage() == 0
    assert kept.exists()


def test_browser_storage_is_swept_by_default(monkeypatch):
    """
    Unlike outputs, which default to keeping. These are not anybody's work:
    what is lost is a remembered email address, and being signed in is held
    somewhere else entirely.
    """
    from config.settings import Settings
    assert Settings.USER_STORAGE_RETENTION_HOURS == 30 * 24


def test_a_missing_storage_folder_is_not_an_error(tmp_path, monkeypatch):
    monkeypatch.setattr(housekeeping, '_storage_dir', lambda: tmp_path / 'nope')
    monkeypatch.setattr(settings, 'USER_STORAGE_RETENTION_HOURS', 24)
    assert housekeeping.prune_user_storage() == 0


def test_the_sweep_runs_it_and_says_so(storage):
    stored(storage, 'hhh', {'sid': 'hhh'}, 400 * DAY)
    done = housekeeping.sweep()
    assert done['storage'] == 1


def test_a_failing_storage_sweep_does_not_stop_the_others(monkeypatch):
    """Nothing here is allowed to take the loop down with it."""
    def broken():
        raise OSError('disk went away')
    monkeypatch.setattr(housekeeping, 'prune_user_storage', broken)
    done = housekeeping.sweep()
    assert done['storage'] == 0


def test_no_test_here_can_reach_the_real_storage_folder(never_the_real_storage):
    """
    The guard, asserted rather than assumed.

    It is autouse, so this passes whether or not the test asks for it -- which
    is the point: a test added later that calls sweep() and never says the word
    storage is covered too.
    """
    from nicegui import app
    assert housekeeping._storage_dir() == never_the_real_storage
    assert housekeeping._storage_dir() != Path(app.storage.path)
