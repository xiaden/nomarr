"""Mixin that keeps the worker pool at the size the machine has room for."""

from __future__ import annotations

import logging
import threading
from collections import deque
from typing import TYPE_CHECKING

from nomarr.components.ml.resources.ml_worker_pool_size_comp import (
    USUAL_WORKER,
    MachineRoom,
    PoolSize,
    WorkerMemory,
    choose_pool_size,
)
from nomarr.components.platform import resource_monitor_comp as machine
from nomarr.helpers.constants.resource_limits import CUDA_CONTEXT_MB, GPU_BUSY_PERCENT, GPU_MEMORY_SHARE
from nomarr.helpers.constants.text_search import VIBE_BACKFILL_WORKER_ID
from nomarr.helpers.constants.worker_limits import (
    POOL_CHECK_INTERVAL_S,
    POOL_STEADY_CHECKS,
    TAGGER_WORKER_COUNT_MAX,
    WORKER_USE_READINGS,
)

if TYPE_CHECKING:
    from nomarr.helpers.dataclasses.app_dataclasses import VramPromise
    from nomarr.persistence.db import Database
    from nomarr.services.workers.discovery_worker import DiscoveryWorker

logger = logging.getLogger(__name__)


class PoolSizeOpsMixin:
    """Decides how many workers run: as many as fit, up to the configured limit.

    The host class provides the pool itself (``_workers``, ``_pool_lock``, ``add_workers``,
    ``remove_workers``) and whether it is meant to run (``_started``, ``_shutting_down``).
    """

    db: Database
    worker_limit: int | None
    _workers: list[DiscoveryWorker]
    _pool_lock: threading.RLock
    _shutting_down: bool
    _started: bool
    _idle_workers: dict[str, DiscoveryWorker]
    _failed: set[str]

    def __init__(self) -> None:
        """Start with no readings: the first workers are counted with the usual need."""
        self._pool_reason: str | None = None
        self._use_readings: deque[WorkerMemory] = deque(maxlen=WORKER_USE_READINGS)
        self._promised: dict[int, tuple[float, int]] = {}  # per worker pid: its promises, and checks they stayed equal
        self._settled_vram_mb = 0
        self._pending_step = 0
        self._steady_checks = 0
        self._pool_check_stop = threading.Event()

    def add_workers(self, count: int) -> None:
        """Stub: implemented by the main class."""
        raise NotImplementedError

    def remove_workers(self, count: int) -> None:
        """Stub: implemented by the main class."""
        raise NotImplementedError

    def is_analysis_active(self) -> bool:
        """Stub: implemented by the main class."""
        raise NotImplementedError

    def set_worker_limit(self, limit: int | None) -> None:
        """Use a new limit (None: automatic) now: surplus workers stop, and workers that fit are added."""
        with self._pool_lock:
            self.worker_limit = limit
            if not self._started or self._shutting_down:
                return
            surplus = len(self._workers) - self._most_workers()
            if surplus > 0:
                self.remove_workers(surplus)
            else:
                self._fill_pool()

    def _most_workers(self) -> int:
        return TAGGER_WORKER_COUNT_MAX if self.worker_limit is None else self.worker_limit

    def _working(self) -> list[DiscoveryWorker]:
        """The pool without workers that failed for good: those hold a place, but no memory, and never come back."""
        return [worker for worker in list(self._workers) if worker.worker_id not in self._failed]

    def _fill_pool(self) -> None:
        """Add every worker there is room for."""
        size = self._measure_pool_size()
        missing = size.workers - len(self._working())
        level = logging.INFO if size.workers else logging.WARNING
        logger.log(level, "[WorkerSystemService] Room for %d analysis worker(s): %s", size.workers, size.reason)
        if missing > 0:
            self.add_workers(missing)

    def _measure_pool_size(self) -> PoolSize:
        """Read the machine and choose how many working workers it has room for."""
        has_gpu = machine.check_nvidia_gpu_capability()
        ram_mb = machine.get_available_ram_mb()
        vram_mb: float | None = None
        by_pid: dict[int, int] = {}
        promises: list[VramPromise] = []
        if has_gpu:
            machine.reset_telemetry_cache()
            vram = machine.get_vram_usage_mb()
            by_pid = machine.get_vram_by_pid_mb()
            promises = self.db.app.list_vram_promises()
            if not vram["error"]:
                # Workers are counted by their need below, so only what is used now is taken off here.
                vram_mb = vram["total_mb"] * GPU_MEMORY_SHARE - vram["used_mb"]

        def held(pid: int | None) -> WorkerMemory:
            if pid is None:
                return WorkerMemory(0, 0)
            on_gpu = by_pid.get(pid)
            if on_gpu is None:  # not on the GPU, or a driver that lists no processes in a container
                promised = [p.promised_mb for p in promises if p.pid == pid]
                on_gpu = int(sum(promised)) + CUDA_CONTEXT_MB if promised else 0
            return WorkerMemory(machine.get_process_ram_mb(pid), on_gpu)

        running = [held(worker.pid if worker.is_alive() else None) for worker in self._working()]
        if running:
            self._use_readings.append(
                WorkerMemory(max(w.ram_mb for w in running), max(w.vram_mb for w in running)),
            )
        # The vibe backfill leaves as soon as a worker has songs, so its memory is room for workers.
        for pid in {p.pid for p in promises if p.worker_id == VIBE_BACKFILL_WORKER_ID}:
            backfill = held(pid)
            ram_mb = None if ram_mb is None else ram_mb + backfill.ram_mb
            vram_mb = None if vram_mb is None else vram_mb + backfill.vram_mb
        need = WorkerMemory(
            max([USUAL_WORKER.ram_mb, *(r.ram_mb for r in list(self._use_readings))]),
            max([self._settled_need_mb(promises), *(r.vram_mb for r in list(self._use_readings))]),
        )
        room = MachineRoom(ram_mb, None if vram_mb is None else int(vram_mb), machine.get_cpu_cores(), has_gpu)
        failed = len(self._workers) - len(running)
        size = choose_pool_size(running, need, room, max(0, self._most_workers() - failed))
        self._pool_reason = size.reason
        logger.debug("[WorkerSystemService] %d worker(s) run, %s: need=%s room=%s", len(running), size, need, room)
        return size

    def _settled_need_mb(self, promises: list[VramPromise]) -> int:
        """GPU memory a worker needs, going by what running ones settled at; the usual need until one has settled.

        Limits grow while a worker meets longer songs, so its promises count once they stayed the same for
        several checks. The highest is kept: a worker with models on the CPU promises less than it needs, and
        for the same reason the largest single model always counts.
        """
        totals: dict[int, float] = {worker.pid: 0.0 for worker in self._working() if worker.pid and worker.is_alive()}
        for promise in promises:
            if promise.pid in totals:
                totals[promise.pid] += promise.promised_mb
        before, self._promised = self._promised, {}
        for pid, total in totals.items():
            last, checks = before.get(pid, (None, 0))
            checks = checks + 1 if total == last else 1
            self._promised[pid] = (total, checks)
            if total and checks >= POOL_STEADY_CHECKS:
                self._settled_vram_mb = max(self._settled_vram_mb, int(total) + CUDA_CONTEXT_MB)
        if not self._settled_vram_mb:
            return USUAL_WORKER.vram_mb
        largest = max((limit.limit_bytes for limit in self.db.app.list_model_vram_limits()), default=0)
        return max(self._settled_vram_mb, largest // (1024 * 1024) + CUDA_CONTEXT_MB)

    def _another_worker_would_help(self) -> bool:
        """Whether every working worker runs and has songs to analyse, and neither the GPU nor the CPU is saturated."""
        idle = dict(self._idle_workers)
        if any(not worker.is_alive() or idle.get(worker.worker_id) is worker for worker in self._working()):
            return False
        if machine.is_cpu_busy():
            return False
        return (
            not machine.check_nvidia_gpu_capability() or machine.get_vram_usage_mb()["busy_percent"] < GPU_BUSY_PERCENT
        )

    def check_pool_size(self) -> None:
        """Compare the pool with the room there is, and after several equal answers move it one worker.

        The machine is read without the pool lock (nvidia-smi may take seconds), so a pool or a limit that
        changed meanwhile makes the answer void.
        """
        limit, pool = self.worker_limit, list(self._workers)
        if not self._started or self._shutting_down:
            return
        if pool and not self.is_analysis_active():
            self._steady_checks = 0  # nothing to analyse: the size does not matter now
            return
        size = self._measure_pool_size()
        running = len(self._working())
        step = (size.workers > running) - (size.workers < running)
        if step > 0 and running and not self._another_worker_would_help():
            step = 0
        self._steady_checks = self._steady_checks + 1 if step == self._pending_step else 1
        self._pending_step = step
        if step == 0 or self._steady_checks < POOL_STEADY_CHECKS:
            return
        self._steady_checks = 0
        with self._pool_lock:
            if not self._started or self._shutting_down or (self.worker_limit, self._workers) != (limit, pool):
                return
            if step > 0:
                logger.info("[WorkerSystemService] There is room for another analysis worker; adding one")
                self.add_workers(1)
            else:
                logger.info("[WorkerSystemService] Removing an analysis worker: %s", size.reason)
                self.remove_workers(1)

    def _start_pool_checks(self) -> None:
        self._pool_check_stop.set()  # a loop left by an earlier start, if any
        self._pool_check_stop = stop = threading.Event()

        def loop() -> None:
            while not stop.wait(POOL_CHECK_INTERVAL_S):
                try:
                    self.check_pool_size()
                except Exception:
                    logger.warning("[WorkerSystemService] Pool size check failed", exc_info=True)

        threading.Thread(target=loop, daemon=True, name="WorkerPoolSize").start()
