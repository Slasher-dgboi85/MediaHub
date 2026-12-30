"""Logging configuration for MediaHub.

``configure_logging`` sets up the root logger with two handlers:

* a rotating file handler (:class:`logging.handlers.RotatingFileHandler`) that
  writes to the user's log folder;
* an optional console handler that writes to standard error.

Calling the function again replaces the handlers that it added before, so
log lines are never written twice.  Handlers added by other code (for example a
test runner) are left alone.
"""

from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
LOG_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

VALID_LEVELS: tuple[str, ...] = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")
"""Log level names accepted by :func:`resolve_log_level`."""

DEFAULT_MAX_BYTES = 1_048_576
DEFAULT_BACKUP_COUNT = 3

_HANDLER_MARK = "_mediahub_handler"
"""Attribute set on every handler that this module adds to the root logger."""


def resolve_log_level(level: str) -> int:
    """Return the numeric logging level for ``level``.

    Unknown names fall back to ``logging.INFO`` and write a warning.
    """
    name = str(level).strip().upper()
    if name in VALID_LEVELS:
        return getattr(logging, name)
    get_logger(__name__).warning("Unknown log level %r. INFO is used instead.", level)
    return logging.INFO


def get_logger(name: str) -> logging.Logger:
    """Return the logger with the given name (a thin wrapper for readability)."""
    return logging.getLogger(name)


def configure_logging(
    log_file: Path | str,
    *,
    level: str = "INFO",
    max_bytes: int = DEFAULT_MAX_BYTES,
    backup_count: int = DEFAULT_BACKUP_COUNT,
    console: bool = True,
) -> Path:
    """Start logging to ``log_file`` and (optionally) to standard error.

    Parameters
    ----------
    log_file:
        Path of the log file.  Its folder is created when it does not exist.
    level:
        Log level name, for example ``"INFO"`` or ``"DEBUG"``.
    max_bytes:
        Maximum size of one log file before it is rotated.
    backup_count:
        Number of old rotated log files to keep.  ``0`` keeps none.
    console:
        Also write log lines to standard error.  Tests can turn this off.

    Returns
    -------
    Path
        The resolved path of the log file.
    """
    resolved = Path(log_file).expanduser().resolve()
    resolved.parent.mkdir(parents=True, exist_ok=True)

    numeric_level = resolve_log_level(level)
    formatter = logging.Formatter(LOG_FORMAT, datefmt=LOG_DATE_FORMAT)
    root = logging.getLogger()

    # Remove handlers from an earlier call so lines are not duplicated.
    for handler in list(root.handlers):
        if getattr(handler, _HANDLER_MARK, False):
            root.removeHandler(handler)
            handler.close()

    file_handler = RotatingFileHandler(
        resolved,
        maxBytes=max(0, int(max_bytes)),
        backupCount=max(0, int(backup_count)),
        encoding="utf-8",
    )
    file_handler.setLevel(numeric_level)
    file_handler.setFormatter(formatter)
    setattr(file_handler, _HANDLER_MARK, True)
    root.addHandler(file_handler)

    if console:
        console_handler = logging.StreamHandler(stream=sys.stderr)
        console_handler.setLevel(numeric_level)
        console_handler.setFormatter(formatter)
        setattr(console_handler, _HANDLER_MARK, True)
        root.addHandler(console_handler)

    root.setLevel(numeric_level)
    return resolved
