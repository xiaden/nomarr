"""Unit tests for WorkerSystemService restart integration."""

from unittest.mock import MagicMock, patch

import pytest

from nomarr.components.workers import RestartDecision
from nomarr.helpers.dataclasses.app_dataclasses import WorkerRestartPolicy
from nomarr.helpers.dto.health_dto import StatusChangeContext
from nomarr.services.worker_system_svc import WorkerSystemService


@pytest.fixture
def mock_db():
    """Provide mock Database."""
    db = MagicMock()
    db.app = MagicMock()
    db.app.get_worker_restart_policy.return_value = None
    return db


@pytest.fixture
def mock_health_monitor():
    """Provide mock HealthMonitorService."""
    return MagicMock()


@pytest.fixture
def mock_pipeline_svc() -> MagicMock:
    """Provide mock LibraryPipelineService."""
    return MagicMock()


@pytest.fixture
def worker_service(mock_db, mock_health_monitor, mock_pipeline_svc):
    """Provide WorkerSystemService instance with mocked dependencies."""
    from nomarr.helpers.dto.processing_dto import ProcessorConfig

    processor_config = ProcessorConfig(
        models_dir="/mock/models",
        min_duration_s=30,
        allow_short=False,
        batch_size=11,
        namespace="nom",
        version_tag_key="nom_version",
        tagger_version="test",
    )
    return WorkerSystemService(
        db=mock_db,
        processor_config=processor_config,
        pipeline_svc=mock_pipeline_svc,
        health_monitor=mock_health_monitor,
        default_enabled=True,
        worker_limit=2,
    )


