"""Tests for ``nomarr.components.ml.resources.ml_vram_oom_helper_comp``."""

from __future__ import annotations

import pytest

from nomarr.components.ml.resources.ml_vram_oom_helper_comp import is_gpu_resource_error

BFC_OOM = RuntimeError(
    "bfc_arena.cc:358 AllocateRawInternal Available memory of 768 is smaller than requested bytes of 1024"
)
CUDNN_FULL = RuntimeError(
    "CUDNN failure 4000: CUDNN_STATUS_INTERNAL_ERROR ; GPU=0 ; file=cuda_stream_handle.cc ; expr=cudnnCreate(&cudnn_handle_);"
)
CUDA_FULL = RuntimeError("CUDA failure 2: out of memory ; GPU=0")


@pytest.mark.spec("20261222-034800-ml-workers-admit-models-against-a-promised-measured-or-conservative-vram")
@pytest.mark.proves(
    "A model that runs out during a song is loaded again with the same limit first, and the limit is raised only when a newly loaded model runs out."
)
@pytest.mark.unit
def test_cuda_running_out_of_room_is_told_apart_from_the_arena_cap() -> None:
    assert is_gpu_resource_error(CUDNN_FULL)
    assert is_gpu_resource_error(CUDA_FULL)
    assert not is_gpu_resource_error(BFC_OOM)  # this session's own cap: grow it instead
    assert not is_gpu_resource_error(ValueError("input shape (2, 3) does not match (1, 96)"))
