"""
Getting the bytes of a dropped file from the browser to the server.

The module reads filenames. That is its whole economy: a campaign of three
and a half thousand files costs three and a half thousand strings, and the
folder on somebody's disk is never touched. Filing to Merit is the one thing
that needs the files themselves, and the Merit session lives on this server,
not in the browser, so the bytes have to come across.

They come across for the joints being filed and no others. Filing one joint
is eight files and perhaps twenty megabytes; the campaign it came from is a
gigabyte and a half, and nothing here would survive being asked to hold that.

What is held is held briefly and by one browser: a batch is opened for a
named set of paths, the browser posts them, the batch is read once and
dropped. A batch that is never finished is dropped by the next one that
needs the room, so an abandoned tab cannot leave a gigabyte behind.
"""

import threading
import time
import uuid
from typing import Dict, List, Optional

from core.logger import logger

#: The most one batch may hold. A joint's files are a few tens of megabytes;
#: anything approaching this is a sign somebody is filing far more at once
#: than they meant to, and it should stop rather than fill the machine.
MOST_BYTES = 512 * 1024 * 1024

#: How long a batch may sit unfinished before its room is taken.
KEEP_SECONDS = 15 * 60


class Batch:
    """One filing run's files, on their way through."""

    def __init__(self, token: str, wanted: List[str]):
        self.token = token
        self.wanted = list(wanted)
        self.held: Dict[str, bytes] = {}
        self.opened = time.time()
        self.total = 0

    @property
    def missing(self) -> List[str]:
        return [p for p in self.wanted if p not in self.held]

    @property
    def done(self) -> bool:
        return not self.missing

    def take(self, path: str, blob: bytes) -> bool:
        """
        Keep one file, if it is one that was asked for.

        Only the paths the batch was opened for. The route is reachable by
        anything the signed-in browser can be made to do, and a batch that
        accepted whatever it was sent would be a way to fill this machine's
        memory from a page.
        """
        if path not in self.wanted:
            logger.warning(f"A file nobody asked for was offered: {path}")
            return False
        if self.total + len(blob) > MOST_BYTES:
            logger.error("Filing batch is over the size it is allowed")
            return False
        if path not in self.held:
            self.total += len(blob)
        self.held[path] = blob
        return True


class Carrier:
    """
    Every batch on its way through, for every browser.

    Keyed by a token rather than by session, so a token that leaks tells
    somebody nothing about who opened it, and so a stale page cannot post
    into a run somebody else started.
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._batches: Dict[str, Batch] = {}

    def open(self, wanted: List[str]) -> Batch:
        with self._lock:
            self._forget_the_stale()
            batch = Batch(uuid.uuid4().hex, list(wanted))
            self._batches[batch.token] = batch
            return batch

    def get(self, token: str) -> Optional[Batch]:
        with self._lock:
            return self._batches.get(str(token or ''))

    def close(self, token: str) -> None:
        """Drop a batch and the bytes it held, done with or not."""
        with self._lock:
            self._batches.pop(str(token or ''), None)

    def _forget_the_stale(self) -> None:
        old = time.time() - KEEP_SECONDS
        for token in [t for t, b in self._batches.items() if b.opened < old]:
            logger.info("Dropping an unfinished filing batch")
            self._batches.pop(token, None)

    @property
    def holding(self) -> int:
        with self._lock:
            return sum(b.total for b in self._batches.values())


#: One per process. The bytes are in flight, not stored, so they do not want
#: the persistence everything else on this page has.
carrier = Carrier()
