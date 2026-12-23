"""Mixin for worker death handling, restart policy, and drain logic."""

from __future__ import annotations

import logging
import threading
from multiprocessing import Event, Pipe
from typing import TYPE_CHECKING, cast

from nomarr.components.ml.resources.ml_vram_coordinator_comp import release_worker_promises
from nomarr.components.workers import should_restart_worker
from nomarr.components.workers.worker_discovery_comp import release_claims_for_worker

from ._helpers import DEFAULT_WORKER_POLICY

if TYPE_CHECKING:
    from nomarr.components.ml.resources.ml_tier_selection_comp import TierSelection
    from nomarr.helpers.dto.health_dto import ComponentLifecycleHandler
    from nomarr.helpers.dto.processing_dto import ProcessorConfig
    from nomarr.persistence.db import Database
    from nomarr.services.health_monitor_svc import HealthMonitorService
    from nomarr.services.workers.discovery_worker import DiscoveryWorker

logger = logging.getLogger(__name__)

# A worker must stay healthy this long before its crash count is forgiven.
HEALTHY_UPTIME_BEFORE_RESET_S = 300.0


class WorkerDeathOpsMixin:
    """Mixin for worker death handling, restart decisions, and drain/restart logic.

    Requires the host class to provide:
    - ``self.db`` (Database)
    - ``self.processor_config`` (ProcessorConfig)
    - ``self.health_monitor`` (HealthMonitorService | None)
    - ``self._workers`` (list[DiscoveryWorker])
    - ``self._shutting_down`` (bool)
    - ``self._removing`` (set[str]: workers being scaled down on purpose)
    - ``self._pending_restart_timers`` (dict[str, threading.Timer])
    - ``self._db_hosts`` (str)
    - ``self._db_password`` (str)
    - ``self._tier_selection`` (TierSelection | None)
    - ``self.is_worker_system_enabled()`` (bool)
    """

    db: Database
    processor_config: ProcessorConfig
    health_monitor: HealthMonitorService | None
    _workers: list[DiscoveryWorker]
    _shutting_down: bool
    _removing: set[str]
    _pending_restart_timers: dict[str, threading.Timer]
    _healthy_reset_timers: dict[str, threading.Timer]
    _db_hosts: str
    _db_password: str
    _tier_selection: TierSelection | None

    def is_worker_system_enabled(self) -> bool:
        """Stub — implemented by the main class."""
        raise NotImplementedError

    def _reset_restart_count(self, component_id: str) -> None:
        """Reset the restart counter once a worker has confirmed healthy after starting.

        A worker that starts and runs successfully should not carry forward crash
        counts from earlier sessions or restart cycles.
        """
        try:
            self.db.app.reset_worker_restart_count(component_id)
            logger.info("[WorkerSystemService] Reset restart count for %s (worker confirmed healthy)", component_id)
        except Exception:
            logger.warning("[WorkerSystemService] Failed to reset restart count for %s", component_id, exc_info=True)

    def _schedule_restart_count_reset(self, component_id: str) -> None:
        """Reset the crash count only after the worker has stayed up for a while.

        A worker that reports healthy and then crashes seconds later (a crash
        loop) must keep its count, or the restart limit can never stop it.
        """
        previous = self._healthy_reset_timers.pop(component_id, None)
        if previous is not None:
            previous.cancel()
        timer = threading.Timer(HEALTHY_UPTIME_BEFORE_RESET_S, self._reset_restart_count, args=(component_id,))
        timer.daemon = True
        self._healthy_reset_timers[component_id] = timer
        timer.start()

    def _handle_worker_death(self, component_id: str) -> None:
        pending_reset = self._healthy_reset_timers.pop(component_id, None)
        if pending_reset is not None:
            pending_reset.cancel()
        try:
            released_count = release_claims_for_worker(self.db, component_id)
        except Exception:
            # The database may be down; the replacement worker must still be scheduled below.
            released_count = 0
            logger.warning(
                "[WorkerSystemService] Failed to release claims of dead worker %s", component_id, exc_info=True
            )
        if released_count:
            logger.info(
                "[WorkerSystemService] Released %d claim(s) for dead worker %s - files will be reprocessed",
                released_count,
                component_id,
            )
        try:
            release_worker_promises(self.db, component_id)
        except Exception:
            logger.warning(
                "[WorkerSystemService] Failed to release VRAM promises for dead worker %s", component_id, exc_info=True
            )
        if self._shutting_down:
            logger.info("[WorkerSystemService] Worker %s stopped gracefully, not restarting", component_id)
            return
        if component_id in self._removing:
            logger.info("[WorkerSystemService] Worker %s stopped for scale-down, not restarting", component_id)
            return
        existing_timer = self._pending_restart_timers.pop(component_id, None)
        if existing_timer:
            existing_timer.cancel()
            logger.debug("[WorkerSystemService] Cancelled existing restart timer for %s", component_id)
        try:
            restart_state = self.db.app.get_worker_restart_policy(component_id)
        except Exception:
            # A database outage is not the worker's fault: treat it as a first death and restart it,
            # or the pool would stay empty with nothing left to retry.
            logger.warning("[WorkerSystemService] Could not read the restart policy of %s", component_id, exc_info=True)
            restart_state = None
        restart_count = restart_state.restart_count if restart_state is not None else 0
        last_restart_wall_ms = restart_state.last_restart_wall_ms if restart_state is not None else None
        decision = should_restart_worker(restart_count, last_restart_wall_ms)
        logger.info(
            "[WorkerSystemService] Restart decision for %s: %s (reason: %s)",
            component_id,
            decision.action,
            decision.reason,
        )
        if decision.action == "restart":
            try:
                self.db.app.record_worker_restart(component_id)
            except Exception:
                logger.warning("[WorkerSystemService] Could not record the restart of %s", component_id, exc_info=True)
            timer = threading.Timer(decision.backoff_seconds, self._restart_worker, args=(component_id,))
            self._pending_restart_timers[component_id] = timer
            timer.start()
            return
        if self.health_monitor:
            self.health_monitor.set_failed(component_id)
        failure_reason = decision.failure_reason or "Restart limit exceeded"
        try:
            self.db.app.mark_worker_restart_failed(component_id, failure_reason)
        except Exception:
            logger.warning("[WorkerSystemService] Could not persist the failure of %s", component_id, exc_info=True)
        logger.error(
            "[WorkerSystemService] Worker %s marked as permanently failed: %s", component_id, decision.failure_reason
        )

    def _drain_old_worker(self, worker: DiscoveryWorker, timeout: float) -> None:
        worker.join(timeout=timeout)
        if worker.is_alive():
            logger.warning(
                "[WorkerSystemService] Old worker %s (pid=%s) still alive before restart, terminating",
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

    def _restart_worker(self, component_id: str) -> None:
        from nomarr.services.workers.discovery_worker import create_discovery_worker

        self._pending_restart_timers.pop(component_id, None)
        if self._shutting_down:
            logger.info("[WorkerSystemService] Skipping restart for %s (shutdown in progress)", component_id)
            return
        if component_id in self._removing:
            logger.info("[WorkerSystemService] Skipping restart for %s (scaled down)", component_id)
            return
        if not self.is_worker_system_enabled():
            logger.info("[WorkerSystemService] Skipping restart for %s (worker system disabled)", component_id)
            return
        try:
            worker_index = int(component_id.split(":")[-1])
        except ValueError, IndexError:
            logger.exception("[WorkerSystemService] Invalid component_id format: %s", component_id)
            return

        logger.info("[WorkerSystemService] Restarting worker %d", worker_index)
        try:
            old_worker: DiscoveryWorker | None = (
                self._workers[worker_index] if worker_index < len(self._workers) else None
            )
            if old_worker is not None:
                self._drain_old_worker(old_worker, timeout=2.0)
            parent_conn, child_conn = Pipe(duplex=False)
            new_worker = create_discovery_worker(
                worker_index=worker_index,
                db_hosts=self._db_hosts,
                db_password=self._db_password,
                processor_config=self.processor_config,
                stop_event=Event(),
                health_pipe=child_conn,
                execution_tier=self._tier_selection.tier if self._tier_selection else 0,
                prefer_gpu=self._tier_selection.config.prefer_gpu if self._tier_selection else True,
            )
            new_worker.start()
            child_conn.close()
            if self.health_monitor:
                self.health_monitor.register_component(
                    new_worker.worker_id,
                    cast("ComponentLifecycleHandler", self),
                    parent_conn,
                    policy=DEFAULT_WORKER_POLICY,
                )
            if worker_index < len(self._workers):
                self._workers[worker_index] = new_worker
            else:
                self._workers.append(new_worker)
            logger.info(
                "[WorkerSystemService] Worker %d restarted successfully (new_pid=%s, old_pid=%s)",
                worker_index,
                new_worker.pid,
                old_worker.pid if old_worker else None,
            )
        except Exception as exc:
            logger.error("[WorkerSystemService] Failed to restart worker %d: %s", worker_index, exc, exc_info=True)
            # A failed restart counts as another death: retry after the policy's backoff, or mark it failed.
            self._handle_worker_death(component_id)
