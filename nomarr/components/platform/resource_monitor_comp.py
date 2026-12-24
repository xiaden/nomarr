"""Readings of the GPU, RAM and CPU that decide how many workers run and where models load.

This is a leaf component (no upward imports, no DB access). Every reading that fails says so
(an error string or ``None``); a failed reading never looks like free room.

- GPU capability: checked once at startup via nvidia-smi, cached forever
- GPU telemetry: memory and load via nvidia-smi with TTL cache (not called until capability confirmed)
- RAM: what the container and the host still have, and what one process holds

Capability rules:
- A container is GPU-capable iff nvidia-smi succeeds inside the container
- This check is performed once at startup and cached
"""

from __future__ import annotations

import contextlib
import logging
import os
import subprocess
from pathlib import Path
from typing import TypedDict

import psutil

from nomarr.helpers.constants.resource_limits import CPU_BUSY_PERCENT, NVIDIA_SMI_TIMEOUT_SECONDS
from nomarr.helpers.time_helper import internal_ms

logger = logging.getLogger(__name__)

# Probe configuration
TELEMETRY_CACHE_TTL_MS = 1000  # TTL for GPU readings in milliseconds

_MB = 1024 * 1024
_CGROUP_V1_NO_LIMIT = 9_000_000_000_000_000_000  # cgroup v1 writes "no limit" as a number near 2**63


class VramTelemetry(TypedDict):
    """Memory and load of the GPU Nomarr runs on, from nvidia-smi."""

    used_mb: int
    total_mb: int
    busy_percent: int
    error: str | None


# Cached telemetry state
_vram_cache: VramTelemetry | None = None
_vram_cache_ts: int = 0

# GPU capability cache (checked once at startup, cached forever)
_gpu_capable_cache: bool | None = None


def check_nvidia_gpu_capability(timeout: float = NVIDIA_SMI_TIMEOUT_SECONDS) -> bool:
    """Check if NVIDIA GPU is available in-container (capability signal, not telemetry).

    A container is GPU-capable iff nvidia-smi succeeds inside the container.
    This check is performed once at startup and cached.

    Idempotent — repeated calls return the cached result.
    """
    global _gpu_capable_cache

    # Return cached result if already checked
    if _gpu_capable_cache is not None:
        return _gpu_capable_cache

    probe_start = internal_ms()

    try:
        # Run nvidia-smi with minimal output and hard timeout
        result = subprocess.run(
            ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=True,
        )

        duration_ms = internal_ms().value - probe_start.value

        # Success if nvidia-smi ran and returned GPU name(s)
        if result.stdout.strip():
            logger.debug(
                "[resource_monitor] NVIDIA GPU detected (%s) (%dms)",
                result.stdout.strip().split("\n")[0],
                duration_ms,
            )
            _gpu_capable_cache = True
            return True

        # nvidia-smi ran but returned no GPUs
        logger.warning("[resource_monitor] nvidia-smi returned no GPUs - running CPU-only")
        _gpu_capable_cache = False
        return False

    except subprocess.TimeoutExpired:
        duration_ms = internal_ms().value - probe_start.value
        logger.warning(
            "[resource_monitor] nvidia-smi timeout (%.1fs) - driver may be wedged, forcing CPU-only",
            timeout,
        )
        _gpu_capable_cache = False
        return False

    except FileNotFoundError:
        logger.info("[resource_monitor] nvidia-smi not found - no NVIDIA drivers, running CPU-only")
        _gpu_capable_cache = False
        return False

    except subprocess.CalledProcessError as e:
        error_message = e.stderr.strip() if e.stderr else f"exit code {e.returncode}"
        logger.warning(
            "[resource_monitor] nvidia-smi failed (%s) - Docker GPU injection may have failed, forcing CPU-only",
            error_message[:100],
        )
        _gpu_capable_cache = False
        return False

    except (OSError, ValueError) as e:
        logger.warning(
            "[resource_monitor] Unexpected error checking GPU capability (%s) - forcing CPU-only",
            type(e).__name__,
        )
        _gpu_capable_cache = False
        return False


def get_vram_usage_mb(timeout: float = NVIDIA_SMI_TIMEOUT_SECONDS) -> VramTelemetry:
    """Read memory and load of the first GPU nvidia-smi lists (cached with TTL).

    Models load on that GPU only (ONNX Runtime's device 0; workers number GPUs as nvidia-smi does, and
    CUDA_VISIBLE_DEVICES is respected), so another GPU's memory is not room. Only call this after confirming GPU capability via
    check_nvidia_gpu_capability().
    """
    global _vram_cache, _vram_cache_ts

    now = internal_ms().value
    if _vram_cache is not None and (now - _vram_cache_ts) < TELEMETRY_CACHE_TTL_MS:
        return _vram_cache

    try:
        output = _nvidia_smi("--query-gpu=memory.used,memory.total,utilization.gpu", timeout)
        used, total, busy = (part.strip() for part in output.strip().split("\n")[0].split(","))
        _vram_cache = {
            "used_mb": int(used),
            "total_mb": int(total),
            # Some GPUs do not report their load ("[N/A]"): it is then not a reason to hold a worker back.
            "busy_percent": int(busy) if busy.isdigit() else 0,
            "error": None,
        }
    except (subprocess.SubprocessError, OSError, ValueError) as e:
        logger.warning("[resource_monitor] VRAM query failed: %s", e)
        _vram_cache = {"used_mb": 0, "total_mb": 0, "busy_percent": 0, "error": str(e) or type(e).__name__}
    _vram_cache_ts = now
    return _vram_cache


