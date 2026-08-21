"""
The sweep that keeps a long running process from filling up.

Three things accumulated and nothing removed any of them. Jobs stayed in memory
for the life of the process; sessions stayed with them, each holding somebody's
Merit cookies long after they had gone; and files were written to outputs and
never taken away, which on this machine had reached 1.7 GB across a thousand
files before anybody looked.

All three already had a way to clean them up. The job sweep was written and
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

Nothing here is allowed to raise. A sweep that fails takes the loop down with
it and the leak comes back silently, which is worse than a file left on disk.
"""

import asyncio
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional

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

#: Swept, with what they hold and how long it lives.
#:   - outputs/          disposition reports, written to the root
#:   - outputs/cos_exports  certificates and spreadsheets
#:   - outputs/temp      working files, including downloaded images below it
#: outputs/logs is deliberately absent. Deleting the record of what happened
#: is not housekeeping, and the logger rotates its own files.
def _swept() -> List[tuple]:
    outputs, temp = output_retention(), temp_retention()
    folders = []
    if outputs:
        folders.append((settings.OUTPUTS_DIR, outputs, False))
        folders.append((settings.OUTPUTS_DIR / 'cos_exports', outputs, True))
    if temp:
        folders.append((settings.TEMP_DIR, temp, True))
    return folders


def _protected() -> List[Path]:
    """Directories never swept, whatever is above them."""
    return [settings.OUTPUTS_DIR / 'logs']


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
    way to break a job to save an inode.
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
        candidates = folder.rglob('*') if recursive else folder.glob('*')
        for path in candidates:
            try:
                if not path.is_file():
                    continue
                resolved = path.resolve()
                if any(resolved == p or p in resolved.parents for p in protected):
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
    return removed


def sweep() -> Dict[str, int]:
    """
    One pass over all three. Safe to call at any time, and never raises.

    Returns what it removed, which is what the tests read and what goes in the
    log so a process that is quietly failing to clean up says so.
    """
    done = {'jobs': 0, 'sessions': 0, 'files': 0}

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

    if any(done.values()):
        logger.info(f"Housekeeping removed {done['jobs']} job(s), "
                    f"{done['sessions']} session(s), {done['files']} file(s)")
    return done


async def run_forever():
    """Sweep on a timer until the process ends."""
    def said(retention):
        return f"after {retention}" if retention else "kept"

    logger.info(
        f"Housekeeping every {SWEEP_INTERVAL_SECONDS // 60} minutes: jobs after "
        f"{settings.JOB_CLEANUP_HOURS}h, sessions after "
        f"{session.SESSION_IDLE_TIMEOUT}, working files "
        f"{said(temp_retention())}, outputs {said(output_retention())}")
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
