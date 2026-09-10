"""
Logging configuration for the application
"""

import logging
import sys
from pathlib import Path
from datetime import datetime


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
    log_dir = Path(__file__).resolve().parent.parent / "outputs" / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    
    log_file = log_dir / f"riser_suite_{datetime.now().strftime('%Y%m%d')}.log"
    # UTF-8 whatever the machine's locale is: the file is read later, by
    # somebody looking for what happened, and it should hold what was said.
    file_handler = logging.FileHandler(log_file, encoding='utf-8')
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(file_formatter)
    logger.addHandler(file_handler)
    
    return logger


# Default logger instance
logger = setup_logger()
