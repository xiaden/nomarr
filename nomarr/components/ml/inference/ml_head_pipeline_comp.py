"""Head pipeline component: parallel head inference for ONNX classification heads.

Owns the reusable thread pool for parallel head predictions and exposes:
- ``run_single_head``   — process one head prediction (thread-safe).
- ``run_backbone_heads`` — dispatch all heads for a backbone in parallel.
- ``shutdown_head_pool`` — orderly pool teardown (call on worker exit).

Kept separate from the workflow layer so the pool lifecycle and inference
dispatch logic can be tested and reasoned about independently of orchestration.
"""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import TYPE_CHECKING, Any

from nomarr.helpers.dto.ml_dto import ProcessHeadPredictionsResult, RawOutputStream, SingleHeadResult
from nomarr.helpers.time_helper import internal_ms

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    import numpy as np

    from nomarr.components.ml.onnx.ml_head import ONNXHeadModel

logger = logging.getLogger(__name__)

# Reusable thread pool for parallel head predictions.
# Capped at 12 workers (max heads per backbone group). Lives for the process
# lifetime — avoids repeated pool creation/teardown overhead per file.
_HEAD_POOL = ThreadPoolExecutor(max_workers=12, thread_name_prefix="head")


def shutdown_head_pool() -> None:
    """Shut down the module-level head prediction thread pool.

    Safe to call multiple times or when the pool has already exited.
    Called by the worker during cleanup to ensure a bounded exit time.

    """
    _HEAD_POOL.shutdown(wait=True, cancel_futures=True)


def _make_predict(m: ONNXHeadModel, e: np.ndarray) -> Callable[[], np.ndarray]:
    """Pre-resolve a predictor closure binding an ONNX session + embedding matrix.

    Hoisting resolution to the caller avoids per-thread cache lookup + lock
    contention inside the ThreadPoolExecutor workers.
    """

    def _fn() -> np.ndarray:
        return m.run(e)

    return _fn


def _precomputed_predict(scores: np.ndarray) -> Callable[[], np.ndarray]:
    """A predictor returning scores a fused graph already computed for this head."""
    return lambda: scores


def run_single_head(head_model: ONNXHeadModel, predict_fn: Callable[[], np.ndarray]) -> SingleHeadResult:
    """Run a single head and keep its raw per-patch scores.

    Thread-safe: all inputs are read-only, all outputs returned via SingleHeadResult.
    ONNX inference releases the GIL so multiple heads get real parallelism. What the
    scores mean for the song is decided from them later (``decide_song_moods``).

    Args:
        head_model: ONNX head model wrapper (provides labels, sidecar, name, etc.).
        predict_fn: Pre-resolved cached predictor closure that calls head_model.run().
            Hoisting resolution to the caller avoids per-thread cache lookup + lock contention.

    """
    t_head = internal_ms()
    try:
        segment_scores = predict_fn()
        # A head without labels or with a single score per song has no streams to keep.
        raw_output_streams: list[RawOutputStream] | None = None
        if segment_scores.ndim == 2 and len(head_model.meta.labels) > 0:
            raw_output_streams = [
                RawOutputStream(output_index=i, values=[float(x) for x in segment_scores[:, i]])
                for i in range(segment_scores.shape[1])
            ]
    except (RuntimeError, ValueError) as e:
        logger.error(f"[processor] Processing error for {head_model.name}: {e}", exc_info=True)
        return SingleHeadResult(
            head_name=head_model.name,
            status="error_processing",
            error=str(e),
            elapsed_ms=internal_ms().value - t_head.value,
        )
    return SingleHeadResult(
        head_name=head_model.name,
        status="success",
        model_path=head_model.meta.model_path,
        raw_output_streams=raw_output_streams,
        elapsed_ms=internal_ms().value - t_head.value,
    )


def run_heads(
    backbone_heads: list[ONNXHeadModel],
    embeddings_2d: np.ndarray,
    precomputed: Mapping[str, np.ndarray] | None = None,
) -> ProcessHeadPredictionsResult:
    """Process all head predictions for a single backbone using cached embeddings.

    Runs heads in parallel via a reusable module-level ThreadPoolExecutor (_HEAD_POOL).
    Predictor resolution is hoisted to the main thread to avoid per-thread cache
    lookup + lock contention. The dispatched threads only call predict_fn() which
    releases the GIL for real CPU parallelism.

    Args:
        backbone_heads: List of heads for this backbone.
        embeddings_2d: Pre-computed embeddings.
        precomputed: Per-patch scores already computed for each head, keyed by model stem
            (a fused pipeline graph runs the heads itself); those heads are not run again.

    Returns:
        ProcessHeadPredictionsResult with per-head outcomes.

    """
    # Pre-resolve cached predictors on the main thread (no lock contention).
    # Each predict_fn is a lightweight closure binding the ONNX session + embeddings.
    predict_fns: dict[str, Callable[[], np.ndarray]] = {
        hm.name: (
            _precomputed_predict(precomputed[hm.meta.model_stem])
            if precomputed is not None and hm.meta.model_stem in precomputed
            else _make_predict(hm, embeddings_2d)
        )
        for hm in backbone_heads
    }

    head_results_list: list[SingleHeadResult] = []
    n_heads = len(backbone_heads)
    if n_heads > 1:
        futures = {_HEAD_POOL.submit(run_single_head, hm, predict_fns[hm.name]): hm.name for hm in backbone_heads}
        head_results_list.extend(fut.result() for fut in as_completed(futures))
        logger.debug("[processor] Parallel heads complete (%d heads)", n_heads)
    else:
        head_results_list.extend(run_single_head(hm, predict_fns[hm.name]) for hm in backbone_heads)

    # Merge results sequentially (safe dict mutations)
    heads_succeeded = 0
    head_results: dict[str, Any] = {}
    raw_output_streams_by_model_path: dict[str, list[RawOutputStream]] = {}
    per_head_timings: dict[str, float] = {}
    for r in head_results_list:
        per_head_timings[r.head_name] = r.elapsed_ms
        if r.status == "success":
            heads_succeeded += 1
            if r.raw_output_streams is not None:
                raw_output_streams_by_model_path[r.model_path or r.head_name] = r.raw_output_streams
            head_results[r.head_name] = {"status": "success"}
        else:
            head_results[r.head_name] = {"status": "error", "error": r.error}
    return ProcessHeadPredictionsResult(
        heads_succeeded=heads_succeeded,
        head_results=head_results,
        raw_output_streams_by_model_path=raw_output_streams_by_model_path,
        per_head_timings=per_head_timings,
    )
