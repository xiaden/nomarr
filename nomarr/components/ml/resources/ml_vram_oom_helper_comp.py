"""Helpers for parsing ONNX VRAM OOMs and updating stored model limits."""

from __future__ import annotations

import logging
import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from nomarr.persistence.db import Database

logger = logging.getLogger(__name__)

_OOM_PATTERN = re.compile(r"requested bytes of (\d+)")
# CUDA-side failures that mean "the device has no room", as opposed to this
# session's own arena cap: cuDNN/cuBLAS handle creation, raw cudaMalloc.
_GPU_RESOURCE_PATTERN = re.compile(
    r"CUDNN failure|CUBLAS failure|CUDA failure|cudaErrorMemoryAllocation|out of memory", re.IGNORECASE
)

MIN_GPU_RESERVATION_BYTES = 64 * 1024 * 1024
"""Starting arena cap for a model with no settled limit yet.

Models start small and grow on each arena OOM until they settle; the settled
cap is stored so the next load starts there. A stored 0 counts as unsettled:
ORT reads ``gpu_mem_limit=0`` as "no limit".
"""


def _fmt_bytes(n: int) -> str:
    """Format a byte count as a human-readable string (B / MB / GB)."""
    if n >= 1_073_741_824:
        return f"{n / 1_073_741_824:.2f} GB"
    if n >= 1_048_576:
        return f"{n / 1_048_576:.1f} MB"
    return f"{n} B"


def parse_oom_requested_bytes(error: BaseException) -> int | None:
    """Parse the requested-bytes value from a BFC arena OOM error message."""
    match = _OOM_PATTERN.search(str(error))
    if match is None:
        return None
    return int(match.group(1))


def is_gpu_resource_error(error: BaseException) -> bool:
    """True when CUDA itself ran out of room (not this session's arena cap)."""
    return parse_oom_requested_bytes(error) is None and _GPU_RESOURCE_PATTERN.search(str(error)) is not None


def starting_vram_limit(stored_bytes: int | None) -> int:
    """The arena cap to load with: the settled limit, or the small starting reservation."""
    return stored_bytes or MIN_GPU_RESERVATION_BYTES


def update_model_vram_from_oom(db: Database, model_path: str, session_limit: int, requested_bytes: int) -> int:
    """Grow a model's arena cap after a BFC arena OOM, store it and return it.

    The session's arena was full at ``session_limit`` and asked for ``requested_bytes`` more, so the
    new cap is at least their sum, and at least 25% larger, so a model settles in a few steps rather
    than one small step per allocation. When another worker has already stored a larger cap than this
    session ran with, that cap is used as it is: workers that run out at the same time do not add up.
    """
    stored = starting_vram_limit(db.app.get_model_vram_limit(model_path))
    if stored > session_limit:
        return stored
    new_limit = max(int(session_limit * 1.25), session_limit + requested_bytes)
    db.app.set_model_vram_limit(model_path, new_limit)
    logger.warning(
        "[vram] %s needs more GPU memory: its limit grows from %s to %s",
        model_path,
        _fmt_bytes(session_limit),
        _fmt_bytes(new_limit),
    )
    return new_limit
