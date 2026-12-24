"""How many analysis workers this machine has room for.

One rule decides it, from readings taken now: every worker that already runs is counted with its full
need (one that has not loaded its models yet will take the rest), and another worker is added while its
need still fits. Nothing here reads the machine or starts a process.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from nomarr.helpers.constants.resource_limits import (
    CORES_PER_CPU_WORKER,
    CORES_PER_GPU_WORKER,
    MIN_RAM_TO_LOAD_MODELS_MB,
    RAM_RESERVE_MB,
    WORKER_RAM_MB,
    WORKER_VRAM_MB,
)

if TYPE_CHECKING:
    from collections.abc import Sequence


@dataclass(frozen=True, slots=True)
class WorkerMemory:
    """Memory of one worker: what it holds now, or what it needs."""

    ram_mb: int
    vram_mb: int


#: What a worker is counted with until its real need is measured. RAM is never counted with less.
USUAL_WORKER = WorkerMemory(WORKER_RAM_MB, WORKER_VRAM_MB)


@dataclass(frozen=True, slots=True)
class MachineRoom:
    """What the machine has left. ``None`` means the reading failed."""

    ram_mb: int | None
    vram_mb: int | None
    cores: int
    has_gpu: bool


@dataclass(frozen=True, slots=True)
class PoolSize:
    """How many workers should run, and what sets that number."""

    workers: int
    reason: str


def choose_pool_size(running: Sequence[WorkerMemory], need: WorkerMemory, room: MachineRoom, limit: int) -> PoolSize:
    """Choose the number of workers, never above ``limit``.

    A pool shrinks only when memory is really short (counted with the usual need, or a smaller measured one),
    and grows only when a worker with the measured ``need`` fits with RAM to spare, so the two do not
    alternate. One worker is always kept: models the GPU has no room for run on the CPU.
    """
    count = len(running)
    if count > limit or limit == 0:
        return PoolSize(limit, f"the limit is {limit}")
    if room.ram_mb is None or (room.has_gpu and room.vram_mb is None):
        return PoolSize(max(count, 1), "the machine's memory could not be read")
    ram_mb, vram_mb = room.ram_mb, room.vram_mb or 0

    if count == 0:
        if ram_mb < MIN_RAM_TO_LOAD_MODELS_MB:
            return PoolSize(0, f"only {ram_mb} MB of RAM is free")
        count, running = 1, [WorkerMemory(0, 0)]
    elif count > 1:
        least = WorkerMemory(min(USUAL_WORKER.ram_mb, need.ram_mb), min(USUAL_WORKER.vram_mb, need.vram_mb))
        if ram_mb < sum(max(0, least.ram_mb - worker.ram_mb) for worker in running):
            return PoolSize(count - 1, "RAM is short")
        if room.has_gpu and vram_mb < sum(max(0, least.vram_mb - worker.vram_mb) for worker in running):
            return PoolSize(count - 1, "GPU memory is short")

    ram_mb -= sum(max(0, need.ram_mb - worker.ram_mb) for worker in running)
    vram_mb -= sum(max(0, need.vram_mb - worker.vram_mb) for worker in running)
    cores_each = CORES_PER_GPU_WORKER if room.has_gpu else CORES_PER_CPU_WORKER
    while True:
        if count >= limit:
            return PoolSize(count, f"the limit is {limit}")
        if (count + 1) * cores_each > room.cores:
            return PoolSize(count, f"{room.cores} CPU cores")
        if ram_mb < need.ram_mb + RAM_RESERVE_MB:
            return PoolSize(count, "no RAM for another worker")
        if room.has_gpu and vram_mb < need.vram_mb:
            return PoolSize(count, "no GPU memory for another worker")
        count += 1
        ram_mb -= need.ram_mb
        vram_mb -= need.vram_mb
