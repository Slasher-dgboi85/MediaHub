"""Central error types and the global exception handler for MediaHub.

Every module raises a subclass of :class:`MediaHubError` for errors that the
application should handle itself (for example a broken settings file).  Errors
from other libraries (``OSError``, ``json.JSONDecodeError``, ...) are caught at
the module boundary and either converted to a :class:`MediaHubError` or logged.

``install_excepthook`` sends uncaught exceptions to the application log.  It is
registered once by ``main.py`` after the logging system is ready.
"""

from __future__ import annotations

import sys
import traceback
from types import TracebackType
from typing import Any, Callable


class MediaHubError(Exception):
    """Base class for all errors that MediaHub raises on purpose.

    Parameters
    ----------
    message:
        Short, user-readable description of the problem.
    details:
        Optional technical detail (a bad value, a path, an OS error message).
    """

    def __init__(self, message: str, *, details: str | None = None) -> None:
        self.message = message
        self.details = details
        super().__init__(message)

    def __str__(self) -> str:
        if self.details:
            return f"{self.message} ({self.details})"
        return self.message


class ConfigurationError(MediaHubError):
    """A settings or defaults file is missing, unreadable or invalid."""


class ThemeError(MediaHubError):
    """A theme file or colour value is invalid.  Used from Version 1.0-C."""


class DatabaseError(MediaHubError):
    """A database operation failed.  Used from Version 1.0-B."""


class DuplicateRecordError(DatabaseError):
    """A database rule against duplicates would be broken (Version 1.0-B).

    Raised when a unique value or unique combination already exists, for
    example a second library entry for the same title.
    """


class SourceError(MediaHubError):
    """A content source failed or is not supported.  Used from Version 1.2."""

    def __init__(self, message: str, *, source_id: str | None = None, details: str | None = None) -> None:
        self.source_id = source_id
        super().__init__(message, details=details)


class MediaError(MediaHubError):
    """Playback or reading failed.  Used from Version 1.4."""


class TTSError(MediaHubError):
    """Text-to-speech narration failed.  Used from Version 1.7."""


class BackgroundError(MediaHubError):
    """A background task or tray operation failed.  Used from Version 1.8."""


ExcHook = Callable[[type[BaseException], BaseException, TracebackType | None], Any]


def install_excepthook(logger: Any) -> ExcHook:
    """Send uncaught exceptions to ``logger`` and then to the previous hook.

    ``Ctrl+C`` (``KeyboardInterrupt``) is not logged as an error.  The returned
    function can be used to restore the previous hook in tests.
    """
    previous_hook: ExcHook = sys.excepthook

    def _handle(exc_type: type[BaseException], exc_value: BaseException, exc_tb: TracebackType | None) -> None:
        if issubclass(exc_type, KeyboardInterrupt):
            previous_hook(exc_type, exc_value, exc_tb)
            return
        formatted = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        logger.critical("Uncaught exception:\n%s", formatted.rstrip())
        previous_hook(exc_type, exc_value, exc_tb)

    sys.excepthook = _handle
    return previous_hook