class TestOnStatusChangeRestartLogic:
    """Test on_status_change() restart decision integration."""

    @pytest.mark.spec("20261224-131634-analysis-keeps-running-unattended-with-as-many-workers-as-the-machine-ha")
    @pytest.mark.proves(
        "A worker that dies, or cannot be started again, is restarted after a growing pause or shown as failed."
    )
    @patch(
        "nomarr.services.worker_system_svc.worker_death_ops.release_worker_promises",
    )
    @patch(
        "nomarr.services.worker_system_svc.worker_death_ops.release_claims_for_worker",
    )
    @patch("nomarr.services.worker_system_svc.worker_death_ops.should_restart_worker")
    def test_restart_decision_schedules_timer(
        self, mock_should_restart, mock_release_claims, mock_release_promises, worker_service, mock_db
    ):
        """When decision is 'restart', schedules timer with backoff."""
        mock_should_restart.return_value = RestartDecision(
            action="restart",
            backoff_seconds=2,
            reason="Under restart limit",
        )
        mock_db.app.get_worker_restart_policy = MagicMock(
            return_value=WorkerRestartPolicy(restart_count=2, last_restart_wall_ms=1234567890)
        )
        mock_db.app.record_worker_restart = MagicMock()

        with patch("threading.Timer") as mock_timer_class:
            mock_timer = MagicMock()
            mock_timer_class.return_value = mock_timer

            worker_service.on_status_change(
                "worker_1",
                "healthy",
                "dead",
                StatusChangeContext(),
            )

            # Verify timer created with correct backoff
            mock_timer_class.assert_called_once()
            args, kwargs = mock_timer_class.call_args
            assert args[0] == 2.0  # backoff_seconds
            assert args[1] == worker_service._restart_worker
            assert kwargs["args"] == ("worker_1",)

            # Verify timer started and tracked
            mock_timer.start.assert_called_once()
            assert "worker_1" in worker_service._pending_restart_timers
            assert worker_service._pending_restart_timers["worker_1"] == mock_timer

            # Verify restart count incremented through the intent facade
            mock_db.app.record_worker_restart.assert_called_once_with("worker_1")

    @pytest.mark.spec("20261224-131634-analysis-keeps-running-unattended-with-as-many-workers-as-the-machine-ha")
    @pytest.mark.proves(
        "A worker that dies, or cannot be started again, is restarted after a growing pause or shown as failed."
    )
    @patch(
        "nomarr.services.worker_system_svc.worker_death_ops.release_worker_promises",
    )
    @patch(
        "nomarr.services.worker_system_svc.worker_death_ops.release_claims_for_worker",
    )
    @patch("nomarr.services.worker_system_svc.worker_death_ops.should_restart_worker")
    def test_mark_failed_decision(
        self, mock_should_restart, mock_release_claims, mock_release_promises, worker_service, mock_db
    ):
        """When decision is 'mark_failed', marks worker as permanently failed."""
        mock_should_restart.return_value = RestartDecision(
            action="mark_failed",
            backoff_seconds=0,
            failure_reason="Restart limit exceeded",
            reason="Too many restarts",
        )
        mock_db.app.get_worker_restart_policy = MagicMock(
            return_value=WorkerRestartPolicy(restart_count=5, last_restart_wall_ms=1234567890)
        )
        mock_db.app.mark_worker_restart_failed = MagicMock()

        worker_service.on_status_change("worker_2", "healthy", "dead", StatusChangeContext())

        # Verify health monitor called
        worker_service.health_monitor.set_failed.assert_called_once_with("worker_2")

        # Verify DB persistence through the intent facade
        mock_db.app.mark_worker_restart_failed.assert_called_once_with("worker_2", "Restart limit exceeded")

        # Verify no timer scheduled
        assert "worker_2" not in worker_service._pending_restart_timers

    @pytest.mark.spec("20261224-131634-analysis-keeps-running-unattended-with-as-many-workers-as-the-machine-ha")
    @pytest.mark.proves(
        "A worker that dies, or cannot be started again, is restarted after a growing pause or shown as failed."
    )
    @patch(
        "nomarr.services.worker_system_svc.worker_death_ops.release_worker_promises",
    )
    @patch(
        "nomarr.services.worker_system_svc.worker_death_ops.release_claims_for_worker",
    )
    @patch("nomarr.services.worker_system_svc.worker_death_ops.should_restart_worker")
    def test_idempotent_restart_cancels_existing_timer(
        self, mock_should_restart, mock_release_claims, mock_release_promises, worker_service, mock_db
    ):
        """When worker crashes again during backoff, cancels old timer."""
        mock_should_restart.return_value = RestartDecision(
            action="restart",
            backoff_seconds=2,
            reason="Under restart limit",
        )
        mock_db.app.get_worker_restart_policy = MagicMock(
            return_value=WorkerRestartPolicy(restart_count=1, last_restart_wall_ms=1234567890)
        )
        mock_db.app.record_worker_restart = MagicMock()

        with patch("threading.Timer") as mock_timer_class:
            # First crash - create timer
            mock_timer_1 = MagicMock()
            mock_timer_class.return_value = mock_timer_1

            worker_service.on_status_change(
                "worker_3",
                "healthy",
                "dead",
                StatusChangeContext(),
            )

            # Second crash - should cancel first timer
            mock_timer_2 = MagicMock()
            mock_timer_class.return_value = mock_timer_2

            worker_service.on_status_change(
                "worker_3",
                "recovering",
                "dead",
                StatusChangeContext(),
            )

            # Verify old timer cancelled
            mock_timer_1.cancel.assert_called_once()

            # Verify new timer created and tracked
            assert worker_service._pending_restart_timers["worker_3"] == mock_timer_2


