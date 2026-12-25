"""Unit tests for BackgroundTaskService."""

from __future__ import annotations

import threading

import pytest

from nomarr.helpers import ManagedTask
from nomarr.helpers.constants.user_errors import TASK_COMPLETION_FAILED, TASK_FAILED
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

    @pytest.mark.spec("20261221-101950-a-stopped-background-job-ends-as-cancelled-and-starts-no-further-work")
    @pytest.mark.proves("only one run of it goes on at a time")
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

    @pytest.mark.spec("20261221-101950-a-stopped-background-job-ends-as-cancelled-and-starts-no-further-work")
    @pytest.mark.proves("Every background job stops when asked")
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

    @pytest.mark.spec("20261221-101950-a-stopped-background-job-ends-as-cancelled-and-starts-no-further-work")
    @pytest.mark.proves("Every background job stops when asked")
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

    @pytest.mark.spec("20261221-101950-a-stopped-background-job-ends-as-cancelled-and-starts-no-further-work")
    @pytest.mark.proves(
        "A job reads complete only when the work that follows from it is done, and failed when that work fails."
    )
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

    @pytest.mark.spec("20261221-101950-a-stopped-background-job-ends-as-cancelled-and-starts-no-further-work")
    @pytest.mark.proves(
        "A job reads complete only when the work that follows from it is done, and failed when that work fails."
    )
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
        assert status["error"] == TASK_COMPLETION_FAILED
        assert status["requested_mode"] is None

    @pytest.mark.spec("20261221-101950-a-stopped-background-job-ends-as-cancelled-and-starts-no-further-work")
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

    @pytest.mark.spec("20261221-101950-a-stopped-background-job-ends-as-cancelled-and-starts-no-further-work")
    @pytest.mark.proves(
        "A job reads complete only when the work that follows from it is done, and failed when that work fails."
    )
    @pytest.mark.spec("20261221-073411-errors-shown-to-users-or-clients-are-replaced-by-a-generic-message-and-t")
    @pytest.mark.proves(
        "the visible text never contains file paths, library identifiers, database row ids, SQL or connection strings"
    )
    @pytest.mark.filterwarnings("ignore::pytest.PytestUnhandledThreadExceptionWarning")
    def test_on_complete_does_not_fire_when_task_errors(
        self,
        background_task_service: BackgroundTaskService,
    ) -> None:
        """on_complete should not run when the task fails."""
        callback_calls: list[str] = []
        task_id = "callback-error"

        def failing_task() -> None:
            raise RuntimeError("could not read /music/Artist/song.flac: [Errno 5]")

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
        assert status == {"status": "error", "result": None, "error": TASK_FAILED, "requested_mode": None}

    @pytest.mark.spec("20261221-101950-a-stopped-background-job-ends-as-cancelled-and-starts-no-further-work")
    @pytest.mark.proves("only one run of it goes on at a time")
    def test_a_second_start_while_the_first_thread_is_starting_is_refused(
        self,
        background_task_service: BackgroundTaskService,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """The job is registered and started as one step, so no second start sees it registered but not alive."""
        in_start = threading.Event()
        release = threading.Event()
        finish = threading.Event()
        runs: list[str] = []
        real_thread = threading.Thread

        class SlowStart(real_thread):  # type: ignore[misc, valid-type]
            def start(self) -> None:
                in_start.set()
                release.wait(timeout=5.0)
                super().start()

        monkeypatch.setattr("nomarr.services.background_tasks_svc.threading.Thread", SlowStart)
        refused: list[ValueError] = []

        def start(label: str) -> None:
            try:
                background_task_service.start_task(
                    ManagedTask(task_id="same-job", fn=lambda: (runs.append(label), finish.wait(timeout=5.0)))
                )
            except ValueError as error:
                refused.append(error)

        first = real_thread(target=start, args=("first",))
        first.start()
        assert in_start.wait(timeout=5.0)
        second = real_thread(target=start, args=("second",))
        second.start()
        second.join(timeout=0.3)  # blocked behind the first start while the lock is held
        release.set()
        first.join(timeout=5.0)
        second.join(timeout=5.0)  # the first job is still running here, so the second start is refused
        finish.set()
        for thread, _task in list(background_task_service._tasks.values()):
            thread.join(timeout=5.0)

        assert runs == ["first"]
        assert len(refused) == 1

    @pytest.mark.spec("20261221-101950-a-stopped-background-job-ends-as-cancelled-and-starts-no-further-work")
    @pytest.mark.proves("only one run of it goes on at a time")
    def test_a_thread_that_cannot_start_leaves_the_job_startable(
        self,
        background_task_service: BackgroundTaskService,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """A failed start is undone, so the job is neither stuck as running nor refused as already running."""
        real_start = threading.Thread.start
        monkeypatch.setattr(threading.Thread, "start", lambda _self: (_ for _ in ()).throw(RuntimeError("no thread")))

        with pytest.raises(RuntimeError, match="no thread"):
            background_task_service.start_task(ManagedTask(task_id="stuck-job", fn=lambda: "x"))

        assert background_task_service.get_task_status("stuck-job") is None
        monkeypatch.setattr(threading.Thread, "start", real_start)
        task_id = background_task_service.start_task(ManagedTask(task_id="stuck-job", fn=lambda: "x"))
        _join_thread(background_task_service._tasks[task_id][0])
        assert background_task_service.get_task_status("stuck-job") == {
            "status": "complete",
            "result": "x",
            "error": None,
            "requested_mode": None,
        }
