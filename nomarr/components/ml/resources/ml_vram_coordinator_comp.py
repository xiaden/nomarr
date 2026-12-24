"""Which models may load on the GPU, over all of Nomarr's processes.

Before a model loads on the GPU, its process registers a promise for the memory the model may take.
The promise is granted only while everything fits under ``GPU_MEMORY_SHARE`` of the GPU: what is used
now, by any program, plus what granted promises have not used yet. The check and the insert are one
step, so two processes that load at the same time cannot both take the last room.

A process holds a promise while the model is loaded. The promises of a process that died are released
by the worker system.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from functools import partial
from typing import TYPE_CHECKING, TypedDict

from nomarr.components.platform import resource_monitor_comp as _resource_monitor
from nomarr.helpers.constants.resource_limits import CUDA_CONTEXT_MB, GPU_MEMORY_SHARE

if TYPE_CHECKING:
    from collections.abc import Sequence

    from nomarr.components.platform.resource_monitor_comp import VramTelemetry
    from nomarr.helpers.dataclasses.app_dataclasses import VramPromise
    from nomarr.persistence.db import Database

logger = logging.getLogger(__name__)


class FleetVramState(TypedDict):
    """Snapshot of fleet VRAM promises and GPU telemetry."""

    promises: list[VramPromise]
    vram: VramTelemetry


def vram_left_mb(vram: VramTelemetry, by_pid: dict[int, int], promises: Sequence[VramPromise]) -> float:
    """GPU memory still to give away, after what is used now and what granted promises may still take.

    What a process may still take is its promises and its CUDA context minus what nvidia-smi says it
    holds. When nvidia-smi lists none of the processes (older drivers in a container), the promises are
    counted against the whole GPU instead, and the smaller of the two rooms is the answer.
    """
    fillable = vram["total_mb"] * GPU_MEMORY_SHARE
    if not any(p.pid in by_pid for p in promises):
        return min(fillable - vram["used_mb"], fillable - sum(p.promised_mb for p in promises))
    promised: defaultdict[int, float] = defaultdict(float)
    for promise in promises:
        promised[promise.pid] += promise.promised_mb
    not_taken_yet = sum(max(0.0, mb + CUDA_CONTEXT_MB - by_pid.get(pid, 0)) for pid, mb in promised.items())
    return fillable - vram["used_mb"] - not_taken_yet


def register_vram_promise(
    db: Database,
    worker_id: str,
    pid: int,
    model_path: str,
    promised_mb: float,
) -> bool:
    """Promise GPU memory for one model if it fits.

    Args:
        db:          Application database.
        worker_id:   Worker identifier (e.g., ``"worker:tag:0"``).
        pid:         Worker OS PID.
        model_path:  Absolute path to the ONNX model file.
        promised_mb: VRAM the model may take (MB).

    Returns:
        True if the promise is registered and the model may load on the GPU. False when it does not fit
        or the GPU cannot be read; the caller then uses the CPU.

    """
    _resource_monitor.reset_telemetry_cache()  # the model loaded just before this one must be in the reading
    vram = _resource_monitor.get_vram_usage_mb()
    if vram["error"]:
        logger.warning("[vram_coordinator] GPU cannot be read, %s goes to the CPU: %s", model_path, vram["error"])
        return False
    by_pid = _resource_monitor.get_vram_by_pid_mb()
    granted = db.app.promise_vram_if(
        partial(_fits, vram, by_pid, promised_mb),
        worker_id=worker_id,
        pid=pid,
        model_path=model_path,
        promised_mb=promised_mb,
        total_mb=float(vram["total_mb"]),
        used_mb=float(vram["used_mb"]),
    )
    logger.debug(
        "[vram_coordinator] %s %s: %.0f MB for %s (GPU %d/%d MB used)",
        "Promised" if granted else "No room for",
        worker_id,
        promised_mb,
        model_path,
        vram["used_mb"],
        vram["total_mb"],
    )
    return granted


def _fits(vram: VramTelemetry, by_pid: dict[int, int], needed_mb: float, promises: Sequence[VramPromise]) -> bool:
    return needed_mb <= vram_left_mb(vram, by_pid, promises)


def gpu_has_room(db: Database, needed_mb: float) -> bool:
    """Whether ``needed_mb`` more would fit on the GPU now. Promises nothing."""
    _resource_monitor.reset_telemetry_cache()
    vram = _resource_monitor.get_vram_usage_mb()
    if vram["error"]:
        return False
    return _fits(vram, _resource_monitor.get_vram_by_pid_mb(), needed_mb, db.app.list_vram_promises())


def release_vram_promise(
    db: Database,
    worker_id: str,
    model_path: str,
) -> None:
    """Release the VRAM promise for a specific worker+model pair.

    Should be called from ``BaseONNXModel.unload()`` when a GPU-resident
    model is evicted. Safe to call even if the promise no longer exists.

    Args:
        db:          Application database.
        worker_id:   Worker identifier.
        model_path:  Absolute path to the ONNX model file.

    """
    db.app.release_vram(worker_id=worker_id, model_path=model_path)
    logger.debug(
        "[vram_coordinator] Released promise: worker=%s model=%s",
        worker_id,
        model_path,
    )


def get_fleet_vram_state(
    db: Database,
) -> FleetVramState:
    """Return a snapshot of current fleet VRAM promises and live GPU telemetry.

    Intended for cache-ready log messages and health/diagnostic endpoints.

    Args:
        db: Application database.

    Returns:
        FleetVramState with ``promises`` list and ``vram`` telemetry snapshot.

    """
    promises = db.app.list_vram_promises()
    vram = _resource_monitor.get_vram_usage_mb()
    return FleetVramState(promises=promises, vram=vram)


def release_worker_promises(
    db: Database,
    worker_id: str,
) -> int:
    """Release all VRAM promises held by a specific worker.

    Called by the worker owner (``WorkerSystemService``) when a worker is
    declared dead or permanently failed, and at graceful shutdown.  Also
    called by the worker itself at startup to clear stale promises from a
    previous crash of the same ``worker_id``.

    Safe to call even if no promises exist for the worker (no-op).

    Args:
        db:        Application database.
        worker_id: Worker identifier (e.g., ``"worker:tag:0"``).

    Returns:
        Number of promise documents removed.

    """
    # The repository executes one DELETE and returns the rowcount; no
    # snapshot read precedes the release.
    count = db.app.release_all_for_worker(worker_id=worker_id)
    if count:
        logger.info(
            "[vram_coordinator] Released %d promise(s) for worker %s",
            count,
            worker_id,
        )
    return count
