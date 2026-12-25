"""Background task service for managing long-running operations without workers."""

import logging
import threading
from typing import TYPE_CHECKING, Any

from nomarr.helpers.constants.user_errors import TASK_COMPLETION_FAILED, TASK_FAILED
from nomarr.helpers.exceptions import TaskCancelledError

if TYPE_CHECKING:
    from nomarr.helpers import ManagedTask

logger = logging.getLogger(__name__)

# Maximum number of task results to keep in memory
MAX_TASK_RESULTS = 100


class BackgroundTaskService:
    """Manages background tasks using threading with same DB connection.

    This service is designed for fast, reliable operations (like library scanning)
    that don't need the isolation of separate worker processes.
    """

    def __init__(self) -> None:
        self._tasks: dict[str, tuple[threading.Thread, ManagedTask]] = {}
        self._task_results: dict[str, dict[str, Any]] = {}
        self._task_order: list[str] = []  # Track insertion order for eviction
        self._lock = threading.Lock()

    def _evict_old_results(self) -> None:
        """Drop the oldest finished tasks while over the limit; running ones stay. Must hold lock."""
        excess = len(self._task_order) - MAX_TASK_RESULTS
        finished = [task_id for task_id in self._task_order if self._task_results[task_id]["status"] != "running"]
        for task_id in finished[: max(excess, 0)]:
            self._task_order.remove(task_id)
            del self._task_results[task_id]
            self._tasks.pop(task_id, None)
        if excess > len(finished):
            logger.warning(
                "%d background tasks are running, over the limit of %d", len(self._task_order), MAX_TASK_RESULTS
            )

    def start_task(self, task: ManagedTask) -> str:
        """Start a background task and return task_id.

        Args:
            task: Managed task configuration

        Returns:
            Task ID for status checking

        Raises:
            ValueError: If a task with the given task_id is already running.
            Exception: Re-raises task exceptions to crash container (loud failure).

        """
        task_id = task.task_id

        def wrapper() -> None:
            try:
                result = task.fn()
            except TaskCancelledError as cancelled:
                logger.info("Task %s cancelled: %s", task_id, cancelled)
                with self._lock:
                    self._task_results[task_id] = {
                        "status": "cancelled",
                        "result": cancelled.result,
                        "error": None,
                        "requested_mode": task.requested_mode,
                    }
                return
            except Exception as e:
                logger.error(f"Task {task_id} failed: {e}", exc_info=True)
                with self._lock:
                    self._task_results[task_id] = {
                        "status": "error",
                        "result": None,
                        "error": TASK_FAILED,
                        "requested_mode": task.requested_mode,
                    }
                # Re-raise to crash container (a loud failure)
                raise

            # A task is only "complete" once its required completion callback
            # has succeeded. Running the callback first means a failure cannot
            # publish a false "complete" terminal state.
            if task.on_complete is not None:
                try:
                    task.on_complete(result)
                except Exception as e:
                    logger.error("Task %s completion callback failed: %s", task_id, e, exc_info=True)
                    with self._lock:
                        self._task_results[task_id] = {
                            "status": "error",
                            "result": result,
                            "error": TASK_COMPLETION_FAILED,
                            "requested_mode": task.requested_mode,
                        }
                    return

            with self._lock:
                self._task_results[task_id] = {
                    "status": "complete",
                    "result": result,
                    "error": None,
                    "requested_mode": task.requested_mode,
                }

        thread = threading.Thread(target=wrapper)
        thread.daemon = task.daemon

        with self._lock:
            existing = self._tasks.get(task_id)
            if existing is not None and existing[0].is_alive():
                raise ValueError(f"Task {task_id!r} is already running")

            previous_result = self._task_results.get(task_id)
            previous_order = list(self._task_order)
            self._tasks[task_id] = (thread, task)
            self._task_results[task_id] = {
                "status": "running",
                "result": None,
                "error": None,
                "requested_mode": task.requested_mode,
            }
            if task_id in self._task_order:
                self._task_order.remove(task_id)
            self._task_order.append(task_id)
            self._evict_old_results()
            # Started under the lock that registered it, so no second start can see it registered but not
            # alive and replace it. The thread takes this lock only when its job ends.
            try:
                thread.start()
            except BaseException:
                # Not running after all: undo the registration so the job can be started again.
                if existing is None:
                    self._tasks.pop(task_id, None)
                else:
                    self._tasks[task_id] = existing
                if previous_result is None:
                    self._task_results.pop(task_id, None)
                else:
                    self._task_results[task_id] = previous_result
                self._task_order[:] = [t for t in previous_order if t in self._task_results]
                raise

        return task_id

    def cancel_task(self, task_id: str) -> bool:
        """Signal a running task to stop cooperatively.

        Args:
            task_id: Task identifier

        Returns:
            True if the task was running and was signaled
            False if the task was missing or not running

        """
        with self._lock:
            entry = self._tasks.get(task_id)
            if entry is None:
                return False

            thread, managed_task = entry
            if not thread.is_alive():
                return False

            managed_task.stop_event.set()
            return True

    def cancel_and_join(self, task_id: str, timeout: float | None = None) -> bool:
        """Signal a running task to stop and wait for it to finish.

        Cooperatively sets the task's ``stop_event`` and joins its thread so
        callers can guarantee the task — including its ``on_complete`` callback —
        has fully finished before continuing (e.g. before deleting the resource
        the task operates on).

        Args:
            task_id: Task identifier.
            timeout: Maximum seconds to wait for the task to finish. ``None``
                waits indefinitely.

        Returns:
            True when the task is no longer running (it was never started,
            already finished, or finished within ``timeout`` after being
            signalled). False when the task is still running after ``timeout``
            elapsed.

        """
        with self._lock:
            entry = self._tasks.get(task_id)
            if entry is None:
                return True
            thread, managed_task = entry
            if not thread.is_alive():
                return True
            managed_task.stop_event.set()
        thread.join(timeout)
        return not thread.is_alive()

    def get_task_status(self, task_id: str) -> dict[str, Any] | None:
        """Get task status (running, complete, cancelled, error).

        Args:
            task_id: Task identifier

        Returns:
            Status dict with keys: status, result, error
            None if task not found

        """
        with self._lock:
            return self._task_results.get(task_id)
