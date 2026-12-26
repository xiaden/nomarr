"""Main WorkerSystemService class — assembles mixins into the public interface."""

from __future__ import annotations

import itertools
import logging
import threading
import time
from multiprocessing import Event, Pipe
from typing import TYPE_CHECKING, Any

from nomarr.components.ml.resources.ml_vram_coordinator_comp import release_worker_promises
from nomarr.components.platform.resource_monitor_comp import check_nvidia_gpu_capability
from nomarr.components.workers.worker_discovery_comp import (
    cleanup_stale_claims,
    release_claims_for_worker,
    release_claims_of_discovery_pool,
)
from nomarr.helpers.constants.text_search import VIBE_BACKFILL_WORKER_ID
from nomarr.helpers.constants.worker_limits import (
    DISCOVERY_WORKER_ID_PREFIX,
    PROMOTION_INTERVAL_S,
    WORKER_STOP_TIMEOUT_S,
)
from nomarr.helpers.dto.health_dto import (
    ComponentLifecycleHandler,
    ComponentStatus,
    StatusChangeContext,
)
from nomarr.helpers.time_helper import internal_s
from nomarr.services.workers.discovery_worker import (
    DiscoveryWorker,
    create_discovery_worker,
)

from ._helpers import DEFAULT_HEARTBEAT_TIMEOUT_MS, DEFAULT_WORKER_POLICY, WORKER_STAGGER_DELAY_S
from .pool_size_ops import PoolSizeOpsMixin
from .worker_death_ops import WorkerDeathOpsMixin

if TYPE_CHECKING:
    from nomarr.helpers.dto.processing_dto import ProcessorConfig
    from nomarr.persistence.db import Database
    from nomarr.services.health_monitor_svc import HealthMonitorService
    from nomarr.services.pipeline_svc import LibraryPipelineService

logger = logging.getLogger(__name__)


