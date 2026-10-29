"""
Logging configuration for the application
"""

import hashlib
import logging
import sys
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path

#: Where the log files go.
LOG_DIR = Path(__file__).resolve().parent.parent / "outputs" / "logs"

#: Days of log kept. Housekeeping leaves outputs/logs alone, because deleting
#: the record of what happened is not tidying up, so this is the only thing
#: that ever removes a log: one file a day, and the oldest goes when a
#: fifteenth would be written.
LOG_DAYS_KEPT = 14


def _dated(default_name: str) -> str:
    """
    riser_suite.log.2026-10-28 as riser_suite_2026-10-28.log.

    The handler names a rolled file by putting the date after the extension,
    which leaves a file nothing on Windows will open with a double click. The
    date still appears exactly as the handler wrote it, which is what it looks
    for when it decides which old files to delete.
    """
    path = Path(default_name)
    stem, _, date = path.name.rpartition('.')
    base = Path(stem)
    return str(path.with_name(f"{base.stem}_{date}{base.suffix}"))


def file_handler(log_dir: Path = LOG_DIR) -> TimedRotatingFileHandler:
    """
    Today's log file, rolled over at midnight and kept for LOG_DAYS_KEPT days.

    It was a plain file named for the day the process started, so a server up
    for a month wrote a month into one file, and nothing ever removed any of
    them.
    """
    log_dir.mkdir(parents=True, exist_ok=True)
    # UTF-8 whatever the machine's locale is: the file is read later, by
    # somebody looking for what happened, and it should hold what was said.
    handler = TimedRotatingFileHandler(
        log_dir / "riser_suite.log", when='midnight',
        backupCount=LOG_DAYS_KEPT, encoding='utf-8', delay=True)
    handler.namer = _dated
    return handler


def who(email) -> str:
    """
    Somebody's address as the log may hold it: a short hash and the domain.

    The log is a file on disk that lives for two weeks and is read by whoever
    is looking into a problem; it is not somewhere for a list of everyone who
    signed in. The hash is enough to tell one person's lines from another's,
    and to find a given person's if their address is known.
    """
    text = str(email or '').strip().lower()
    if not text:
        return '(no address)'
    digest = hashlib.sha256(text.encode('utf-8')).hexdigest()[:8]
    domain = text.rpartition('@')[2] if '@' in text else '?'
    return f"user {digest} at {domain}"


def setup_logger(name: str = "RiserSuite", level: int = logging.INFO) -> logging.Logger:
    """
    Setup application logger with console and file handlers

    Args:
        name: Logger name
        level: Logging level

    Returns:
        Configured logger instance
    """
    logger = logging.getLogger(name)
    logger.setLevel(level)

    # Avoid duplicate handlers
    if logger.handlers:
        return logger

    # Create formatters
    console_formatter = logging.Formatter(
        '%(levelname)s - %(message)s'
    )

    file_formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )

    # Console handler.
    #
    # The console is whatever the machine's is -- cp1252 on Windows -- and a
    # log line carrying a character it cannot draw used to raise inside
    # logging itself, mid-run, from a worker thread. What was being logged
    # was one asset's change, with an arrow in it. Unmappable characters are
    # replaced now, so a log line can never be the thing that fails.
    try:
        sys.stdout.reconfigure(errors='replace')
    except (AttributeError, ValueError):        # not a reconfigurable stream
        pass
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(level)
    console_handler.setFormatter(console_formatter)
    logger.addHandler(console_handler)

    # File handler
    handler = file_handler()
    handler.setLevel(level)
    handler.setFormatter(file_formatter)
    logger.addHandler(handler)

    return logger


# Default logger instance
logger = setup_logger()