class TestRestartWorkerHelper:
    """Test _restart_worker() private helper method."""

    @pytest.mark.spec("20261225-230708-workers-that-a-person-stopped-or-paused-are-not-started-again-by-themsel")
    @pytest.mark.proves(
        "Workers that a person stopped or paused, or that failed for good, are not started again by themselves."
    )
    def test_restart_worker_skips_when_disabled(self, worker_service, mock_db):
        """When worker system disabled during backoff, skips restart."""
        worker_service._worker_enabled = False  # disabled
        dead = MagicMock()
        dead.worker_id = "worker:tag:0"
        worker_service._workers = [dead]

        worker_service._restart_worker("worker:tag:0")

        # Verify no worker created
        assert worker_service._workers == [dead]

    @pytest.mark.spec("20261224-131634-analysis-keeps-running-unattended-with-as-many-workers-as-the-machine-ha")
    @pytest.mark.proves(
        "A worker that dies, or cannot be started again, is restarted after a growing pause or shown as failed."
    )
    @patch("nomarr.services.workers.discovery_worker.create_discovery_worker")
    def test_restart_worker_spawns_replacement(self, mock_create_worker, worker_service, mock_db):
        """When enabled, spawns replacement worker and registers with health monitor."""
        worker_service._worker_enabled = True  # enabled
        mock_worker = MagicMock()
        mock_worker.worker_id = "worker:tag:1"
        mock_create_worker.return_value = mock_worker
        # The pool was scaled down and up, so worker 1 is not at position 1.
        dead = MagicMock()
        dead.worker_id = "worker:tag:1"
        dead.is_alive.return_value = False
        worker_service._workers = [dead]

        worker_service._restart_worker("worker:tag:1")

        assert worker_service._workers == [mock_worker]

        # Verify worker created
        mock_create_worker.assert_called_once()
        call_kwargs = mock_create_worker.call_args[1]
        assert call_kwargs["worker_index"] == 1
        assert "db_hosts" in call_kwargs
        assert "processor_config" in call_kwargs

        # Verify worker started
        mock_worker.start.assert_called_once()

        # Verify registered with health monitor (component_id, handler, pipe_conn)
        worker_service.health_monitor.register_component.assert_called_once()
        args = worker_service.health_monitor.register_component.call_args[0]
        assert args[0] == "worker:tag:1"  # component_id
        assert args[1] == worker_service  # handler

    @pytest.mark.spec("20261225-230708-workers-that-a-person-stopped-or-paused-are-not-started-again-by-themsel")
    @pytest.mark.proves(
        "Workers that a person stopped or paused, or that failed for good, are not started again by themselves."
    )
    @patch("nomarr.services.workers.discovery_worker.create_discovery_worker")
    def test_a_worker_that_left_the_pool_is_not_restarted(self, mock_create_worker, worker_service):
        """Its restart timer had already fired when it was scaled down."""
        worker_service._restart_worker("worker:tag:1")

        mock_create_worker.assert_not_called()
        assert worker_service._workers == []


class TestStopAllWorkersTimerCleanup:
    """Test stop_all_workers() cancels pending restart timers."""

    @pytest.mark.spec("20261225-230708-workers-that-a-person-stopped-or-paused-are-not-started-again-by-themsel")
    @pytest.mark.proves(
        "Workers that a person stopped or paused, or that failed for good, are not started again by themselves."
    )
    def test_stop_all_workers_cancels_pending_timers(self, worker_service):
        """When stopping, cancels all pending restart timers BEFORE setting _shutting_down."""
        # Setup pending timers
        mock_timer_1 = MagicMock()
        mock_timer_2 = MagicMock()
        worker_service._pending_restart_timers = {
            "worker_0": mock_timer_1,
            "worker_1": mock_timer_2,
        }

        # Add a dummy worker to prevent early return
        mock_worker = MagicMock()
        mock_worker.worker_id = "worker_0"
        mock_worker.is_alive.return_value = False
        worker_service._workers = [mock_worker]

        worker_service.stop_all_workers(timeout_sec=1.0)

        # Verify both timers cancelled
        mock_timer_1.cancel.assert_called_once()
        mock_timer_2.cancel.assert_called_once()

        # Verify dict cleared
        assert len(worker_service._pending_restart_timers) == 0

        # Verify _shutting_down was set (after timer cancellation)
        assert worker_service._shutting_down


class TestDrainOldWorker:
    """Test WorkerSystemService._drain_old_worker drain/terminate/kill escalation."""

    @pytest.mark.spec("20261221-073411-stopping-a-worker-waits-then-terminates-then-kills")
    @pytest.mark.proves("Stopping waits, then terminates, then kills.")
    def test_drain_exits_cleanly_when_worker_stops_within_timeout(self, worker_service):
        """When worker stops before timeout, terminate() and kill() are never called."""
        mock_worker = MagicMock()
        mock_worker.worker_id = "worker_0"
        mock_worker.is_alive.return_value = False  # already stopped after join

        worker_service._drain_old_worker(mock_worker, timeout=2.0)

        mock_worker.join.assert_called_once_with(timeout=2.0)
        mock_worker.terminate.assert_not_called()
        mock_worker.kill.assert_not_called()

    @pytest.mark.spec("20261221-073411-stopping-a-worker-waits-then-terminates-then-kills")
    @pytest.mark.proves("then terminates, then kills")
    def test_drain_terminates_when_still_alive_after_first_join(self, worker_service):
        """When worker is alive after join but stops after terminate(), kill() is skipped."""
        mock_worker = MagicMock()
        mock_worker.worker_id = "worker_0"
        # First is_alive → True (trigger terminate), second → False (no kill needed)
        mock_worker.is_alive.side_effect = [True, False]

        worker_service._drain_old_worker(mock_worker, timeout=2.0)

        mock_worker.terminate.assert_called_once()
        mock_worker.kill.assert_not_called()
        assert mock_worker.join.call_count == 2

    @pytest.mark.spec("20261221-073411-stopping-a-worker-waits-then-terminates-then-kills")
    @pytest.mark.proves("then terminates, then kills")
    def test_drain_kills_when_still_alive_after_terminate(self, worker_service):
        """When worker survives both join and terminate(), kill() is called."""
        mock_worker = MagicMock()
        mock_worker.worker_id = "worker_0"
        mock_worker.pid = 9999
        # All is_alive checks return True → escalates to kill
        mock_worker.is_alive.return_value = True

        worker_service._drain_old_worker(mock_worker, timeout=2.0)

        mock_worker.terminate.assert_called_once()
        mock_worker.kill.assert_called_once()
        assert mock_worker.join.call_count == 3


