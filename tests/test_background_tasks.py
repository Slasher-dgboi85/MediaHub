"""Tests of the background task service foundation (Version 1.0-G)."""

from __future__ import annotations

import threading
from typing import Any

import pytest

from app.background import BackgroundTask, BackgroundTaskService, TaskStatus
from app.core.errors import BackgroundError


def _service_with(qapp: Any) -> BackgroundTaskService:
    return BackgroundTaskService()


# -- Idle state --------------------------------------------------------------


def test_new_service_is_idle(qapp: Any) -> None:
    service = _service_with(qapp)
    assert service.tasks == ()
    assert service.active_tasks() == ()
    assert service.active_count == 0
    assert service.has_active_work is False
    assert service.is_idle is True
    assert service.can_pause is False
    assert service.can_resume is False
    assert service.pausable_tasks() == ()
    assert service.paused_tasks() == ()
    assert service.status_text() == "No background tasks running."


# -- Registration and removal ------------------------------------------------


def test_register_task_reports_running_work(qapp: Any) -> None:
    service = _service_with(qapp)
    task = service.register_task("download-1", "Download Episode 1", "download", pausable=True)
    assert isinstance(task, BackgroundTask)
    assert task.task_id == "download-1"
    assert task.name == "Download Episode 1"
    assert task.category == "download"
    assert task.status == TaskStatus.RUNNING
    assert task.pausable is True
    assert service.has_active_work is True
    assert service.is_idle is False
    assert service.active_count == 1
    assert service.active_tasks() == (task,)
    assert service.get_task("download-1") == task
    assert service.status_text() == "1 background task running."


def test_register_multiple_tasks_counts_them(qapp: Any) -> None:
    service = _service_with(qapp)
    service.register_task("a", "Task A")
    service.register_task("b", "Task B", "reading")
    assert service.active_count == 2
    assert service.status_text() == "2 background tasks running."
    assert [task.task_id for task in service.tasks] == ["a", "b"]


def test_register_rejects_bad_input_and_duplicates(qapp: Any) -> None:
    service = _service_with(qapp)
    with pytest.raises(BackgroundError, match="identifier"):
        service.register_task("  ", "Task")
    with pytest.raises(BackgroundError, match="name"):
        service.register_task("x", "  ")
    service.register_task("x", "Task")
    with pytest.raises(BackgroundError, match="already registered"):
        service.register_task("x", "Another task")


def test_register_emits_start_and_change_signals(qapp: Any) -> None:
    service = _service_with(qapp)
    seen: list[tuple[str, Any]] = []
    service.task_registered.connect(lambda task_id: seen.append(("registered", task_id)))
    service.task_started.connect(lambda task_id: seen.append(("started", task_id)))
    service.tasks_changed.connect(lambda: seen.append(("changed", None)))
    service.status_changed.connect(lambda text: seen.append(("status", text)))

    service.register_task("job", "Job")

    assert ("registered", "job") in seen
    assert ("started", "job") in seen
    assert ("changed", None) in seen
    assert ("status", "1 background task running.") in seen


def test_unregister_removes_task(qapp: Any) -> None:
    service = _service_with(qapp)
    removed: list[str] = []
    service.task_unregistered.connect(removed.append)
    service.register_task("job", "Job")
    assert service.unregister_task("job") is True
    assert service.unregister_task("job") is False
    assert service.tasks == ()
    assert removed == ["job"]
    assert service.has_active_work is False
    assert service.status_text() == "No background tasks running."


def test_snapshot_cannot_change_the_service(qapp: Any) -> None:
    service = _service_with(qapp)
    task = service.register_task("job", "Job")
    with pytest.raises(Exception):
        task.status = TaskStatus.PAUSED  # type: ignore[misc]
    assert service.get_task("job").status == TaskStatus.RUNNING


# -- Status changes, completion and failure ---------------------------------


