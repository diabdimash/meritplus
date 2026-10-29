"""
The sweep that keeps a long running process from filling up.

Four things accumulated and nothing removed any of them. Jobs stayed in memory
for the life of the process; sessions stayed with them, each holding somebody's
Merit cookies long after they had gone; files were written to outputs and never
taken away, which on this machine had reached 1.7 GB across a thousand files
before anybody looked; and NiceGUI wrote a storage file for every browser it
ever answered and removed it for none of them, which is a hundred and twelve
files here after an afternoon of restarts, ten of them holding somebody's email
address with nothing that would ever take it off the disk.

Three of the four already had a way to clean them up. The job sweep was written and
commented out at the call site, because it was started with asyncio.create_task
from a synchronous function that runs before there is a loop to attach it to.
Session pruning was written and never called at all. File retention was never
written. So this is one loop that runs all three, started on the event loop
once it exists.

Files are kept unless a retention is set in the environment, because a
checkout on somebody's machine must not start deleting the work already in it.
A deployment sets TEMP_RETENTION_HOURS and OUTPUT_RETENTION_HOURS; there the
app generates a document, somebody downloads it or it is filed into Merit, and
Merit is the record from then on. Jobs and sessions are swept either way: they
are memory rather than anybody's files, and nothing is lost by dropping them.

Browser storage is swept either way too, for the same reason: what NiceGUI
leaves in .nicegui/ is a remembered email address and a remembered document
type, not anybody's work and not anybody's session. Being signed in is held in
core.session, in memory, and is already gone twelve idle hours or one restart
before any of this applies.

Nothing here is allowed to raise. A sweep that fails takes the loop down with
it and the leak comes back silently, which is worse than a file left on disk.
"""

import asyncio
import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional

from nicegui import app

from config.settings import settings
from core import session
from core.job_manager import job_manager
from core.logger import logger

#: How often the sweep runs. Everything it removes is measured in hours or
#: days, so this only has to be often enough that nothing piles up between.
SWEEP_INTERVAL_SECONDS = 3600

def _retention(hours: int) -> Optional[timedelta]:
    """A retention, or None meaning keep. Both are set in the environment."""
    return timedelta(hours=hours) if hours and hours > 0 else None


def temp_retention() -> Optional[timedelta]:
    """Working files: uploads already read, images already used in a report."""
    return _retention(settings.TEMP_RETENTION_HOURS)


def output_retention() -> Optional[timedelta]:
    """Reports, certificates, filled spreadsheets. What somebody asked for."""
    return _retention(settings.OUTPUT_RETENTION_HOURS)


def storage_retention() -> Optional[timedelta]:
    """A browser's remembered email and preferences, in .nicegui/."""
    return _retention(settings.USER_STORAGE_RETENTION_HOURS)

#: Swept, with what they hold and how long it lives.
#:   - outputs/ and everything below it: what somebody asked for --
#:     disposition reports at the root, certificates and spreadsheets in
#:     cos_exports, analytics exports in analytics, and whatever folder the
#:     next feature writes into
#:   - outputs/temp      working files, including downloaded images below it,
#:                       on a retention of their own
#: The whole of outputs rather than a list of its folders. The list was
#: cos_exports and the root, and outputs/analytics -- written by every
#: analytics export -- was on it for no one, so it was kept for ever.
#:
#: outputs/logs is deliberately absent. Deleting the record of what happened
#: is not housekeeping; the logger keeps two weeks of it and removes the rest
#: itself (core/logger.py, LOG_DAYS_KEPT).
def _swept() -> List[tuple]:
    outputs, temp = output_retention(), temp_retention()
    folders = []
    if outputs:
        folders.append((settings.OUTPUTS_DIR, outputs, True))
    if temp:
        folders.append((settings.TEMP_DIR, temp, True))
    return folders


def _protected() -> List[Path]:
    """Directories never swept, whatever is above them."""
    return [settings.OUTPUTS_DIR / 'logs']


def _swept_on_other_terms(folder: Path) -> List[Path]:
    """
    Directories below `folder` that another entry of `_swept` answers for.

    outputs/temp is inside outputs, and working files are kept on their own
    retention: six hours where a deliverable is kept a day, or swept while
    deliverables are kept for ever. Reached by the outputs sweep as well, they
    would go on whichever came first.
    """
    if folder == settings.OUTPUTS_DIR:
        return [settings.TEMP_DIR]
    return []