class WorkerSystemService(WorkerDeathOpsMixin, PoolSizeOpsMixin, ComponentLifecycleHandler):
    """Manage discovery workers: how many run, their restarts and their end."""

    def __init__(
        self,
        db: Database,
        processor_config: ProcessorConfig,
        pipeline_svc: LibraryPipelineService,
        health_monitor: HealthMonitorService | None = None,
        worker_limit: int | None = None,
        default_enabled: bool = True,
    ) -> None:
        """Initialize worker system service.

        ``worker_limit`` is the most workers that may run; None runs as many as the machine has room for.
        """
        PoolSizeOpsMixin.__init__(self)
        self.db = db
        self.processor_config = processor_config
        self.pipeline_svc = pipeline_svc
        self.health_monitor = health_monitor
        self.worker_limit = worker_limit
        self.default_enabled = default_enabled
        if self.health_monitor is not None:
            self.health_monitor.set_pipeline_callback(self._on_analysis_complete)
            self.health_monitor.set_idle_callback(self._on_worker_idle)
        # Postgres: extract URL from Database._url (kept as _db_hosts for mixin compat)
        self._db_hosts: str = db._url  # full PostgreSQL URL
        self._db_password: str = ""
        self._workers: list[DiscoveryWorker] = []
        # Held by whatever changes the pool: start, stop, a new limit, a size check, a restart.
        self._pool_lock = threading.RLock()
        self._shutting_down: bool = False
        # Workers being scaled down on purpose: their exit is not a death to restart.
        self._removing: set[str] = set()
        # Workers that died too often and are not restarted; they stay in the pool, so the status shows them.
        self._failed: set[str] = set()
        self._started = False
        self._worker_enabled: bool = default_enabled
        self._pending_restart_timers: dict[str, threading.Timer] = {}
        self._healthy_reset_timers: dict[str, threading.Timer] = {}
        # The worker object that last reported idle, by worker id. Kept as the object, not the id alone: a restarted
        # worker has the same id and is a new object, so it counts as busy until it reports idle itself.
        # Written by the health monitor's thread, read by any thread asking ``is_analysis_active``.
        self._idle_workers: dict[str, DiscoveryWorker] = {}
        self._idle_lock = threading.Lock()
        self._promotion_suppressed: bool = False
        # New vectors move to the indexed part on one thread; a request made meanwhile adds one more round.
        self._promotion_lock = threading.Lock()
        self._promotion_running = False
        self._promotion_wanted = False
        self._promoted_at = internal_s().value

    # ------------------- ComponentLifecycleHandler Protocol ------------------

    def on_status_change(
        self,
        component_id: str,
        old_status: ComponentStatus,
        new_status: ComponentStatus,
        context: StatusChangeContext,
    ) -> None:
        """Handle a health-monitor status transition for a worker."""
        logger.debug(
            "[WorkerSystemService] %s: %s -> %s (misses=%d)",
            component_id,
            old_status,
            new_status,
            context.consecutive_misses,
        )
        if new_status == "dead":
            self._handle_worker_death(component_id)
        elif new_status == "unhealthy":
            logger.warning(
                "[WorkerSystemService] Worker %s unhealthy (%d misses)", component_id, context.consecutive_misses
            )
        elif new_status == "healthy" and old_status == "pending":
            self._schedule_restart_count_reset(component_id)

    def _on_analysis_complete(self) -> None:
        """A library has no song left to analyse: do what comes next, off the health monitor's thread."""

        def run() -> None:
            try:
                self.pipeline_svc.continue_pipeline()
            except Exception:
                logger.warning("[WorkerSystemService] Could not start the step after analysis", exc_info=True)

        threading.Thread(target=run, daemon=True, name="PipelineNext").start()

    def _on_worker_idle(self, worker_id: str, is_idle: bool) -> None:
        """Handle idle/active state transitions from worker processes (called on the health monitor's thread).

        When all workers report idle and promotion hasn't been suppressed, the vectors made since the last
        promotion (see ``promote_new_songs``) are promoted.
        """
        worker = next((w for w in list(self._workers) if w.worker_id == worker_id), None)
        with self._idle_lock:
            if is_idle and worker is not None:
                self._idle_workers[worker_id] = worker
            else:
                self._idle_workers.pop(worker_id, None)
        if not is_idle:
            self._promotion_suppressed = False
        if not self._workers:
            return
        if not self.is_analysis_active() and not self._promotion_suppressed:
            self._promotion_suppressed = True
            logger.info("[WorkerSystemService] All workers idle — dispatching vector promotion")
            self._dispatch_promotion()

    def is_analysis_active(self) -> bool:
        """Whether any worker that is running has not reported idle (it has, or may have, songs to analyse)."""
        with self._idle_lock:
            idle = dict(self._idle_workers)
        return any(w.is_alive() and idle.get(w.worker_id) is not w for w in list(self._workers))

    def _forget_idle(self, worker_id: str) -> None:
        """A worker was started or removed: whatever it reported before no longer holds."""
        with self._idle_lock:
            self._idle_workers.pop(worker_id, None)

    def promote_new_songs(self) -> None:
        """While songs are analysed, promote the new vectors every ``PROMOTION_INTERVAL_S``.

        Similar songs, the library map and search by description read promoted vectors only, and a first
        analysis can run for hours before a worker is idle.
        """
        if self.is_analysis_active() and internal_s().value - self._promoted_at >= PROMOTION_INTERVAL_S:
            self._dispatch_promotion()

    def _dispatch_promotion(self) -> None:
        """Promote every waiting vector on a daemon thread; if one is at it, it goes round once more."""
        with self._promotion_lock:
            self._promotion_wanted = True
            self._promoted_at = internal_s().value
            if self._promotion_running:
                return
            self._promotion_running = True
        threading.Thread(target=self._promote_until_done, daemon=True, name="VecPromo-System").start()

    def _promote_until_done(self) -> None:
        from nomarr.workflows.platform.idle_promotion_vectors_wf import (
            idle_promotion_vectors_workflow as run_promotion,
        )

        while True:
            with self._promotion_lock:
                if not self._promotion_wanted:
                    self._promotion_running = False
                    return
                self._promotion_wanted = False
            try:
                promoted = run_promotion(self.db, "worker_system", str(self.processor_config.models_dir))
                logger.info("[WorkerSystemService] Vector promotion complete: %d promoted", promoted)
            except Exception:
                logger.exception("[WorkerSystemService] Vector promotion failed")

    # ---------------------------- Control Methods ----------------------------

    def is_worker_system_enabled(self) -> bool:
        """Return whether the worker system is globally enabled (cached)."""
        return self._worker_enabled

    # ---------------------------- Worker Lifecycle ----------------------------

    def start_all_workers(self) -> None:
        """Start as many workers as the machine has room for, and keep watching that room."""
        with self._pool_lock:
            if self._started:
                logger.debug("[WorkerSystemService] Workers already started")
                return
            if not self.is_worker_system_enabled():
                logger.info("[WorkerSystemService] Worker system disabled, not starting")
                return
            self._shutting_down = False  # a start after stop_all_workers restarts dead workers again
            # No pool worker runs yet and a new one is a new process: a claim under a pool id is left by one that
            # was killed, however recently its health row was written.
            removed_claims = release_claims_of_discovery_pool(self.db) + self.cleanup_stale_claims()
            if removed_claims > 0:
                logger.info("[WorkerSystemService] Cleaned up %d stale claim(s) from previous session", removed_claims)
            # No worker runs yet: promises left by an earlier run would take room from this one.
            for worker_id in {p.worker_id for p in self.db.app.list_vram_promises()} - {VIBE_BACKFILL_WORKER_ID}:
                release_worker_promises(self.db, worker_id)
            self._fill_pool()
            self._started = True
            self._start_pool_checks()

    def _spawn_worker(self, index: int) -> DiscoveryWorker:
        parent_conn, child_conn = Pipe(duplex=False)
        worker = create_discovery_worker(
            worker_index=index,
            db_hosts=self._db_hosts,
            db_password=self._db_password,
            processor_config=self.processor_config,
            stop_event=Event(),
            health_pipe=child_conn,
            prefer_gpu=check_nvidia_gpu_capability(),
        )
        self._forget_idle(worker.worker_id)
        self._failed.discard(worker.worker_id)
        worker.start()
        self._workers.append(worker)
        child_conn.close()
        if self.health_monitor:
            self.health_monitor.register_component(
                component_id=worker.worker_id,
                handler=self,
                pipe_conn=parent_conn,
                policy=DEFAULT_WORKER_POLICY,
            )
        return worker

    def stop_all_workers(self, timeout_sec: float = 10.0) -> None:
        """Stop all worker processes gracefully."""
        # Before the lock: whatever holds it (a start, a size check, a restart) stops adding workers.
        self._shutting_down = True
        self._pool_check_stop.set()
        with self._pool_lock:
            self._stop_all_workers_locked(timeout_sec)

    def _stop_all_workers_locked(self, timeout_sec: float) -> None:
        if not self._workers:
            self._started = False
            logger.debug("[WorkerSystemService] No workers to stop")
            return
        logger.info("[WorkerSystemService] Stopping %d worker(s)", len(self._workers))
        for component_id, timer in list(self._pending_restart_timers.items()):
            timer.cancel()
            logger.debug("[WorkerSystemService] Cancelled pending restart timer for %s", component_id)
        self._pending_restart_timers.clear()
        for timer in self._healthy_reset_timers.values():
            timer.cancel()
        self._healthy_reset_timers.clear()
        for worker in self._workers:
            worker.stop()
        terminated: set[str] = set()
        for worker in self._workers:
            worker.join(timeout=timeout_sec)
            if worker.is_alive():
                terminated.add(worker.worker_id)
                logger.warning(
                    "[WorkerSystemService] Worker %s (pid=%s) did not stop gracefully, terminating",
                    worker.worker_id,
                    worker.pid,
                )
                worker.terminate()
                worker.join(timeout=1.0)
                if worker.is_alive():
                    logger.error(
                        "[WorkerSystemService] Worker %s (pid=%s) still alive after terminate(), force killing",
                        worker.worker_id,
                        worker.pid,
                    )
                    worker.kill()
                    worker.join(timeout=0.5)
        stopped = [worker for worker in self._workers if not worker.is_alive()]
        live = [worker for worker in self._workers if worker.is_alive()]
        for worker in live:
            logger.error(
                "[WorkerSystemService] Worker %s (pid=%s) remains alive after kill; keeping it tracked",
                worker.worker_id,
                worker.pid,
            )
        if self.health_monitor:
            for worker in stopped:
                self.health_monitor.unregister_component(worker.worker_id)
        for worker in stopped:
            self._forget_idle(worker.worker_id)
            self._failed.discard(worker.worker_id)
            try:
                if worker.worker_id in terminated:
                    # A worker that had to be killed left its songs claimed, and nothing else will free them.
                    release_claims_for_worker(self.db, worker.worker_id)
                release_worker_promises(self.db, worker.worker_id)
            except Exception:
                logger.warning(
                    "[WorkerSystemService] Failed to release resources of worker %s",
                    worker.worker_id,
                    exc_info=True,
                )
        self._workers = live
        self._started = bool(live)
        if live:
            logger.warning("[WorkerSystemService] %d worker(s) could not be stopped", len(live))
        else:
            logger.info("[WorkerSystemService] All workers stopped")

    def add_workers(self, count: int) -> None:
        """Start ``count`` more workers, whatever room there is (see ``set_worker_limit`` for the choice)."""
        with self._pool_lock:
            taken = {worker.worker_id for worker in self._workers}
            free = (index for index in itertools.count() if f"{DISCOVERY_WORKER_ID_PREFIX}{index}" not in taken)
            for started in range(count):
                if started > 0:
                    time.sleep(WORKER_STAGGER_DELAY_S)
                if self._shutting_down:
                    return
                worker = self._spawn_worker(next(free))
                logger.info(
                    "[WorkerSystemService] Started %s (pid=%s); %d worker(s) run",
                    worker.worker_id,
                    worker.pid,
                    len(self._workers),
                )

    def remove_workers(self, count: int) -> None:
        """Stop ``count`` workers for good: those that do not run first, then the newest."""
        with self._pool_lock:
            self._remove_workers_locked(count)

    def _remove_workers_locked(self, count: int) -> None:
        logger.info("[WorkerSystemService] Removing %d worker(s) from pool of %d", count, len(self._workers))
        workers_to_remove = sorted(self._workers, key=lambda worker: not worker.is_alive())[-count:]
        # Mark them first: the health monitor sees each exit as a death, and without
        # this the death handler restarted them (and replaced them in the pool).
        for worker in workers_to_remove:
            self._removing.add(worker.worker_id)
            pending = self._pending_restart_timers.pop(worker.worker_id, None)
            if pending is not None:
                pending.cancel()
        for worker in workers_to_remove:
            worker.stop()
        for worker in workers_to_remove:
            worker.join(timeout=WORKER_STOP_TIMEOUT_S)
            if worker.is_alive():
                logger.warning(
                    "[WorkerSystemService] Worker %s (pid=%s) did not stop gracefully during scale-down, terminating",
                    worker.worker_id,
                    worker.pid,
                )
                worker.terminate()
                worker.join(timeout=1.0)
                if worker.is_alive():
                    logger.error(
                        "[WorkerSystemService] Worker %s (pid=%s) still alive after terminate(), force killing",
                        worker.worker_id,
                        worker.pid,
                    )
                    worker.kill()
                    worker.join(timeout=0.5)

        stopped_workers = [worker for worker in workers_to_remove if not worker.is_alive()]
        live_workers = [worker for worker in workers_to_remove if worker.is_alive()]
        for worker in live_workers:
            logger.error(
                "[WorkerSystemService] Worker %s (pid=%s) remains alive after forced scale-down; keeping it tracked",
                worker.worker_id,
                worker.pid,
            )
        if self.health_monitor:
            for worker in stopped_workers:
                try:
                    self.health_monitor.unregister_component(worker.worker_id)
                except Exception:
                    logger.warning(
                        "[WorkerSystemService] Failed to unregister worker %s from health monitor",
                        worker.worker_id,
                        exc_info=True,
                    )
        for worker in stopped_workers:
            self._forget_idle(worker.worker_id)
            self._failed.discard(worker.worker_id)
            try:
                release_claims_for_worker(self.db, worker.worker_id)
                release_worker_promises(self.db, worker.worker_id)
            except Exception:
                logger.warning(
                    "[WorkerSystemService] Failed to release resources for scaled-down worker %s",
                    worker.worker_id,
                    exc_info=True,
                )
            if worker in self._workers:
                self._workers.remove(worker)
            self._removing.discard(worker.worker_id)
        for worker in live_workers:
            self._removing.discard(worker.worker_id)  # still running and still tracked
        logger.info(
            "[WorkerSystemService] Removed %d worker(s), remaining=%d",
            len(stopped_workers),
            len(self._workers),
        )

    def get_worker_count(self) -> int:
        """Return the current number of workers in the pool."""
        return len(self._workers)

    def is_running(self) -> bool:
        """Whether the pool is started, also while it has no living worker (one waits for its restart or for RAM)."""
        return self._started

    # ---------------------------- Status Methods ----------------------------

    def get_workers_status(self) -> dict[str, Any]:
        """Get worker-system status."""
        alive_workers = [worker for worker in self._workers if worker.is_alive()]
        statuses = self.health_monitor.get_all_statuses() if self.health_monitor else {}
        return {
            "enabled": self.is_worker_system_enabled(),
            "started": self._started,
            "worker_count": len(self._workers) if self.worker_limit is None else self.worker_limit,
            "running": len(alive_workers),
            "size_reason": self._pool_reason,
            "workers": [
                {
                    "id": worker.worker_id,
                    "pid": worker.pid,
                    "alive": worker.is_alive(),
                    "status": statuses.get(worker.worker_id, "pending"),
                }
                for worker in self._workers
            ],
        }

    # ---------------------------- Claim Cleanup ----------------------------

    def cleanup_stale_claims(self) -> int:
        """Remove stale or orphaned worker claims."""
        return cleanup_stale_claims(self.db, DEFAULT_HEARTBEAT_TIMEOUT_MS)