def test_complete_task_reports_last_completion(qapp: Any) -> None:
    service = _service_with(qapp)
    service.register_task("job", "Job")
    completed: list[tuple[str, str]] = []
    service.task_completed.connect(lambda task_id, name: completed.append((task_id, name)))

    result = service.complete_task("job", "Saved the file")

    assert result.status == TaskStatus.COMPLETED
    assert result.message == "Saved the file"
    assert result.progress == 1.0
    assert service.has_active_work is False
    assert service.active_tasks() == ()
    assert service.status_text() == "Last background task completed."
    assert completed == [("job", "Job")]


def test_failed_task_reports_failure_and_message(qapp: Any) -> None:
    service = _service_with(qapp)
    service.register_task("job", "Download")
    failed: list[tuple[str, str]] = []
    service.task_failed.connect(lambda task_id, message: failed.append((task_id, message)))

    result = service.fail_task("job", "Network error")

    assert result.status == TaskStatus.FAILED
    assert result.message == "Network error"
    assert service.has_active_work is False
    assert service.status_text() == "Background task failed: Download."
    assert failed == [("job", "Network error")]


def test_failed_task_without_message_uses_a_default(qapp: Any) -> None:
    service = _service_with(qapp)
    service.register_task("job", "Download")
    result = service.fail_task("job")
    assert result.message == "Background task failed."
    assert "failed" in service.status_text().lower()


def test_set_status_rejects_unknown_task(qapp: Any) -> None:
    service = _service_with(qapp)
    with pytest.raises(BackgroundError, match="Unknown background task"):
        service.set_status("missing", TaskStatus.RUNNING)
    with pytest.raises(BackgroundError, match="Unknown background task"):
        service.pause_task("missing")
    with pytest.raises(BackgroundError, match="Unknown background task"):
        service.resume_task("missing")


def test_status_change_signal_carries_status_value(qapp: Any) -> None:
    service = _service_with(qapp)
    changes: list[tuple[str, str]] = []
    service.task_status_changed.connect(lambda task_id, value: changes.append((task_id, value)))
    service.register_task("job", "Job")
    service.set_status("job", TaskStatus.PENDING, message="Waiting", progress=0.25)
    assert changes == [("job", "pending")]
    task = service.get_task("job")
    assert task.message == "Waiting"
    assert task.progress == 0.25


def test_progress_is_clamped(qapp: Any) -> None:
    service = _service_with(qapp)
    service.register_task("job", "Job")
    assert service.set_status("job", TaskStatus.RUNNING, progress=5.0).progress == 1.0
    assert service.set_status("job", TaskStatus.RUNNING, progress=-2.0).progress == 0.0


# -- Pause and resume ---------------------------------------------------------


def test_pause_and_resume_one_task(qapp: Any) -> None:
    service = _service_with(qapp)
    service.register_task("job", "Job", pausable=True)
    assert service.can_pause is True
    assert service.can_resume is False

    paused = service.pause_task("job")

    assert paused.status == TaskStatus.PAUSED
    assert service.has_active_work is True  # paused work is still active work
    assert service.status_text() == "Background tasks paused."
    assert service.paused_tasks() == (paused,)
    assert service.resumable_tasks() == (paused,)
    assert service.can_pause is False
    assert service.can_resume is True

    resumed = service.resume_task("job")

    assert resumed.status == TaskStatus.RUNNING
    assert service.status_text() == "1 background task running."
    assert service.can_pause is True
    assert service.can_resume is False


def test_pause_requires_a_pausable_running_task(qapp: Any) -> None:
    service = _service_with(qapp)
    service.register_task("fixed", "Fixed task", pausable=False)
    with pytest.raises(BackgroundError, match="cannot be paused"):
        service.pause_task("fixed")
    service.register_task("job", "Job", pausable=True)
    service.complete_task("job")
    with pytest.raises(BackgroundError, match="cannot be paused"):
        service.pause_task("job")


