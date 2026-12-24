"""Tests for ``nomarr.components.ml.resources.ml_vram_oom_helper_comp``.

Spec (the maintainer, 2026-11-16): GPU placement reserves a small space, lets the model hit its own arena cap,
grows the cap and retries until it settles, so a model never takes the whole GPU. The settled cap is stored
for the next load.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from nomarr.components.ml.resources.ml_vram_oom_helper_comp import (
    MIN_GPU_RESERVATION_BYTES,
    is_gpu_resource_error,
    starting_vram_limit,
    update_model_vram_from_oom,
)

BFC_OOM = RuntimeError(
    "bfc_arena.cc:358 AllocateRawInternal Available memory of 768 is smaller than requested bytes of 1024"
)
CUDNN_FULL = RuntimeError(
    "CUDNN failure 4000: CUDNN_STATUS_INTERNAL_ERROR ; GPU=0 ; file=cuda_stream_handle.cc ; expr=cudnnCreate(&cudnn_handle_);"
)
CUDA_FULL = RuntimeError("CUDA failure 2: out of memory ; GPU=0")


def _db(stored: int | None) -> MagicMock:
    db = MagicMock()
    db.app.get_model_vram_limit.return_value = stored
    return db


@pytest.mark.spec("20261222-034800-ml-workers-admit-models-against-a-promised-measured-or-conservative-vram")
@pytest.mark.unit
def test_the_cap_grows_to_hold_what_the_arena_asked_for() -> None:
    db = _db(1000)
    assert update_model_vram_from_oom(db, "model.onnx", 1000, 800) == 1800
    db.app.set_model_vram_limit.assert_called_once_with("model.onnx", 1800)


@pytest.mark.spec("20261222-034800-ml-workers-admit-models-against-a-promised-measured-or-conservative-vram")
@pytest.mark.unit
def test_workers_that_run_out_together_do_not_add_up_their_growth() -> None:
    """The second worker ran with 1000 too, but the first has already stored 1800: it uses that."""
    db = _db(1800)
    assert update_model_vram_from_oom(db, "model.onnx", 1000, 800) == 1800
    db.app.set_model_vram_limit.assert_not_called()


@pytest.mark.spec("20261222-034800-ml-workers-admit-models-against-a-promised-measured-or-conservative-vram")
@pytest.mark.unit
@pytest.mark.parametrize("stored", [None, 0])
def test_an_unsettled_model_starts_small_never_uncapped(stored: int | None) -> None:
    # ORT reads gpu_mem_limit=0 as "no limit", so 0 must not reach a session.
    assert starting_vram_limit(stored) == MIN_GPU_RESERVATION_BYTES
    assert starting_vram_limit(2_000_000_000) == 2_000_000_000


@pytest.mark.spec("20261222-034800-ml-workers-admit-models-against-a-promised-measured-or-conservative-vram")
@pytest.mark.unit
def test_cuda_running_out_of_room_is_told_apart_from_the_arena_cap() -> None:
    assert is_gpu_resource_error(CUDNN_FULL)
    assert is_gpu_resource_error(CUDA_FULL)
    assert not is_gpu_resource_error(BFC_OOM)  # this session's own cap: grow it instead
    assert not is_gpu_resource_error(ValueError("input shape (2, 3) does not match (1, 96)"))