class TestClaimsOfWorkersThatDidNotLeaveCleanly:
    """Claims left by killed pool workers are freed at once; other claimants keep theirs."""

    @staticmethod
    def _claim(worker_id: str):
        from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
        from nomarr.helpers.dataclasses.worker_claim_dataclass import WorkerClaim, WorkerClaimIdentity

        song = SongIdentity(
            library=LibraryIdentity(library_uuid="691ebf37-b1e4-5244-a9c0-4758c39eaab6", name="Test Library"),
            normalized_path=f"{worker_id}.mp3",
        )
        return WorkerClaim(identity=WorkerClaimIdentity(song=song, worker_id=worker_id), claimed_at_ms=1)

    @pytest.mark.spec("20261222-034755-a-song-is-worked-on-by-one-background-worker-at-a-time-and-pending-work-")
    @pytest.mark.proves("A claim whose worker died or whose lease ran out is taken over")
    def test_start_frees_the_claims_of_pool_workers_whatever_their_health_age(self, worker_service, mock_db):
        """The killed worker's health row was written seconds ago, so the 30 s staleness rule keeps its claims."""
        mock_db.app.list_claims.return_value = [
            self._claim("worker:tag:0"),
            self._claim("worker:tag:3"),
            self._claim("tag_extractor"),
            self._claim("format-convert:lib"),
        ]
        mock_db.app.list_vram_promises.return_value = []
        mock_db.app.remove_claims.return_value = 0
        with patch.object(worker_service, "_fill_pool"), patch.object(worker_service, "_start_pool_checks"):
            worker_service.start_all_workers()

        requests = [call.args[0] for call in mock_db.app.remove_claims.call_args_list]
        assert requests[0].worker_ids == ("worker:tag:0", "worker:tag:3")
        assert requests[0].stale_workers_before_ms is None

    @pytest.mark.spec("20261222-034755-a-song-is-worked-on-by-one-background-worker-at-a-time-and-pending-work-")
    @pytest.mark.proves("A claim whose worker died or whose lease ran out is taken over")
    def test_a_worker_that_had_to_be_terminated_has_its_claims_released(self, worker_service, mock_db):
        stubborn = MagicMock()
        stubborn.worker_id = "worker:tag:0"
        stubborn.is_alive.side_effect = [True, False, False, False]
        polite = MagicMock()
        polite.worker_id = "worker:tag:1"
        polite.is_alive.return_value = False
        worker_service._workers = [stubborn, polite]
        mock_db.app.list_vram_promises.return_value = []

        worker_service.stop_all_workers(timeout_sec=0.0)

        stubborn.terminate.assert_called_once()
        released = [call.args[0].worker_ids for call in mock_db.app.remove_claims.call_args_list]
        assert released == [("worker:tag:0",), ("worker:tag:1",)]