def test_resume_requires_a_paused_task(qapp: Any) -> None:
    service = _service_with(qapp)
    service.register_task("job", "Job", pausable=True)
    with pytest.raises(BackgroundError, match="not paused"):
        service.resume_task("job")


def test_pause_all_and_resume_all(qapp: Any) -> None:
    service = _service_with(qapp)
    changes: list[tuple[str, str]] = []
    service.task_status_changed.connect(lambda task_id, value: changes.append((task_id, value)))
    service.register_task("a", "A", pausable=True)
    service.register_task("b", "B", pausable=True)
    service.register_task("c", "C", pausable=False)

    assert service.pause_all() == 2
    assert service.can_pause is False
    assert service.can_resume is True
    assert sorted(task.task_id for task in service.paused_tasks()) == ["a", "b"]
    assert service.get_task("c").status == TaskStatus.RUNNING
    # One task still runs and two are paused.
    assert service.status_text() == "1 background task running and 2 tasks paused."

    assert service.pause_all() == 0

    assert service.resume_all() == 2
    assert service.can_resume is False
    assert service.has_active_work is True
    assert service.status_text() == "3 background tasks running."
    assert service.resume_all() == 0
    assert sorted(changes) == [
        ("a", "paused"),
        ("a", "running"),
        ("b", "paused"),
        ("b", "running"),
    ]


def test_status_text_for_one_running_and_one_paused(qapp: Any) -> None:
    service = _service_with(qapp)
    service.register_task("a", "A", pausable=True)
    service.register_task("b", "B", pausable=False)
    service.pause_task("a")
    assert service.status_text() == "1 background task running and 1 task paused."


# -- Shutdown -----------------------------------------------------------------


def test_shutdown_is_idempotent_and_clears_tasks(qapp: Any) -> None:
    service = _service_with(qapp)
    service.register_task("a", "A", pausable=True)
    removed: list[str] = []
    service.task_unregistered.connect(removed.append)

    service.shutdown()
    service.shutdown()

    assert service.is_shut_down is True
    assert service.tasks == ()
    assert service.has_active_work is False
    assert service.status_text() == "No background tasks running."
    assert removed == ["a"]
    with pytest.raises(BackgroundError, match="shut down"):
        service.register_task("b", "B")


# -- Thread safety -------------------------------------------------------------


def test_task_updates_from_a_worker_thread_are_safe_and_signalled(qapp: Any) -> None:
    service = BackgroundTaskService(qapp)
    errors: list[BaseException] = []

    def _worker() -> None:
        try:
            for index in range(20):
                task_id = f"job-{index}"
                service.register_task(task_id, f"Job {index}", "download", pausable=index % 2 == 0)
            for index in range(0, 20, 2):
                service.pause_task(f"job-{index}")
            for index in range(0, 20, 2):
                service.resume_task(f"job-{index}")
            for index in range(20):
                service.complete_task(f"job-{index}")
        except BaseException as exc:  # noqa: BLE001 - reported to the test thread
            errors.append(exc)

    thread = threading.Thread(target=_worker)
    thread.start()
    thread.join(timeout=10)
    assert not thread.is_alive()
    assert errors == []

    for _ in range(5):
        qapp.processEvents()

    tasks = service.tasks
    assert len(tasks) == 20
    assert all(task.status == TaskStatus.COMPLETED for task in tasks)
    assert service.has_active_work is False
    assert service.status_text() == "Last background task completed."


def test_concurrent_registration_from_several_threads(qapp: Any) -> None:
    service = BackgroundTaskService(qapp)
    errors: list[BaseException] = []

    def _worker(prefix: str) -> None:
        try:
            for index in range(10):
                service.register_task(f"{prefix}-{index}", f"Task {prefix}-{index}")
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=_worker, args=(name,)) for name in ("a", "b", "c")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)

    qapp.processEvents()
    assert errors == []
    assert service.active_count == 30
    assert service.status_text() == "30 background tasks running."
    service.shutdown()
