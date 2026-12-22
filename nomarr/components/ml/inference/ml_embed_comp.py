"""Embedding and segmentation utilities for ML inference.

Inference-agnostic helpers: load audio, segment, score, pool.
"""

from __future__ import annotations

import numpy as np


# Pooling
def pool_output_stream(values: list[float]) -> float:
    """Pool one song's raw per-segment head stream into its track-level raw score.

    This is the value calibration measures and later rescales, so histogram
    generation and tag reconstruction must both use it.
    """
    values_1d = np.asarray([float(value) for value in values], dtype=np.float32)
    if values_1d.size == 0:
        return 0.0
    return float(pool_scores(values_1d.reshape(-1, 1), mode="trimmed_mean", trim_perc=0.1, nan_policy="omit")[0])


def pool_scores(
    scores: np.ndarray,
    mode: str = "mean",
    *,
    trim_perc: float = 0.1,
    nan_policy: str = "omit",
) -> np.ndarray:
    """Pool segment-level scores into a single vector.
    - mode: "mean", "median", or "trimmed_mean"
    - trim_perc: for trimmed_mean, fraction to drop from each tail (0..0.4 recommended)
    - nan_policy: "omit" (ignore NaNs) or "propagate".
    """
    if scores.size == 0:
        return scores

    if nan_policy == "omit":
        # mask NaNs per-dimension
        mask = ~np.isnan(scores)
        # fallback: if a column is all NaN, set mask to zeros; we'll replace later
        col_all_nan = (~mask).all(axis=0)

        if mode == "mean":
            pooled = np.where(col_all_nan, 0.0, np.nanmean(scores, axis=0))
        elif mode == "median":
            pooled = np.where(col_all_nan, 0.0, np.nanmedian(scores, axis=0))
        elif mode == "trimmed_mean":
            pooled = _trimmed_mean(scores, trim_perc, axis=0)
            pooled = np.where(col_all_nan, 0.0, pooled)
        else:
            msg = f"Unknown pooling mode: {mode}"
            raise ValueError(msg)
        return pooled.astype(np.float32, copy=False)

    # nan_policy == "propagate"
    if mode == "mean":
        result: np.ndarray = np.mean(scores, axis=0).astype(np.float32, copy=False)
        return result
    if mode == "median":
        median_result: np.ndarray = np.median(scores, axis=0).astype(np.float32, copy=False)
        return median_result
    if mode == "trimmed_mean":
        return _trimmed_mean(scores, trim_perc, axis=0).astype(np.float32, copy=False)
    msg = f"Unknown pooling mode: {mode}"
    raise ValueError(msg)


def _trimmed_mean(scores: np.ndarray, trim_perc: float, axis: int = 0) -> np.ndarray:
    """Compute a symmetric trimmed mean along axis, ignoring NaNs."""
    if not (0.0 <= trim_perc < 0.5):
        msg = "trim_perc must be in [0, 0.5)"
        raise ValueError(msg)

    # Work column-wise to support NaN-robust behavior
    if axis != 0:
        scores = np.swapaxes(scores, axis, 0)

    num_rows = scores.shape[0]
    trim_count = int(np.floor(trim_perc * num_rows))
    if num_rows == 0:
        return np.array([], dtype=np.float32)

    result = np.zeros((scores.shape[1],), dtype=np.float32)
    for col_idx in range(scores.shape[1]):
        col = scores[:, col_idx]
        col = col[~np.isnan(col)]
        if col.size == 0:
            result[col_idx] = 0.0
            continue
        col.sort()
        lo = trim_count
        hi = max(trim_count, col.size - trim_count)
        trimmed = col[lo:hi] if hi > lo else col
        result[col_idx] = float(np.mean(trimmed)) if trimmed.size else 0.0

    if axis != 0:
        result = np.swapaxes(result, axis, 0)
    return result