class TestAddRemoveWorkers:
    """Tests for add_workers() and remove_workers() dynamic scaling methods."""

    @pytest.mark.spec("20261225-230708-workers-that-a-person-stopped-or-paused-are-not-started-again-by-themsel")
    @pytest.mark.proves(
        "Workers that a person stopped or paused, or that failed for good, are not started again by themselves."
    )
    def test_scaling_down_does_not_bring_the_removed_workers_back(self, worker_service):
        """Spec: lowering tagger_worker_count must leave fewer workers running. Each stopped
        worker's exit reaches the health monitor as a death; a restart scheduled for it would swap a
        new worker into the pool, and remove_workers would fail with "list.remove(x): x not in
        list".
        """
        mock_workers = [MagicMock() for _ in range(4)]
        for i, mw in enumerate(mock_workers):
            mw.worker_id = f"worker:tag:{i}"
            mw.is_alive.return_value = False
            # The exit is reported while remove_workers is still running.
            mw.stop.side_effect = lambda wid=mw.worker_id: worker_service.on_status_change(
                wid, "healthy", "dead", MagicMock(consecutive_misses=0)
            )
        worker_service._workers = list(mock_workers)

        with patch("threading.Timer") as timer:
            worker_service.remove_workers(3)

        timer.assert_not_called()  # no restart scheduled for the removed workers
        assert worker_service._workers == [mock_workers[0]]
        assert worker_service._pending_restart_timers == {}
        assert worker_service._removing == set()  # a later worker:tag:N may restart normally

    @pytest.mark.spec("20261225-230708-workers-that-a-person-stopped-or-paused-are-not-started-again-by-themsel")
    @pytest.mark.proves(
        "Workers that a person stopped or paused, or that failed for good, are not started again by themselves."
    )
    def test_a_removed_workers_pending_restart_is_cancelled(self, worker_service):
        mock_workers = [MagicMock() for _ in range(2)]
        for i, mw in enumerate(mock_workers):
            mw.worker_id = f"worker:tag:{i}"
            mw.is_alive.return_value = False
        worker_service._workers = list(mock_workers)
        pending = MagicMock()
        worker_service._pending_restart_timers["worker:tag:1"] = pending

        worker_service.remove_workers(1)

        pending.cancel.assert_called_once()
        assert "worker:tag:1" not in worker_service._pending_restart_timers

    @pytest.mark.spec("20261221-073411-stopping-a-worker-waits-then-terminates-then-kills")
    @pytest.mark.proves("A worker that cannot be killed stays in the pool with its claims")
    @patch("nomarr.services.worker_system_svc.main.release_worker_promises")
    @patch("nomarr.services.worker_system_svc.main.release_claims_for_worker")
    def test_remove_workers_keeps_worker_tracked_if_force_stop_fails(
        self, mock_release_claims, mock_release_promises, worker_service
    ):
        """A worker still alive after terminate/kill remains tracked with resources intact."""
        mock_workers = [MagicMock() for _ in range(2)]
        for i, worker in enumerate(mock_workers):
            worker.worker_id = f"worker_{i}"
            worker.is_alive.return_value = True
        worker_service._workers = list(mock_workers)

        worker_service.remove_workers(1)

        worker = mock_workers[1]
        worker.stop.assert_called_once()
        worker.terminate.assert_called_once()
        worker.kill.assert_called_once()
        assert worker in worker_service._workers
        mock_release_claims.assert_not_called()
        mock_release_promises.assert_not_called()
        worker_service.health_monitor.unregister_component.assert_not_called()

    @pytest.mark.spec("20261221-073411-stopping-a-worker-waits-then-terminates-then-kills")
    @pytest.mark.proves("A worker that cannot be killed stays in the pool with its claims")
    @patch("nomarr.services.worker_system_svc.main.release_worker_promises")
    def test_stop_all_workers_keeps_worker_tracked_if_kill_fails(self, mock_release_promises, worker_service):
        """Spec: on stop-all, a worker still alive after kill stays in the pool with its promises and registration."""
        mock_workers = [MagicMock() for _ in range(2)]
        for i, worker in enumerate(mock_workers):
            worker.worker_id = f"worker_{i}"
            worker.is_alive.return_value = i == 1
        worker_service._workers = list(mock_workers)

        worker_service.stop_all_workers(timeout_sec=0.0)

        stuck = mock_workers[1]
        stuck.terminate.assert_called_once()
        stuck.kill.assert_called_once()
        assert worker_service._workers == [stuck]
        mock_release_promises.assert_called_once_with(worker_service.db, "worker_0")
        worker_service.health_monitor.unregister_component.assert_called_once_with("worker_0")

    @pytest.mark.spec("20261225-230708-workers-that-a-person-stopped-or-paused-are-not-started-again-by-themsel")
    @pytest.mark.proves(
        "Workers that a person stopped or paused, or that failed for good, are not started again by themselves."
    )
    @patch(
        "nomarr.services.worker_system_svc.worker_death_ops.release_worker_promises",
    )
    @patch(
        "nomarr.services.worker_system_svc.worker_death_ops.release_claims_for_worker",
    )
    def test_shutting_down_gates_restart_in_handle_worker_death(
        self, mock_release_claims, mock_release_promises, worker_service
    ):
        """When _shutting_down is True, _handle_worker_death returns without restart."""
        worker_service._shutting_down = True
        worker_service.on_status_change("worker_0", "healthy", "dead", StatusChangeContext())
        # Verify no restart-related DB calls since we return early
        assert worker_service.db.app.get_worker_restart_policy.call_count == 0

    @pytest.mark.spec("20261225-230708-workers-that-a-person-stopped-or-paused-are-not-started-again-by-themsel")
    @pytest.mark.proves(
        "Workers that a person stopped or paused, or that failed for good, are not started again by themselves."
    )
    def test_shutting_down_gates_restart_in_restart_worker(self, worker_service):
        """When _shutting_down is True, _restart_worker skips restart."""
        worker_service._shutting_down = True
        dead = MagicMock()
        dead.worker_id = "worker:tag:0"
        worker_service._workers = [dead]
        worker_service._restart_worker("worker:tag:0")
        # Verify no worker was created
        assert worker_service._workers == [dead]


