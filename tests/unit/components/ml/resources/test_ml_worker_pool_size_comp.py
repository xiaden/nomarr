"""The rule that decides how many analysis workers a machine has room for."""

from __future__ import annotations

import pytest

from nomarr.components.ml.resources.ml_worker_pool_size_comp import (
    USUAL_WORKER,
    MachineRoom,
    WorkerMemory,
    choose_pool_size,
)
from nomarr.helpers.constants.resource_limits import (
    CORES_PER_CPU_WORKER,
    CORES_PER_GPU_WORKER,
    MIN_RAM_TO_LOAD_MODELS_MB,
    RAM_RESERVE_MB,
)

pytestmark = pytest.mark.unit

_PLENTY = 1_000_000
_RAM, _VRAM = USUAL_WORKER.ram_mb, USUAL_WORKER.vram_mb
_NEW = WorkerMemory(0, 0)  # a worker that has not loaded its models yet


def _room(ram: int | None = _PLENTY, vram: int | None = _PLENTY, cores: int = 64, gpu: bool = True) -> MachineRoom:
    return MachineRoom(ram, vram, cores, gpu)


def _size(running: list[WorkerMemory], room: MachineRoom, limit: int = 8, need: WorkerMemory = USUAL_WORKER) -> int:
    return choose_pool_size(running, need, room, limit).workers


@pytest.mark.parametrize(
    ("room", "workers"),
    [
        (_room(), 8),
        (_room(ram=3 * _RAM + RAM_RESERVE_MB), 3),
        (_room(ram=3 * _RAM + RAM_RESERVE_MB - 1), 2),
        (_room(vram=2 * _VRAM), 2),
        (_room(vram=2 * _VRAM - 1), 1),
        (_room(cores=2 * CORES_PER_GPU_WORKER), 2),
        (_room(cores=2 * CORES_PER_CPU_WORKER, gpu=False), 2),
        (_room(vram=0, gpu=False), 8),
    ],
    ids=["the limit", "RAM", "RAM reserve", "GPU", "GPU short by 1", "cores", "cores without a GPU", "no GPU"],
)
@pytest.mark.spec("20261223-201016-the-number-of-analysis-workers-is-as-many-as-fit-into-free-ram-gpu-memor")
@pytest.mark.proves(
    "Another worker fits while the need of one is still free in RAM (with a reserve), GPU memory and cores."
)
def test_an_empty_pool_gets_as_many_as_the_scarcest_thing_allows(room: MachineRoom, workers: int) -> None:
    assert _size([], room) == workers


@pytest.mark.spec("20261223-201016-the-number-of-analysis-workers-is-as-many-as-fit-into-free-ram-gpu-memor")
@pytest.mark.proves("One worker always runs, since models without room on the GPU run on the CPU.")
def test_the_first_worker_needs_only_ram_to_load_its_models() -> None:
    """Without room on the GPU, its models run on the CPU."""
    assert _size([], _room(vram=0, ram=MIN_RAM_TO_LOAD_MODELS_MB)) == 1
    assert _size([], _room(ram=MIN_RAM_TO_LOAD_MODELS_MB - 1)) == 0


@pytest.mark.spec("20261223-201016-the-number-of-analysis-workers-is-as-many-as-fit-into-free-ram-gpu-memor")
@pytest.mark.proves("A worker is counted with what it will need, not with what it holds now")
def test_a_running_worker_is_counted_with_what_it_will_still_take() -> None:
    """Right after a start nothing is used yet: the free memory is not free for another pool of the same size."""
    room = _room(vram=2 * _VRAM)
    assert _size([_NEW, _NEW], room) == 2
    loaded = USUAL_WORKER
    assert _size([loaded, loaded], room) == 4  # these have taken theirs, so the same reading is real room


@pytest.mark.spec("20261223-201016-the-number-of-analysis-workers-is-as-many-as-fit-into-free-ram-gpu-memor")
@pytest.mark.proves("A worker is counted with what it will need, not with what it holds now")
def test_a_worker_measured_to_need_more_makes_room_for_fewer() -> None:
    big = WorkerMemory(_RAM, 2 * _VRAM)
    assert _size([big], _room(vram=2 * _VRAM), need=big) == 2
    assert _size([big], _room(vram=2 * _VRAM - 1), need=big) == 1


@pytest.mark.parametrize(
    ("held", "room"),
    [
        (WorkerMemory(_RAM - 500, _VRAM), _room(ram=999)),
        (WorkerMemory(_RAM, _VRAM - 500), _room(vram=999)),
        (USUAL_WORKER, _room(vram=-1)),
    ],
    ids=["RAM", "GPU", "another program took the GPU"],
)
@pytest.mark.spec("20261223-201016-the-number-of-analysis-workers-is-as-many-as-fit-into-free-ram-gpu-memor")
@pytest.mark.proves("One worker always runs")
def test_memory_running_short_takes_one_worker_away_but_not_the_last(held: WorkerMemory, room: MachineRoom) -> None:
    assert _size([held, held], room) == 1
    assert _size([held], room) == 1


@pytest.mark.spec("20261223-201016-the-number-of-analysis-workers-is-as-many-as-fit-into-free-ram-gpu-memor")
@pytest.mark.proves("A smaller measured need lets the pool grow")
def test_a_smaller_measured_need_lets_a_pool_grow_and_keeps_it() -> None:
    small = WorkerMemory(_RAM, 1000)
    assert _size([small], _room(vram=2000), need=small) == 3
    assert _size([small] * 3, _room(vram=0), need=small) == 3


@pytest.mark.spec("20261223-201016-the-number-of-analysis-workers-is-as-many-as-fit-into-free-ram-gpu-memor")
@pytest.mark.proves("a larger one only holds new workers back")
def test_a_pool_does_not_shrink_because_one_song_needed_more() -> None:
    """The larger measured need only holds new workers back; it does not say the running ones have no room."""
    assert _size([USUAL_WORKER, USUAL_WORKER], _room(vram=10), need=WorkerMemory(_RAM, 3 * _VRAM)) == 2


@pytest.mark.spec("20261224-131634-analysis-keeps-running-unattended-with-as-many-workers-as-the-machine-ha")
@pytest.mark.proves("The number of workers follows the free memory and cores, up to the limit the user set")
def test_the_limit_is_kept_also_by_a_pool_that_is_larger() -> None:
    assert _size([USUAL_WORKER] * 3, _room(), limit=2) == 2


@pytest.mark.parametrize("room", [_room(ram=None), _room(vram=None)])
@pytest.mark.spec("20261223-201016-the-number-of-analysis-workers-is-as-many-as-fit-into-free-ram-gpu-memor")
@pytest.mark.proves("When memory cannot be read the pool keeps its size.")
def test_a_reading_that_failed_keeps_the_pool_as_it_is(room: MachineRoom) -> None:
    assert _size([USUAL_WORKER, USUAL_WORKER], room) == 2
    assert _size([], room) == 1
