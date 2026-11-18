"""
A server that has stopped answering ends itself, so the host starts it again.

On 12 Nov 2026 the app stopped answering for six days. Railway showed it
Active the whole time: it checks /healthz when a deployment goes up and never
again, and its restart rule only fires when the container exits, which a
process that is alive and stuck never does.

So the app watches itself. A task on the event loop notes the time every few
seconds; a thread off the loop checks the note. If the loop has not got round
to it for `STALLED` -- everything a browser asks of the server goes through
that loop, so a loop that silent is a server answering nobody -- the thread
logs why and exits the process with a failure code. The container ends, and
Railway's restart policy brings up a fresh one in a minute rather than a week.

The limit is long on purpose. Nothing heavy runs on the loop any more --
exports, reads and reports are all in workers -- so a loop five minutes late
is not busy, it is stuck, and a restart is the only thing that will help.
"""

import asyncio
import os
import threading
import time

from core.logger import logger

#: How long the loop may go without noting the time before the process ends.
STALLED = float(os.environ.get('WATCHDOG_STALLED_SECONDS') or 300)

#: How often the loop notes the time, and the thread looks.
BEAT = 5.0

_last = [time.monotonic()]
_started = [False]


async def _beat():
    while True:
        _last[0] = time.monotonic()
        await asyncio.sleep(BEAT)


def _watch(limit: float, end):
    while True:
        time.sleep(BEAT)
        quiet = time.monotonic() - _last[0]
        if quiet > limit:
            logger.critical(
                f'Watchdog: the server has not answered for {quiet:.0f} s. '
                f'Exiting so the host restarts it.')
            end()
            return


def _exit():
    # os._exit, not sys.exit: a stuck loop is why we are here, and an orderly
    # shutdown would wait on it. Handlers are flushed first so the reason
    # reaches the log.
    for handler in logger.handlers:
        try:
            handler.flush()
        except Exception:                                     # noqa: BLE001
            pass
    os._exit(1)


def start(limit: float = STALLED, end=_exit):
    """Begin watching. Call once the event loop is running."""
    if _started[0]:
        return None
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        logger.error("Watchdog not started: no event loop yet")
        return None
    _started[0] = True
    _last[0] = time.monotonic()
    threading.Thread(target=_watch, args=(limit, end), name='watchdog',
                     daemon=True).start()
    logger.info(f'Watchdog: the process ends if the server is silent for '
                f'{limit:.0f} s')
    return asyncio.create_task(_beat())