def get_vram_by_pid_mb(timeout: float = NVIDIA_SMI_TIMEOUT_SECONDS) -> dict[int, int]:
    """GPU memory in MB of every process nvidia-smi lists; empty when it cannot be read.

    Inside a container older drivers list no processes, so a missing PID does not prove an unused GPU.
    """
    try:
        output = _nvidia_smi("--query-compute-apps=pid,used_memory", timeout)
    except subprocess.SubprocessError, OSError:
        return {}
    usage: dict[int, int] = {}
    for line in output.strip().split("\n"):
        pid, _, used = line.partition(",")
        if pid.strip().isdigit() and used.strip().isdigit():
            usage[int(pid)] = usage.get(int(pid), 0) + int(used)
    return usage


def _nvidia_smi(query: str, timeout: float) -> str:
    command = ["nvidia-smi", query, "--format=csv,noheader,nounits"]
    # nvidia-smi lists every GPU whatever CUDA_VISIBLE_DEVICES says; models load on the first one named there.
    if chosen := os.environ.get("CUDA_VISIBLE_DEVICES", "").split(",")[0].strip():
        command.append(f"--id={chosen}")
    return subprocess.run(
        command,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=True,
    ).stdout


def get_available_ram_mb() -> int | None:
    """RAM in MB that can still be used: the host's or the container's, whichever is less; None if unreadable.

    The container's file cache counts as available, because the kernel gives it back when memory runs short.
    """
    try:
        available = psutil.virtual_memory().available
        in_container = _get_cgroup_available_bytes()
    except (OSError, ValueError) as e:
        logger.warning("[resource_monitor] RAM query failed: %s", e)
        return None
    return (available if in_container is None else min(available, in_container)) // _MB


def _get_cgroup_available_bytes() -> int | None:
    """What the container's memory limit still leaves, or None without a limit.

    Raises:
        OSError: If a limit exists and the usage cannot be read.
        ValueError: If a value is not a number.

    """
    v2 = Path("/sys/fs/cgroup")
    v1 = Path("/sys/fs/cgroup/memory")
    if (v2 / "memory.max").exists():
        limit_text = (v2 / "memory.max").read_text().strip()
        if limit_text == "max":
            return None
        limit, used, stat, cache_key = int(limit_text), v2 / "memory.current", v2 / "memory.stat", "inactive_file"
    elif (v1 / "memory.limit_in_bytes").exists():
        limit = int((v1 / "memory.limit_in_bytes").read_text())
        if limit > _CGROUP_V1_NO_LIMIT:
            return None
        used, stat, cache_key = v1 / "memory.usage_in_bytes", v1 / "memory.stat", "total_inactive_file"
    else:
        return None
    fields = dict(line.split(maxsplit=1) for line in stat.read_text().splitlines())
    return max(0, limit - (int(used.read_text()) - int(fields.get(cache_key, 0))))


def get_process_ram_mb(pid: int) -> int:
    """RAM in MB only this process holds (resident memory without shared pages), or 0 if it is gone."""
    try:
        memory = psutil.Process(pid).memory_info()
    except psutil.Error:
        return 0
    return max(0, memory.rss - getattr(memory, "shared", 0)) // _MB


def get_cpu_cores() -> int:
    """CPU cores this process may use: those it may run on, or the container's CPU limit if that is less."""
    cores = os.process_cpu_count() or 1
    with contextlib.suppress(OSError, ValueError):
        quota, period = Path("/sys/fs/cgroup/cpu.max").read_text().split()
        if quota != "max":
            cores = min(cores, max(1, int(quota) // int(period)))
    return cores


def is_cpu_busy() -> bool:
    """Whether the machine's CPUs have been saturated since the last call (the first call answers no).

    Low-priority work and waiting for disks do not count: they give way to an analysis worker. The load
    average counts both, and reached seven times the number of cores on a machine with CPU time to spare.
    """
    use = psutil.cpu_times_percent()
    gives_way = use.idle + getattr(use, "nice", 0.0) + getattr(use, "iowait", 0.0)
    return sum(use) > 0 and gives_way < 100 - CPU_BUSY_PERCENT


def reset_capability_cache() -> None:
    """Reset the GPU capability cache (for testing only)."""
    global _gpu_capable_cache
    _gpu_capable_cache = None


def reset_telemetry_cache() -> None:
    """Forget the last GPU reading, so the next one is fresh."""
    global _vram_cache, _vram_cache_ts
    _vram_cache = None
    _vram_cache_ts = 0
