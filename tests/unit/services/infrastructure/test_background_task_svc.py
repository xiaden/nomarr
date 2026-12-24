"""Unit tests for BackgroundTaskService."""

from __future__ import annotations

import threading

import pytest

from nomarr.helpers import ManagedTask
from nomarr.helpers.exceptions import TaskCancelledError
from nomarr.services.background_tasks_svc import BackgroundTaskService

pytestmark = pytest.mark.unit


@pytest.fixture
def background_task_service() -> BackgroundTaskService:
    """Provide a fresh BackgroundTaskService instance."""
    return BackgroundTaskService()


def _join_thread(thread: threading.Thread, timeout: float = 1.0) -> None:
    """Join a thread and assert it finished."""
    thread.join(timeout=timeout)
    assert not thread.is_alive()


class TestBackgroundTaskService:
    """Tests for BackgroundTaskService behavior."""

    @pytest.mark.spec("20261221-061019-tag-writeback-shall-be-explicit-observable-and-separate-from-tag-computa")
    @pytest.mark.proves("Manual/background write operations SHALL return a task identifier or completion result")
    def test_start_task_reports_running_before_thread_finishes(
        self,
        background_task_service: BackgroundTaskService,
    ) -> None:
        """Status should remain running while the task is blocked."""
        task_started = threading.Event()
        allow_finish = threading.Event()

        def task_fn() -> str:
            task_started.set()
            allow_finish.wait(timeout=1.0)
            return "done"

        managed_task = ManagedTask(task_id="task-running", fn=task_fn)
        task_id = background_task_service.start_task(managed_task)
        thread = background_task_service._tasks[task_id][0]

        try:
            assert task_started.wait(timeout=1.0)

            status = background_task_service.get_task_status(task_id)
            assert status == {"status": "running", "result": None, "error": None, "requested_mode": None}
        finally:
            allow_finish.set()
            _join_thread(thread)

        status = background_task_service.get_task_status(task_id)
        assert status == {"status": "complete", "result": "done", "error": None, "requested_mode": None}

    @pytest.mark.spec("20261221-061019-tag-writeback-shall-be-explicit-observable-and-separate-from-tag-computa")
    @pytest.mark.spec("20261221-061019-tag-write-reconciliation-uses-bounded-retries-and-reports-partial-comple")
    @pytest.mark.proves(
        "Manual/background write operations SHALL return a task identifier or completion result, expose progress"
    )
    def test_requested_mode_is_exposed_for_running_and_completed_task(
        self,
        background_task_service: BackgroundTaskService,
    ) -> None:
        """A selected recovery mode remains visible across task lifecycle states."""
        task_started = threading.Event()
        allow_finish = threading.Event()

        def task_fn() -> str:
            task_started.set()
            allow_finish.wait(timeout=1.0)
            return "done"

        task_id = background_task_service.start_task(
            ManagedTask(task_id="mode-task", fn=task_fn, requested_mode="files")
        )
        thread = background_task_service._tasks[task_id][0]

        try:
            assert task_started.wait(timeout=1.0)
            assert background_task_service.get_task_status(task_id) == {
                "status": "running",
                "result": None,
                "error": None,
                "requested_mode": "files",
            }
        finally:
            allow_finish.set()
            _join_thread(thread)

        assert background_task_service.get_task_status(task_id) == {
            "status": "complete",
            "result": "done",
            "error": None,
            "requested_mode": "files",
        }

    @pytest.mark.spec("20261221-073410-background-tasks-allow-one-running-task-per-id-and-are-stopped-through-t")
    @pytest.mark.proves("Starting a task id that is already running is refused")
    def test_start_task_raises_for_duplicate_running_task_id(
        self,
        background_task_service: BackgroundTaskService,
    ) -> None:
        """Starting the same running task twice should fail."""
        task_started = threading.Event()
        allow_finish = threading.Event()

        def blocking_task() -> str:
            task_started.set()
            allow_finish.wait(timeout=1.0)
            return "done"

        first_task = ManagedTask(task_id="duplicate-task", fn=blocking_task)
        task_id = background_task_service.start_task(first_task)
        thread = background_task_service._tasks[task_id][0]

        try:
            assert task_started.wait(timeout=1.0)

            with pytest.raises(ValueError, match="already running"):
                background_task_service.start_task(
                    ManagedTask(task_id="duplicate-task", fn=lambda: "again"),
                )
        finally:
            allow_finish.set()
            _join_thread(thread)

    @pytest.mark.spec("20261221-073410-background-tasks-allow-one-running-task-per-id-and-are-stopped-through-t")
    @pytest.mark.proves("cancel signals the task's stop event")
    def test_cancel_task_sets_stop_event_for_running_task(
        self,
        background_task_service: BackgroundTaskService,
    ) -> None:
        """cancel_task should signal the managed task's stop event."""
        task_started = threading.Event()
        allow_finish = threading.Event()

        def task_fn() -> str:
            task_started.set()
            allow_finish.wait(timeout=1.0)
            return "cancelled"

        managed_task = ManagedTask(task_id="cancel-task", fn=task_fn)
        task_id = background_task_service.start_task(managed_task)
        thread = background_task_service._tasks[task_id][0]

        try:
            assert task_started.wait(timeout=1.0)
            assert not managed_task.stop_event.is_set()

            assert background_task_service.cancel_task(task_id) is True
            assert managed_task.stop_event.is_set()
        finally:
            allow_finish.set()
            _join_thread(thread)

    @pytest.mark.spec("20261221-073410-background-tasks-allow-one-running-task-per-id-and-are-stopped-through-t")
    @pytest.mark.proves("cancel signals the task's stop event (false when not running)")
    def test_cancel_task_returns_false_for_non_running_task(
        self,
        background_task_service: BackgroundTaskService,
    ) -> None:
        """cancel_task should return False once the task has finished."""
        managed_task = ManagedTask(task_id="finished-task", fn=lambda: "done")
        task_id = background_task_service.start_task(managed_task)
        thread = background_task_service._tasks[task_id][0]

        _join_thread(thread)

        assert background_task_service.cancel_task(task_id) is False

    @pytest.mark.spec("20261221-073410-background-tasks-allow-one-running-task-per-id-and-are-stopped-through-t")
    @pytest.mark.proves("cancel-and-join signals then waits")
    def test_cancel_and_join_waits_for_task_to_finish(
        self,
        background_task_service: BackgroundTaskService,
    ) -> None:
        """cancel_and_join should signal the task and wait for it to finish."""
        task_started = threading.Event()
        stop_event = threading.Event()

        def task_fn() -> str:
            task_started.set()
            stop_event.wait(timeout=1.0)
            return "stopped"

        managed_task = ManagedTask(task_id="join-task", fn=task_fn, stop_event=stop_event)
        task_id = background_task_service.start_task(managed_task)

        try:
            assert task_started.wait(timeout=1.0)
            assert background_task_service.cancel_and_join(task_id, timeout=1.0) is True
            assert stop_event.is_set()
        finally:
            stop_event.set()

        status = background_task_service.get_task_status(task_id)
        assert status == {"status": "complete", "result": "stopped", "error": None, "requested_mode": None}

    @pytest.mark.spec("20261221-073410-background-tasks-allow-one-running-task-per-id-and-are-stopped-through-t")
    @pytest.mark.proves("true when the task finished or is unknown")
    def test_cancel_and_join_returns_true_for_unknown_task(
        self,
        background_task_service: BackgroundTaskService,
    ) -> None:
        """cancel_and_join should return True when the task was never started."""
        assert background_task_service.cancel_and_join("never-started") is True

    @pytest.mark.spec("20261221-073410-background-tasks-allow-one-running-task-per-id-and-are-stopped-through-t")
    @pytest.mark.proves("false when it is still running after the timeout")
    def test_cancel_and_join_returns_false_when_task_still_running(
        self,
        background_task_service: BackgroundTaskService,
    ) -> None:
        """cancel_and_join should return False when the task ignores the signal."""
        task_started = threading.Event()
        allow_finish = threading.Event()
        stop_event = threading.Event()

        def task_fn() -> str:
            task_started.set()
            allow_finish.wait(timeout=2.0)
            return "done"

        managed_task = ManagedTask(task_id="stubborn-task", fn=task_fn, stop_event=stop_event)
        task_id = background_task_service.start_task(managed_task)
        thread = background_task_service._tasks[task_id][0]

        try:
            assert task_started.wait(timeout=1.0)
            assert background_task_service.cancel_and_join(task_id, timeout=0.1) is False
            assert stop_event.is_set()
        finally:
            allow_finish.set()
            _join_thread(thread)

    @pytest.mark.spec("20261221-073410-a-task-s-completion-hook-runs-before-complete-is-published-and-a-failing")
    @pytest.mark.proves('The completion hook runs before "complete" is published')
    def test_on_complete_fires_before_complete_status_is_published(
        self,
        background_task_service: BackgroundTaskService,
    ) -> None:
        """on_complete should run before status is marked complete."""
        callback_statuses: list[str] = []
        callback_called = threading.Event()
        task_id = "callback-success"

        def on_complete(_result: object) -> None:
            status = background_task_service.get_task_status(task_id)
            assert status is not None
            callback_statuses.append(str(status["status"]))
            callback_called.set()

        managed_task = ManagedTask(
            task_id=task_id,
            fn=lambda: "done",
            on_complete=on_complete,
        )
        started_task_id = background_task_service.start_task(managed_task)
        thread = background_task_service._tasks[started_task_id][0]

        _join_thread(thread)

        assert callback_called.is_set()
        # The completion callback runs before "complete" is published, so it
        # observes the still-"running" status.
        assert callback_statuses == ["running"]
        status = background_task_service.get_task_status(task_id)
        assert status == {"status": "complete", "result": "done", "error": None, "requested_mode": None}

    @pytest.mark.spec("20261221-073410-a-task-s-completion-hook-runs-before-complete-is-published-and-a-failing")
    @pytest.mark.proves('if it raises the task ends in error ("on_complete failed: ...") with its result kept')
    def test_on_complete_callback_errors_mark_task_error(
        self,
        background_task_service: BackgroundTaskService,
    ) -> None:
        """A task whose on_complete raises must not be reported complete."""
        task_id = "callback-raises"

        def on_complete(_result: object) -> None:
            raise RuntimeError("cb_boom")

        managed_task = ManagedTask(
            task_id=task_id,
            fn=lambda: "done",
            on_complete=on_complete,
        )
        started_task_id = background_task_service.start_task(managed_task)
        thread = background_task_service._tasks[started_task_id][0]

        _join_thread(thread)

        status = background_task_service.get_task_status(task_id)
        assert status is not None
        assert status["status"] == "error"
        assert status["result"] == "done"
        assert status["error"] == "on_complete failed: cb_boom"
        assert status["requested_mode"] is None

    @pytest.mark.spec("20261221-101950-a-stopped-background-job-ends-as-cancelled-and-starts-no-further-work")
    @pytest.mark.spec("20261221-073410-a-task-s-completion-hook-runs-before-complete-is-published-and-a-failing")
    @pytest.mark.proves("A stop request ends a background job in the terminal state cancelled, not complete.")
    def test_task_cancelled_records_cancelled_status_and_skips_on_complete(
        self,
        background_task_service: BackgroundTaskService,
    ) -> None:
        """fn raising TaskCancelled should record 'cancelled' and skip on_complete."""
        callback_calls: list[str] = []
        task_id = "task-cancelled"

        def task_fn() -> None:
            raise TaskCancelledError("cancelled by user", result={"partial": 1})

        managed_task = ManagedTask(
            task_id=task_id,
            fn=task_fn,
            on_complete=lambda: callback_calls.append("called"),
        )
        started_task_id = background_task_service.start_task(managed_task)
        thread = background_task_service._tasks[started_task_id][0]
        _join_thread(thread)

        assert callback_calls == []
        status = background_task_service.get_task_status(task_id)
        assert status == {"status": "cancelled", "result": {"partial": 1}, "error": None, "requested_mode": None}

    @pytest.mark.spec("20261221-101950-a-stopped-background-job-ends-as-cancelled-and-starts-no-further-work")
    @pytest.mark.proves("A stop request ends a background job in the terminal state cancelled, not complete")
    def test_cancel_task_produces_cancelled_terminal_status(
        self,
        background_task_service: BackgroundTaskService,
    ) -> None:
        """A cooperatively-cancelled task should end in 'cancelled', not 'complete'."""
        task_started = threading.Event()
        stop_event = threading.Event()

        def task_fn() -> None:
            task_started.set()
            stop_event.wait(timeout=1.0)
            if stop_event.is_set():
                raise TaskCancelledError("cancelled")

        managed_task = ManagedTask(task_id="cancel-coop", fn=task_fn, stop_event=stop_event)
        task_id = background_task_service.start_task(managed_task)
        thread = background_task_service._tasks[task_id][0]

        try:
            assert task_started.wait(timeout=1.0)
            assert background_task_service.cancel_task(task_id) is True
            _join_thread(thread)
        finally:
            stop_event.set()

        status = background_task_service.get_task_status(task_id)
        assert status == {"status": "cancelled", "result": None, "error": None, "requested_mode": None}

    @pytest.mark.spec("20261221-073410-a-task-s-completion-hook-runs-before-complete-is-published-and-a-failing")
    @pytest.mark.filterwarnings("ignore::pytest.PytestUnhandledThreadExceptionWarning")
    @pytest.mark.proves("the hook is skipped when the task errors or is cancelled")
    def test_on_complete_does_not_fire_when_task_errors(
        self,
        background_task_service: BackgroundTaskService,
    ) -> None:
        """on_complete should not run when the task fails."""
        callback_calls: list[str] = []
        task_id = "callback-error"

        def failing_task() -> None:
            raise RuntimeError("boom")

        managed_task = ManagedTask(
            task_id=task_id,
            fn=failing_task,
            on_complete=lambda: callback_calls.append("called"),
        )

        started_task_id = background_task_service.start_task(managed_task)
        thread = background_task_service._tasks[started_task_id][0]
        _join_thread(thread)

        assert callback_calls == []
        status = background_task_service.get_task_status(task_id)
        assert status == {"status": "error", "result": None, "error": "boom", "requested_mode": None}


