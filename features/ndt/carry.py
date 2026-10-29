"""
Getting a dropped file to Merit without it ever being held here.

The module reads filenames. That is its whole economy: a campaign is three
and a half thousand files and up to seventy gigabytes, and the folder on
somebody's disk is never touched. Filing is the one thing that needs the
files themselves, and the Merit session is on this server rather than in the
browser, so the bytes have to pass through.

Pass through is the whole design. An earlier version of this held a joint's
files until it had them all and then uploaded them, which at seventy
gigabytes across two hundred joints is a third of a gigabyte in memory per
joint, per person filing. What happens instead:

    the browser sends one file            to this server
    this server sends it straight on      to Merit, as it arrives
    what is kept is the name Merit gave   about eighty bytes

So the high-water mark is one file rather than one joint, and it is a file
the web framework has already spooled to disk rather than into memory. Two
hundred joints and seventy gigabytes cost the same as one joint and twenty
megabytes, which is the only reason this is possible at all.

One file at a time, in order, because a browser told to post sixteen at once
opens sixteen connections, reads sixteen files off the disk together, and
turns a slow upload into a failed one.

A run is opened for the paths it will send and refuses anything else. The
route is reachable by whatever a signed-in page can be made to do, and a run
that accepted anything it was offered would be a way to push files into
Merit from a page.

And it is opened for one session, and takes files from that session only.
The files go into Merit on the session of whoever posts them, and the record
is written afterwards on the session of whoever opened the run; a token alone
let any signed-in user post into somebody else's run, putting their files on
the other person's inspection.
"""

import threading
import time
import uuid
from typing import Dict, List, Optional

from core import session
from core.logger import logger

#: How long a run may sit unfinished before its room is taken. Long enough
#: for a joint of very large scans on a poor connection.
KEEP_SECONDS = 60 * 60

#: The most runs to hold at once. Each is a few hundred bytes; the cap is
#: about not accumulating them for ever, not about memory.
MOST_RUNS = 200


class Run:
    """One joint's filing, and the names Merit gave its files."""

    def __init__(self, token: str, joint_id: str, inspection_id: str,
                 wanted: List[str], owner: str = ''):
        self.token = token
        #: The session id of the browser that opened it. Empty is nobody's,
        #: and a run that is nobody's takes files from nobody.
        self.owner = str(owner or '')
        self.joint_id = joint_id
        self.inspection_id = inspection_id
        self.wanted = list(wanted)
        #: path -> the name Merit stored it under. The only thing kept.
        self.stored: Dict[str, str] = {}
        #: path -> how many bytes went up, for what Merit is told afterwards.
        self.sizes: Dict[str, int] = {}
        self.opened = time.time()
        self.failed = ''

    def belongs_to(self, session_id: str) -> bool:
        return bool(self.owner) and self.owner == str(session_id or '')

    def wants(self, path: str) -> bool:
        return path in self.wanted and path not in self.stored

    def took(self, path: str, name: str, size: int) -> None:
        self.stored[path] = name
        self.sizes[path] = int(size or 0)
        self.opened = time.time()

    @property
    def missing(self) -> List[str]:
        return [p for p in self.wanted if p not in self.stored]

    @property
    def done(self) -> bool:
        return not self.missing and not self.failed

    @property
    def sent(self) -> int:
        return len(self.stored)


class Carrier:
    """
    Every filing run in flight, for every browser.

    Keyed by a token, and each run owned by the session that opened it: the
    route takes a file only from that session (see `Run.belongs_to`), so
    holding somebody else's token is not a way into their run.
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._runs: Dict[str, Run] = {}

    def open(self, joint_id: str, inspection_id: str,
             wanted: List[str], owner: Optional[str] = None) -> Run:
        """
        A run for these paths, belonging to `owner` -- by default the session
        of the browser whose page is opening it.
        """
        if owner is None:
            owner = _calling_session()
        with self._lock:
            self._forget_the_stale()
            run = Run(uuid.uuid4().hex, joint_id, inspection_id, list(wanted),
                      owner=owner)
            self._runs[run.token] = run
            return run

    def get(self, token: str) -> Optional[Run]:
        with self._lock:
            return self._runs.get(str(token or ''))

    def close(self, token: str) -> None:
        with self._lock:
            self._runs.pop(str(token or ''), None)

    def _forget_the_stale(self) -> None:
        old = time.time() - KEEP_SECONDS
        for token in [t for t, r in self._runs.items() if r.opened < old]:
            logger.info('Dropping a filing run nobody finished')
            self._runs.pop(token, None)
        if len(self._runs) >= MOST_RUNS:
            oldest = min(self._runs, key=lambda t: self._runs[t].opened)
            self._runs.pop(oldest, None)

    @property
    def count(self) -> int:
        with self._lock:
            return len(self._runs)


def _calling_session() -> str:
    """
    The session id of the browser being answered, or '' outside a request.

    Read here rather than passed in, so every run is owned without each
    caller having to remember to say so.
    """
    try:
        return session.current().id
    except Exception:                                         # noqa: BLE001
        return ''


#: One per process. These are in flight rather than stored, so they do not
#: want the persistence everything else on this page has.
carrier = Carrier()
