"""Song similarity as optimal transport between weighted sections.

The two songs' sections are weighted against each other so that a large portion of song A matching a
small portion of song B gets no unfair advantage.

Each song is its sections' medoids (unit vectors) with weights = share of the song's
audible duration (``SongSections``). The similarity of A and B is the mean cosine along the
cheapest way to move all of A's weight onto B's sections, where no section of B can take
more than its own weight. So 90% of A cannot all land on the 10% of B that sounds like it:
the other 80% must go somewhere else in B, and pays for how different that is.

Solved as entropic optimal transport (Sinkhorn) in the log domain, batched over many
candidate songs at once: candidates' sections are padded to a common count with zero
weight. With cost = 1 - cosine in [0, 2] and ``epsilon`` = 0.02 the result is within a
fraction of a percent of exact transport.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    from nomarr.components.ml.segmentation.ml_section_similarity_comp import SectionIndex, SongSections

EPSILON = 0.02
MAX_ITERATIONS = 300
TOLERANCE = 1e-4  # largest change in the potentials between iterations, in cost units


def _logsumexp(values: np.ndarray, axis: int) -> np.ndarray:
    top = np.max(values, axis=axis, keepdims=True)
    top = np.where(np.isfinite(top), top, 0.0)
    result: np.ndarray = np.squeeze(top, axis=axis) + np.log(np.sum(np.exp(values - top), axis=axis))
    return result


def transport_similarity(
    seed: SongSections,
    vectors: np.ndarray,
    weights: np.ndarray,
    *,
    epsilon: float = EPSILON,
) -> np.ndarray:
    """Transport similarity of the seed to each of N candidates.

    ``vectors`` is ``[N, M, dim]`` (unit rows) and ``weights`` ``[N, M]`` (each row sums to 1,
    padding sections have weight 0). Returns ``[N]`` mean cosines in [-1, 1].
    """
    a = seed.weights.astype(np.float64)  # [k]
    cos = np.einsum("kd,nmd->nkm", seed.vectors.astype(np.float32), vectors.astype(np.float32)).astype(np.float64)
    cost = 1.0 - cos  # [N, k, M]
    log_a = np.log(np.maximum(a, 1e-300))[None, :]  # [1, k]
    b = weights.astype(np.float64)
    log_b = np.where(b > 0, np.log(np.maximum(b, 1e-300)), -np.inf)  # [N, M]
    f = np.zeros(cost.shape[:2])  # [N, k]
    g = np.where(b > 0, 0.0, -np.inf)  # [N, M]
    for _ in range(MAX_ITERATIONS):
        f_new = epsilon * log_a - epsilon * _logsumexp((g[:, None, :] - cost) / epsilon, axis=2)
        g_new = epsilon * log_b - epsilon * _logsumexp((f_new[:, :, None] - cost) / epsilon, axis=1)
        g_new = np.where(b > 0, g_new, -np.inf)
        real = b > 0  # padding potentials are -inf; compare only real sections
        change = np.max(np.abs(np.where(real, g_new, 0.0) - np.where(real, g, 0.0)), initial=0.0)
        f, g = f_new, g_new
        if change < TOLERANCE:
            break
    plan = np.exp((f[:, :, None] + g[:, None, :] - cost) / epsilon)  # [N, k, M]
    plan /= np.maximum(plan.sum(axis=(1, 2), keepdims=True), 1e-300)
    similarity: np.ndarray = np.sum(plan * cos, axis=(1, 2)).astype(np.float32)
    return similarity


def transport_scores(seed: SongSections, index: SectionIndex, songs: np.ndarray, *, batch: int = 512) -> np.ndarray:
    """Transport similarity of the seed to the given songs (positions in ``index.keys``)."""
    counts = np.diff(index.offsets)
    out = np.empty(songs.size, dtype=np.float32)
    for start in range(0, songs.size, batch):
        chunk = songs[start : start + batch]
        width = int(counts[chunk].max()) if chunk.size else 0
        vectors = np.zeros((chunk.size, width, index.vectors.shape[1]), dtype=np.float32)
        weights = np.zeros((chunk.size, width), dtype=np.float64)
        for row, song in enumerate(chunk):
            lo, hi = int(index.offsets[song]), int(index.offsets[song + 1])
            vectors[row, : hi - lo] = index.vectors[lo:hi]
            weights[row, : hi - lo] = index.weights[lo:hi]
        out[start : start + chunk.size] = transport_similarity(seed, vectors, weights)
    return out