@pytest.mark.spec("20261224-131634-analysis-keeps-running-unattended-with-as-many-workers-as-the-machine-ha")
@pytest.mark.proves(
    "A worker that dies, or cannot be started again, is restarted after a growing pause or shown as failed."
)
def test_a_restart_that_fails_is_handled_as_another_death(worker_service):
    """A worker whose restart fails gets the restart policy again: a retry after backoff, or a failed state."""
    dead = MagicMock()
    dead.worker_id = "worker:tag:1"
    dead.is_alive.return_value = False
    worker_service._workers = [dead]
    with (
        patch.object(worker_service, "is_worker_system_enabled", return_value=True),
        patch(
            "nomarr.services.workers.discovery_worker.create_discovery_worker",
            side_effect=RuntimeError("spawn failed"),
        ),
        patch.object(worker_service, "_handle_worker_death") as death,
    ):
        worker_service._restart_worker("worker:tag:1")

    death.assert_called_once_with("worker:tag:1")


@pytest.mark.spec("20261224-131634-analysis-keeps-running-unattended-with-as-many-workers-as-the-machine-ha")
@pytest.mark.proves(
    "A worker that dies, or cannot be started again, is restarted after a growing pause or shown as failed."
)
@patch("nomarr.services.worker_system_svc.worker_death_ops.release_worker_promises")
@patch(
    "nomarr.services.worker_system_svc.worker_death_ops.release_claims_for_worker",
    side_effect=RuntimeError("database unavailable"),
)
def test_a_database_outage_during_a_death_still_schedules_the_restart(
    _mock_release_claims, _mock_release_promises, worker_service, mock_db
):
    """The pool must not stay empty because the death handler could not reach the database."""
    mock_db.app.get_worker_restart_policy = MagicMock(side_effect=RuntimeError("database unavailable"))
    mock_db.app.record_worker_restart = MagicMock(side_effect=RuntimeError("database unavailable"))

    with patch("threading.Timer") as mock_timer_class:
        worker_service.on_status_change("worker_1", "healthy", "dead", StatusChangeContext())

        mock_timer_class.return_value.start.assert_called_once()
    assert "worker_1" in worker_service._pending_restart_timers


_DEATH_OPS = "nomarr.services.worker_system_svc.worker_death_ops"
_MAIN = "nomarr.services.worker_system_svc.main"
_HELD_WHILE_ALIVE = "Its claims and memory promises are still in use while the process exists."


def _process(worker_id: str = "worker:tag:0", alive: bool = True) -> MagicMock:
    """A worker process that stays alive until a test makes it exit."""
    worker = MagicMock()
    worker.worker_id = worker_id
    worker.is_alive.return_value = alive
    return worker


def _exits(worker: MagicMock) -> None:
    worker.is_alive.return_value = False