#: Below outputs/temp, a folder per session holding its dropped certificates.
#: The files in them go with the rest of temp; the folders, once empty and as
#: old as the files would be, go too, or one is left behind for every session
#: there has ever been.
_SESSION_FOLDERS = ('cos_uploads',)


def _prune_empty_session_folders(cutoff: datetime) -> int:
    gone = 0
    for parent in _SESSION_FOLDERS:
        holder = settings.TEMP_DIR / parent
        if not holder.is_dir():
            continue
        for folder in holder.iterdir():
            try:
                if (folder.is_dir() and not any(folder.iterdir())
                        and datetime.fromtimestamp(folder.stat().st_mtime) < cutoff):
                    folder.rmdir()
                    gone += 1
            except OSError as exc:
                # Written into since the listing. It is in use; leave it.
                logger.debug(f"Left {folder.name} where it was: {exc}")
    return gone


def _check_retention_outlives_jobs():
    """
    A finished job offers a download button for as long as it is listed. If a
    file could go before the job that points at it, that button would be there
    and broken, so the file has to outlive the job by construction.
    """
    outputs = output_retention()
    if outputs is None:
        return
    job_life = timedelta(hours=settings.JOB_CLEANUP_HOURS)
    if outputs <= job_life:
        raise AssertionError(
            f"Outputs are kept {outputs} but jobs are listed for {job_life}. "
            f"A job would outlive the file it downloads. Set "
            f"OUTPUT_RETENTION_HOURS above JOB_CLEANUP_HOURS.")


def prune_files(now: datetime = None) -> Dict[str, int]:
    """
    Remove files past their retention. Returns what went, per directory.

    Directories are left where they are: they cost nothing, they are recreated
    at startup anyway, and removing one that a run is about to write into is a
    way to break a job to save an inode. The one exception is a per-session
    upload folder that is empty and has been for as long as its files would
    have lived: there is one for every session there has ever been, and the
    session it belonged to is long gone.
    """
    _check_retention_outlives_jobs()
    now = now or datetime.now()
    removed: Dict[str, int] = {}
    protected = [p.resolve() for p in _protected()]

    for folder, retention, recursive in _swept():
        if not folder.exists():
            continue
        cutoff = now - retention
        gone = 0
        elsewhere = protected + [p.resolve() for p in _swept_on_other_terms(folder)]
        candidates = folder.rglob('*') if recursive else folder.glob('*')
        for path in candidates:
            try:
                if not path.is_file():
                    continue
                resolved = path.resolve()
                if any(resolved == p or p in resolved.parents for p in elsewhere):
                    continue
                if datetime.fromtimestamp(path.stat().st_mtime) >= cutoff:
                    continue
                path.unlink()
                gone += 1
            except OSError as exc:
                # Open in Excel, or gone since the listing. Neither is worth
                # stopping the sweep for.
                logger.debug(f"Left {path.name} where it was: {exc}")
            except Exception as exc:
                logger.warning(f"Could not consider {path}: {exc}")
        if gone:
            removed[folder.name] = gone
            logger.info(f"Removed {gone} file(s) from {folder.name}")

    temp = temp_retention()
    if temp:
        try:
            _prune_empty_session_folders(now - temp)
        except Exception as exc:
            logger.warning(f"Could not tidy the per-session upload folders: {exc}")
    return removed


#: Written by NiceGUI for every browser it has ever answered, and removed by
#: it for none of them. One file per session cookie, named for the session id.
STORAGE_GLOB = 'storage-user-*.json'

#: The only thing most of these files hold. It is an index into core.session's
#: table, which lives in memory: it is emptied by prune() after twelve idle
#: hours, and by any restart at all. So a file holding nothing else is a
#: pointer to something that has usually already gone, and is worth keeping
#: only as long as the thing it points at could still be there.
POINTER_ONLY = {'sid'}


def _storage_dir() -> Path:
    """Where NiceGUI keeps them. It is configurable, so ask rather than guess."""
    return Path(app.storage.path)


def _live_sessions() -> set:
    """
    Session ids this process currently holds open.

    Not a correctness requirement -- NiceGUI writes the file again the next
    time the dict changes, so removing one underneath a live session loses the
    remembered email and nothing more. It is here because sweeping a file that
    is in use to have it immediately rewritten is pointless work, and because
    a sweep should not race the thing it is tidying up after.
    """
    return set(getattr(app.storage, '_users', {}))


