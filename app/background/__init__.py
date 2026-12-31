"""Background services package.

Version 1.0-G adds the background task service foundation
(:mod:`app.background.tasks`): task registration, status changes, pause and
resume, and Qt signals for the system tray and future modules.  The actual
download, playback, reading and Smart Preload workers arrive in later stages.
"""

from __future__ import annotations

from app.background.tasks import (
    ACTIVE_STATUSES,
    BackgroundTask,
    BackgroundTaskService,
    TaskStatus,
)

__all__ = [
    "ACTIVE_STATUSES",
    "BackgroundTask",
    "BackgroundTaskService",
    "TaskStatus",
]
