"""
A log that says why somebody's page reloaded.

Users report losing their work to a reload, and there are two quite
different reasons that look identical from a desk:

    the server forgot one browser   its socket was gone longer than
                                    RECONNECT_TIMEOUT, so NiceGUI deleted the
                                    client; the browser's own script then
                                    reloads the page, and every page's state,
                                    which lives in the closure the page
                                    function built, goes with it. The person
                                    is still signed in afterwards.

    the server restarted            a redeploy, a crash, an out-of-memory
                                    kill. Merit sessions are held in memory in
                                    core.session, so everybody lands back on
                                    the login screen.

Nothing in the logs told the two apart, which is why the question could only
be answered by asking people what they saw. Each now writes one line.

The count in the "forgotten" line is what separates one person's bad wifi
from everybody dropping at once: a stalled event loop cannot answer the
socket pings, so every browser on the server is dropped inside the same few
seconds. One line an hour is somebody's laptop sleeping. Six in ten seconds
is the server.
"""

import os
import time
import uuid
from collections import deque
from typing import Deque

from nicegui import app

from config.settings import settings
from core.logger import logger

#: Forgotten browsers are counted over this many seconds, so a line can say
#: whether it was alone. Comfortably wider than the drop itself: every
#: browser on a stalled server is dropped within one reconnect timeout of
#: the others.
TOGETHER_WINDOW = 120.0

#: When this many are forgotten inside that window, it is not their wifi.
TOGETHER_ENOUGH = 3

_forgotten: Deque[float] = deque()

#: Distinct per process. Two different ids across a complaint means the
#: server restarted underneath it, whatever else the logs say.
BOOT_ID = uuid.uuid4().hex[:8]


def _say_hello() -> None:
    """
    One line per process start.

    Read against a complaint: if this line sits at the time somebody lost
    their work, the process restarted and everyone was signed out. Railway
    restarts a container whose health check fails, which a blocked event
    loop will do, so this is not only redeploys.
    """
    logger.info(
        'started: boot %s, version %s, pid %s, reconnect timeout %gs, '
        'storage secret %s',
        BOOT_ID, settings.VERSION, os.getpid(), settings.RECONNECT_TIMEOUT,
        'set' if os.environ.get('STORAGE_SECRET') else
        'GENERATED -- every restart signs everybody out',
    )


def _forget(client) -> None:
    """
    One line per browser the server gives up on.

    NiceGUI calls this from the task that deletes the client, which only
    runs when the browser has stayed away for the whole reconnect timeout.
    So this is not a page being closed -- it is a page that is still open
    somewhere, about to reload itself and lose what was on it.
    """
    now = time.monotonic()
    _forgotten.append(now)
    while _forgotten and _forgotten[0] < now - TOGETHER_WINDOW:
        _forgotten.popleft()

    together = len(_forgotten)
    where = getattr(getattr(client, 'page', None), 'path', '?')
    said = (f'forgot a browser on {where} after {settings.RECONNECT_TIMEOUT:g}s '
            f'away; its page will reload and lose what was on it')
    if together >= TOGETHER_ENOUGH:
        logger.warning(
            '%s -- %d in the last %gs, which is the server rather than one '
            'person: look for a blocked event loop or a restart (boot %s)',
            said, together, TOGETHER_WINDOW, BOOT_ID)
    else:
        logger.info('%s (boot %s)', said, BOOT_ID)


def watch() -> None:
    """Register both. Called from init_app, before the loop exists."""
    app.on_startup(_say_hello)
    app.on_disconnect(_forget)
