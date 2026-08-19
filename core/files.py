"""
Filesystem helpers shared by the report generators.
"""

import os
from pathlib import Path

from core.logger import logger


def reserve_unique_path(directory: Path, filename: str) -> Path:
    """
    Claim an unused path in `directory` for `filename`, creating it empty.

    The name is claimed with O_CREAT|O_EXCL, so two jobs finishing at the same
    moment cannot both be handed it -- the loser gets the next suffix. The
    caller then writes over the reserved (empty) file.

    Why not just a timestamp: report names were built from a minute-resolution
    timestamp, so two people generating the same site within the same minute
    produced the same path and one silently overwrote the other. Adding seconds
    narrows the window without closing it, and the PermissionError fallback used
    previously only fires on Windows, where an open file is locked. On Linux --
    where this now runs -- the second save would simply clobber the first with
    no error at all.
    """
    directory.mkdir(parents=True, exist_ok=True)
    stem = Path(filename).stem
    suffix = Path(filename).suffix or '.xlsx'

    attempt = 0
    while True:
        candidate = directory / (f"{stem}{suffix}" if attempt == 0
                                 else f"{stem}_{attempt}{suffix}")
        try:
            fd = os.open(candidate, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            attempt += 1
            if attempt > 1000:  # pathological; do not spin forever
                raise
            continue
        os.close(fd)
        if attempt:
            logger.info(f"Output name taken, using {candidate.name}")
        return candidate