@pytest.fixture
def releases():
    """Every release of a claim or a reservation, whichever path makes it."""
    released = MagicMock()
    with (
        patch(f"{_DEATH_OPS}.release_claims_for_worker", released.claims),
        patch(f"{_DEATH_OPS}.release_worker_promises", released.promises),
        patch(f"{_MAIN}.release_claims_for_worker", released.claims),
        patch(f"{_MAIN}.release_worker_promises", released.promises),
    ):
        released.claims.return_value = 0
        yield released


@pytest.fixture
def timers():
    with patch("threading.Timer") as timer:
        yield timer


def _fire(timers: MagicMock) -> None:
    """Run the callback of the newest timer."""
    _delay, callback = timers.call_args.args
    callback(*timers.call_args.kwargs["args"])


@pytest.mark.spec("20261221-073411-stopping-a-worker-waits-then-terminates-then-kills")
@pytest.mark.proves(_HELD_WHILE_ALIVE)
@pytest.mark.parametrize("old_status", ["unhealthy", "recovering", "pending"])
def test_a_silent_worker_keeps_its_claims_until_its_process_has_exited(
    old_status, worker_service, mock_db, releases, timers
):
    """Missed heartbeats, a recovery timeout and a startup timeout only start the recovery."""
    worker = _process()
    worker.kill.side_effect = lambda: _exits(worker)
    worker_service._workers = [worker]

    worker_service.on_status_change("worker:tag:0", old_status, "dead", StatusChangeContext())

    assert releases.mock_calls == []
    mock_db.app.record_worker_restart.assert_not_called()
    worker.join.assert_not_called()  # the health monitor's thread does not wait

    _fire(timers)

    worker.kill.assert_called_once()
    releases.claims.assert_called_once_with(mock_db, "worker:tag:0")
    releases.promises.assert_called_once_with(mock_db, "worker:tag:0")
    mock_db.app.record_worker_restart.assert_called_once_with("worker:tag:0")
    assert timers.call_args.args[1] == worker_service._restart_worker


@pytest.mark.spec("20261227-061017-a-worker-that-cannot-be-killed-is-reported-and-tried-again-later")
@pytest.mark.proves("is shown and logged as needing attention, and is tried again later")
@patch("nomarr.services.workers.discovery_worker.create_discovery_worker")
def test_a_worker_that_cannot_be_killed_is_reported_and_tried_again_later(
    create, worker_service, mock_db, releases, timers
):
    worker = _process()
    worker_service._workers = [worker]
    worker_service.health_monitor.get_all_statuses.return_value = {"worker:tag:0": "dead"}

    worker_service.on_status_change("worker:tag:0", "unhealthy", "dead", StatusChangeContext())
    _fire(timers)
    first_wait = timers.call_args.args[0]
    _fire(timers)
    worker_service._restart_worker("worker:tag:0")

    assert releases.mock_calls == []
    create.assert_not_called()
    assert worker_service._workers == [worker]
    assert 0 < first_wait < timers.call_args.args[0]
    assert worker_service.get_workers_status()["workers"][0]["status"] == "stuck"

    _exits(worker)
    _fire(timers)

    releases.claims.assert_called_once_with(mock_db, "worker:tag:0")
    assert timers.call_args.args[1] == worker_service._restart_worker


@pytest.mark.spec("20261221-073411-stopping-a-worker-waits-then-terminates-then-kills")
@pytest.mark.proves(_HELD_WHILE_ALIVE)
@pytest.mark.parametrize("stop", ["stop all", "scale down"])
def test_a_worker_that_survives_being_stopped_is_released_and_dropped_once_it_exits(
    stop, worker_service, mock_db, releases, timers
):
    """Its death is reported while it is being stopped and still runs."""
    worker = _process()
    worker.stop.side_effect = lambda: worker_service.on_status_change(
        "worker:tag:0", "healthy", "dead", StatusChangeContext()
    )
    worker_service._workers = [worker]
    mock_db.app.list_vram_promises.return_value = []

    if stop == "stop all":
        worker_service.stop_all_workers(timeout_sec=0.0)
    else:
        worker_service.remove_workers(1)

    assert releases.mock_calls == []
    assert worker_service._workers == [worker]

    _exits(worker)
    _fire(timers)

    releases.claims.assert_called_once_with(mock_db, "worker:tag:0")
    releases.promises.assert_called_once_with(mock_db, "worker:tag:0")
    assert worker_service._workers == []
    worker_service.health_monitor.unregister_component.assert_called_once_with("worker:tag:0")
    mock_db.app.record_worker_restart.assert_not_called()