class TestCleanupCompletedTasks:
    """Tests for BackgroundTaskService.cleanup_completed_tasks."""

    @pytest.mark.spec("20261221-073410-background-task-cleanup-removes-only-finished-tasks")
    @pytest.mark.proves("Cleanup of background tasks removes only finished tasks")
    def test_skips_running_tasks_and_cleans_completed_ones(
        self,
        background_task_service: BackgroundTaskService,
    ) -> None:
        """cleanup_completed_tasks should keep running tasks while removing completed ones."""
        task_started = threading.Event()
        allow_finish = threading.Event()

        def blocking_task() -> str:
            task_started.set()
            allow_finish.wait(timeout=1.0)
            return "running-done"

        running_task_id = background_task_service.start_task(
            ManagedTask(task_id="cleanup-running", fn=blocking_task),
        )
        running_thread = background_task_service._tasks[running_task_id][0]

        try:
            assert task_started.wait(timeout=1.0)

            completed_task_id = background_task_service.start_task(
                ManagedTask(task_id="cleanup-complete", fn=lambda: "complete-done"),
            )
            completed_thread = background_task_service._tasks[completed_task_id][0]
            _join_thread(completed_thread)

            removed = background_task_service.cleanup_completed_tasks()

            assert removed == 1
            assert background_task_service.list_tasks() == [running_task_id]
            running_status = background_task_service.get_task_status(running_task_id)
            assert running_status == {
                "status": "running",
                "result": None,
                "error": None,
                "requested_mode": None,
            }
            assert background_task_service.get_task_status(completed_task_id) is None
        finally:
            allow_finish.set()
            _join_thread(running_thread)
