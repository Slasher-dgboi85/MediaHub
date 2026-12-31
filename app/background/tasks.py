"""Background task service foundation (Version 1.0-G).

Future modules (downloads, playback, reading, Smart Preload) register their
work here.  The service keeps a small, thread-safe record of each task and
reports changes with Qt signals.  It never starts work itself and never
creates tasks on its own: when nothing is registered, the service is idle.

The service is a :class:`QObject`.  Its methods may be called from a worker
thread; all state changes are protected by a lock and all signals are emitted
without the lock held.  A receiver that lives in the GUI thread gets the
signals through the Qt event queue, so GUI updates happen on the GUI thread.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, replace
from enum import Enum

from PySide6.QtCore import QObject, Signal

from app.core.errors import BackgroundError


class TaskStatus(str, Enum):
    """State of one background task."""

    PENDING = "pending"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"

    @property
    def is_active(self) -> bool:
        """``True`` while the task is still unfinished work."""
        return self in (TaskStatus.PENDING, TaskStatus.RUNNING, TaskStatus.PAUSED)


ACTIVE_STATUSES: frozenset[TaskStatus] = frozenset(
    {TaskStatus.PENDING, TaskStatus.RUNNING, TaskStatus.PAUSED}
)
"""Task states that count as active background work."""


@dataclass(frozen=True)
class BackgroundTask:
    """Immutable snapshot of one registered background task."""

    task_id: str
    name: str
    category: str = "general"
    status: TaskStatus = TaskStatus.RUNNING
    message: str = ""
    progress: float | None = None
    pausable: bool = False


class BackgroundTaskService(QObject):
    """Thread-safe registry of background tasks with Qt signals.

    Signals
    -------
    task_registered(str)
        A task identifier was added.
    task_unregistered(str)
        A task identifier was removed.
    task_started(str)
        A registered task started (emitted together with ``task_registered``
        for a task registered directly as running).
    task_status_changed(str, str)
        A task identifier and its new status value changed.
    task_completed(str, str)
        A task identifier and its name completed.
    task_failed(str, str)
        A task identifier and its error message failed.
    tasks_changed()
        Any change happened.  Menus and tray icons listen to this signal.
    status_changed(str)
        The summary status text changed.
    """

    task_registered = Signal(str)
    task_unregistered = Signal(str)
    task_started = Signal(str)
    task_status_changed = Signal(str, str)
    task_completed = Signal(str, str)
    task_failed = Signal(str, str)
    tasks_changed = Signal()
    status_changed = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._lock = threading.RLock()
        self._tasks: dict[str, BackgroundTask] = {}
        self._last_outcome: str | None = None
        self._last_outcome_name: str = ""
        self._last_error: str = ""
        self._last_status_text: str = "No background tasks running."
        self._shut_down = False

    # -- Queries ----------------------------------------------------------

    @property
    def is_shut_down(self) -> bool:
        """``True`` after :meth:`shutdown` was called."""
        with self._lock:
            return self._shut_down

    @property
    def tasks(self) -> tuple[BackgroundTask, ...]:
        """All registered task snapshots, in registration order."""
        with self._lock:
            return tuple(self._tasks.values())

    def get_task(self, task_id: str) -> BackgroundTask | None:
        """Return the snapshot for ``task_id``, or ``None``."""
        with self._lock:
            return self._tasks.get(task_id)

    def active_tasks(self) -> tuple[BackgroundTask, ...]:
        """Return all unfinished tasks (pending, running or paused)."""
        with self._lock:
            return tuple(task for task in self._tasks.values() if task.status.is_active)

    @property
    def active_count(self) -> int:
        """Number of unfinished tasks."""
        with self._lock:
            return sum(1 for task in self._tasks.values() if task.status.is_active)

    @property
    def has_active_work(self) -> bool:
        """``True`` when at least one task is pending, running or paused."""
        with self._lock:
            return any(task.status.is_active for task in self._tasks.values())

    @property
    def is_idle(self) -> bool:
        """``True`` when no active background work exists."""
        return not self.has_active_work

    def pausable_tasks(self) -> tuple[BackgroundTask, ...]:
        """Return running tasks that support pausing."""
        with self._lock:
            return tuple(
                task
                for task in self._tasks.values()
                if task.pausable and task.status in (TaskStatus.RUNNING, TaskStatus.PENDING)
            )

    def paused_tasks(self) -> tuple[BackgroundTask, ...]:
        """Return tasks that are paused and can be resumed."""
        with self._lock:
            return tuple(task for task in self._tasks.values() if task.status == TaskStatus.PAUSED)

    def resumable_tasks(self) -> tuple[BackgroundTask, ...]:
        """Alias of :meth:`paused_tasks` for the tray menu."""
        return self.paused_tasks()

    @property
    def can_pause(self) -> bool:
        """``True`` when at least one task can be paused now."""
        return bool(self.pausable_tasks())

    @property
    def can_resume(self) -> bool:
        """``True`` when at least one task is paused and can be resumed."""
        return bool(self.paused_tasks())

    def status_text(self) -> str:
        """Return the summary status, generated from the real task state."""
        with self._lock:
            return self._status_text_locked()

    def _status_text_locked(self) -> str:
        running = sum(
            1
            for task in self._tasks.values()
            if task.status in (TaskStatus.PENDING, TaskStatus.RUNNING)
        )
        paused = sum(1 for task in self._tasks.values() if task.status == TaskStatus.PAUSED)
        if running and paused:
            run_label = "background task" if running == 1 else "background tasks"
            pause_label = "task" if paused == 1 else "tasks"
            return f"{running} {run_label} running and {paused} {pause_label} paused."
        if running:
            if running == 1:
                return "1 background task running."
            return f"{running} background tasks running."
        if paused:
            return "Background tasks paused."
        if self._last_outcome == "failed":
            if self._last_outcome_name:
                return f"Background task failed: {self._last_outcome_name}."
            return "Background task failed."
        if self._last_outcome == "completed":
            return "Last background task completed."
        return "No background tasks running."

    # -- Mutations --------------------------------------------------------

    def register_task(
        self,
        task_id: str,
        name: str,
        category: str = "general",
        *,
        pausable: bool = False,
        status: TaskStatus = TaskStatus.RUNNING,
        message: str = "",
    ) -> BackgroundTask:
        """Register a task and return its snapshot.

        The default status is ``RUNNING`` so a worker can register itself when
        it starts.  Raises :class:`BackgroundError` for an empty identifier,
        an empty name or a duplicate identifier.
        """
        task_id = (task_id or "").strip()
        name = (name or "").strip()
        category = (category or "general").strip() or "general"
        if not task_id:
            raise BackgroundError("A background task needs an identifier.")
        if not name:
            raise BackgroundError("A background task needs a name.")
        if not isinstance(status, TaskStatus):
            status = TaskStatus(status)
        task = BackgroundTask(
            task_id=task_id,
            name=name,
            category=category,
            status=status,
            message=message,
            pausable=bool(pausable),
        )
        with self._lock:
            if self._shut_down:
                raise BackgroundError("The background task service is shut down.")
            if task_id in self._tasks:
                raise BackgroundError(f"Background task '{task_id}' is already registered.")
            self._tasks[task_id] = task
            self._last_outcome = None
            self._last_outcome_name = ""
            self._last_error = ""
            notifications = self._collect_notifications_locked(
                task_registered=task_id,
                task_started=task_id if status.is_active else None,
            )
        self._emit(notifications)
        return task

    def unregister_task(self, task_id: str) -> bool:
        """Remove a task.  Returns ``True`` when the task existed."""
        with self._lock:
            if task_id not in self._tasks:
                return False
            del self._tasks[task_id]
            notifications = self._collect_notifications_locked(task_unregistered=task_id)
        self._emit(notifications)
        return True

    def set_status(
        self,
        task_id: str,
        status: TaskStatus,
        *,
        message: str | None = None,
        progress: float | None = None,
    ) -> BackgroundTask:
        """Change the status of ``task_id`` and return the new snapshot.

        Raises :class:`BackgroundError` when the task is not registered.
        """
        if not isinstance(status, TaskStatus):
            status = TaskStatus(status)
        with self._lock:
            task = self._require_task_locked(task_id)
            changes: dict[str, object] = {"status": status}
            if message is not None:
                changes["message"] = message
            if progress is not None:
                changes["progress"] = max(0.0, min(1.0, float(progress)))
            updated = replace(task, **changes)
            self._tasks[task_id] = updated
            completed = None
            failed = None
            if status == TaskStatus.COMPLETED:
                self._last_outcome = "completed"
                self._last_outcome_name = updated.name
                self._last_error = ""
                completed = (updated.task_id, updated.name)
            elif status == TaskStatus.FAILED:
                self._last_outcome = "failed"
                self._last_outcome_name = updated.name
                self._last_error = updated.message or "Background task failed."
                failed = (updated.task_id, updated.message or "Background task failed.")
            notifications = self._collect_notifications_locked(
                task_status_changed=(updated.task_id, status.value),
                task_completed=completed,
                task_failed=failed,
            )
        self._emit(notifications)
        return updated

    def complete_task(self, task_id: str, message: str = "") -> BackgroundTask:
        """Mark a task as completed."""
        return self.set_status(task_id, TaskStatus.COMPLETED, message=message or None, progress=1.0)

    def fail_task(self, task_id: str, error: str = "") -> BackgroundTask:
        """Mark a task as failed with a readable error message."""
        return self.set_status(task_id, TaskStatus.FAILED, message=error or "Background task failed.")

    def pause_task(self, task_id: str) -> BackgroundTask:
        """Pause one task that supports pausing.

        Raises :class:`BackgroundError` when the task cannot be paused.
        """
        with self._lock:
            task = self._require_task_locked(task_id)
            if not task.pausable:
                raise BackgroundError(f"Background task '{task_id}' cannot be paused.")
            if task.status not in (TaskStatus.RUNNING, TaskStatus.PENDING):
                raise BackgroundError(
                    f"Background task '{task_id}' is not running and cannot be paused."
                )
        return self.set_status(task_id, TaskStatus.PAUSED)

    def resume_task(self, task_id: str) -> BackgroundTask:
        """Resume one paused task.

        Raises :class:`BackgroundError` when the task is not paused.
        """
        with self._lock:
            task = self._require_task_locked(task_id)
            if task.status != TaskStatus.PAUSED:
                raise BackgroundError(f"Background task '{task_id}' is not paused.")
        return self.set_status(task_id, TaskStatus.RUNNING)

    def pause_all(self) -> int:
        """Pause every pausable running task.  Returns the number paused."""
        paused: list[BackgroundTask] = []
        with self._lock:
            for task_id, task in list(self._tasks.items()):
                if task.pausable and task.status in (TaskStatus.RUNNING, TaskStatus.PENDING):
                    updated = replace(task, status=TaskStatus.PAUSED)
                    self._tasks[task_id] = updated
                    paused.append(updated)
            notifications = self._collect_notifications_locked(
                extra_status=[(task.task_id, TaskStatus.PAUSED.value) for task in paused]
            )
        if paused:
            self._emit(notifications)
        return len(paused)

    def resume_all(self) -> int:
        """Resume every paused task.  Returns the number resumed."""
        resumed: list[BackgroundTask] = []
        with self._lock:
            for task_id, task in list(self._tasks.items()):
                if task.status == TaskStatus.PAUSED:
                    updated = replace(task, status=TaskStatus.RUNNING)
                    self._tasks[task_id] = updated
                    resumed.append(updated)
            notifications = self._collect_notifications_locked(
                extra_status=[(task.task_id, TaskStatus.RUNNING.value) for task in resumed]
            )
        if resumed:
            self._emit(notifications)
        return len(resumed)

    def shutdown(self) -> None:
        """Stop the service and remove all registered tasks.

        Safe to call more than once. The service owns no worker threads;
        worker modules are responsible for stopping their own work before
        application shutdown.
        """
        with self._lock:
            if self._shut_down:
                return
            removed = list(self._tasks)
            self._tasks.clear()
            self._shut_down = True
            self._last_outcome = None
            self._last_outcome_name = ""
            self._last_error = ""
            notifications = self._collect_notifications_locked(unregistered=removed)
        self._emit(notifications)


    # -- Internal helpers -------------------------------------------------

    def _require_task_locked(self, task_id: str) -> BackgroundTask:
        try:
            return self._tasks[task_id]
        except KeyError as exc:
            raise BackgroundError(f"Unknown background task '{task_id}'.") from exc

    def _collect_notifications_locked(
        self,
        *,
        task_registered: str | None = None,
        task_started: str | None = None,
        task_unregistered: str | None = None,
        unregistered: list[str] | None = None,
        task_status_changed: tuple[str, str] | None = None,
        extra_status: list[tuple[str, str]] | None = None,
        task_completed: tuple[str, str] | None = None,
        task_failed: tuple[str, str] | None = None,
    ) -> dict[str, object]:
        """Collect signal data while the lock is held; emit it later."""
        summary = self._status_text_locked()
        summary_changed = summary != self._last_status_text
        self._last_status_text = summary
        return {
            "registered": task_registered,
            "started": task_started,
            "unregistered": task_unregistered,
            "unregistered_many": unregistered or [],
            "status_changed": task_status_changed,
            "extra_status": extra_status or [],
            "completed": task_completed,
            "failed": task_failed,
            "statuses": extra_status or [],
            "summary": summary if summary_changed else None,
        }

    def _emit(self, notifications: dict[str, object]) -> None:
        """Emit the collected signals without holding the lock."""
        registered = notifications.get("registered")
        if registered is not None:
            self.task_registered.emit(str(registered))
        started = notifications.get("started")
        if started is not None:
            self.task_started.emit(str(started))
        unregistered = notifications.get("unregistered")
        if unregistered is not None:
            self.task_unregistered.emit(str(unregistered))
        for task_id in notifications.get("unregistered_many", []):
            self.task_unregistered.emit(str(task_id))
        status_changed = notifications.get("status_changed")
        if status_changed is not None:
            task_id, value = status_changed  # type: ignore[misc]
            self.task_status_changed.emit(str(task_id), str(value))
        for task_id, value in notifications.get("extra_status", []):
            self.task_status_changed.emit(str(task_id), str(value))
        completed = notifications.get("completed")
        if completed is not None:
            task_id, name = completed  # type: ignore[misc]
            self.task_completed.emit(str(task_id), str(name))
        failed = notifications.get("failed")
        if failed is not None:
            task_id = failed[0]  # type: ignore[index]
            message = failed[1]  # type: ignore[index]
            self.task_failed.emit(str(task_id), str(message))
        self.tasks_changed.emit()
        summary = notifications.get("summary")
        if summary is not None:
            self.status_changed.emit(str(summary))


__all__ = ["ACTIVE_STATUSES", "BackgroundTask", "BackgroundTaskService", "TaskStatus"]