def _worth_keeping(path: Path) -> bool:
    """
    Whether this file holds anything somebody would miss.

    A file that will not parse is included in the answer: NiceGUI reads it,
    fails the same way, and carries on with an empty dict, so it is already
    worth nothing to anyone.
    """
    try:
        held = json.loads(path.read_text(encoding='utf-8'))
    except Exception:
        return False
    return bool(set(held) - POINTER_ONLY) if isinstance(held, dict) else False


def prune_user_storage(now: datetime = None) -> int:
    """
    Remove browser storage files nobody can still be using.

    Two ages, because the files are two different things. One that remembers
    an email address or a document type is a convenience worth a month. One
    that holds only a session id is a pointer into memory this process no
    longer has, so it is kept for as long as that memory would have lived and
    no longer.

    Being signed in is not among what is lost either way. The Merit cookies
    are held server side in core.session and are already gone by the time any
    of this applies; what a swept file costs its owner is typing their address
    again.
    """
    retention = storage_retention()
    if retention is None:
        return 0

    folder = _storage_dir()
    if not folder.exists():
        return 0

    now = now or datetime.now()
    kept_until = now - retention
    pointers_until = now - session.SESSION_IDLE_TIMEOUT
    live = _live_sessions()
    gone = 0

    for path in folder.glob(STORAGE_GLOB):
        try:
            if not path.is_file():
                continue
            if path.stem[len('storage-user-'):] in live:
                continue
            # Last written, not last visited: NiceGUI only writes when the
            # stored data changes, so a file whose owner visits daily and
            # changes nothing still ages. That is why neither cut-off is
            # short, and why nothing that matters is decided by this one.
            touched = datetime.fromtimestamp(path.stat().st_mtime)
            cutoff = kept_until if _worth_keeping(path) else pointers_until
            if touched >= cutoff:
                continue
            path.unlink()
            gone += 1
        except OSError as exc:
            # Gone since the listing, or held open. Neither is worth stopping
            # the sweep for.
            logger.debug(f"Left {path.name} where it was: {exc}")
        except Exception as exc:
            logger.warning(f"Could not consider {path}: {exc}")

    if gone:
        logger.info(f"Removed {gone} browser storage file(s) from {folder.name}")
    return gone


def sweep() -> Dict[str, int]:
    """
    One pass over all three. Safe to call at any time, and never raises.

    Returns what it removed, which is what the tests read and what goes in the
    log so a process that is quietly failing to clean up says so.
    """
    done = {'jobs': 0, 'sessions': 0, 'files': 0, 'storage': 0}

    try:
        before = len(job_manager.jobs)
        job_manager.cleanup_old_jobs()
        done['jobs'] = before - len(job_manager.jobs)
    except Exception as exc:
        logger.error(f"Job sweep failed: {exc}")

    try:
        done['sessions'] = session.prune()
    except Exception as exc:
        logger.error(f"Session sweep failed: {exc}")

    try:
        done['files'] = sum(prune_files().values())
    except Exception as exc:
        logger.error(f"File sweep failed: {exc}")

    try:
        done['storage'] = prune_user_storage()
    except Exception as exc:
        logger.error(f"Browser storage sweep failed: {exc}")

    if any(done.values()):
        logger.info(f"Housekeeping removed {done['jobs']} job(s), "
                    f"{done['sessions']} session(s), {done['files']} file(s), "
                    f"{done['storage']} browser storage file(s)")
    return done


async def run_forever():
    """Sweep on a timer until the process ends."""
    def said(retention):
        return f"after {retention}" if retention else "kept"

    logger.info(
        f"Housekeeping every {SWEEP_INTERVAL_SECONDS // 60} minutes: jobs after "
        f"{settings.JOB_CLEANUP_HOURS}h, sessions after "
        f"{session.SESSION_IDLE_TIMEOUT}, working files "
        f"{said(temp_retention())}, outputs {said(output_retention())}, "
        f"browser storage {said(storage_retention())}")
    while True:
        try:
            await asyncio.sleep(SWEEP_INTERVAL_SECONDS)
            await asyncio.to_thread(sweep)
        except asyncio.CancelledError:
            logger.info("Housekeeping stopped")
            raise
        except Exception as exc:
            # Keep the loop alive. A sweep that dies takes every later sweep
            # with it and the leak comes back with nothing said.
            logger.error(f"Housekeeping pass failed, carrying on: {exc}")


def start():
    """
    Begin sweeping. Call once the event loop is running.

    This is why the old call was commented out: it was made from init_app,
    which runs before ui.run, so there was no loop for the task to attach to.
    """
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        logger.error("Housekeeping not started: no event loop yet")
        return None
    return asyncio.create_task(run_forever())
