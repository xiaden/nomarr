"""Telling ONNX Runtime's out-of-memory errors apart, and the next limit after one."""

from __future__ import annotations

import re

_OOM_PATTERN = re.compile(r"requested bytes of (\d+)")
# CUDA-side failures that mean "the device has no room", as opposed to this
# session's own arena cap: cuDNN/cuBLAS handle creation, raw cudaMalloc.
_GPU_RESOURCE_PATTERN = re.compile(
    r"CUDNN failure|CUBLAS failure|CUDA failure|cudaErrorMemoryAllocation|out of memory", re.IGNORECASE
)


def parse_oom_requested_bytes(error: BaseException) -> int | None:
    """Parse the requested-bytes value from a BFC arena OOM error message."""
    match = _OOM_PATTERN.search(str(error))
    if match is None:
        return None
    return int(match.group(1))


def is_gpu_resource_error(error: BaseException) -> bool:
    """True when CUDA itself ran out of room (not this session's arena cap)."""
    return parse_oom_requested_bytes(error) is None and _GPU_RESOURCE_PATTERN.search(str(error)) is not None


def grown_limit(session_limit: int, requested_bytes: int) -> int:
    """The limit to try after a session with *session_limit* asked for *requested_bytes* more than it had.

    At least 25% larger, so that a model settles in a few steps rather than one small step per allocation.
    """
    return max(int(session_limit * 1.25), session_limit + requested_bytes)
