"""UMAP for the library map: every song pulled towards its closest matches by sound, started from the widest PCA axes.

The published method (McInnes, Healy, Melville 2018) on numpy and scipy. ``umap-learn`` is not used: it would add
numba, llvmlite and scikit-learn and hold numpy back, and on this library the two drew the same map.

1. The start is the two widest principal axes (three for the map in space), so groups that differ most begin far apart.
2. A weighted graph joins each song to its ``UMAP_NEIGHBOURS`` closest songs by cosine.
3. For ``UMAP_EPOCHS`` rounds joined songs pull together and random pairs push apart, with a shrinking step.
   This is done twice over the same graph: once flat, once in space.

A new song takes the place of the fitted song it sounds most like. Averaging several matches was measured and kept
fewer of a song's true neighbours, because the matches of one song can sit in different islands.
"""

from __future__ import annotations

import io
from typing import TYPE_CHECKING

import numpy as np
from scipy.sparse import coo_matrix

from nomarr.components.ml.vectors.ml_sound_neighbour_comp import nearest_songs
from nomarr.helpers.constants.library_map import (
    PROJECTION_BLOCK,
    UMAP_CURVE_A,
    UMAP_CURVE_B,
    UMAP_EPOCHS,
    UMAP_GRADIENT_CLIP,
    UMAP_NEIGHBOURS,
    UMAP_PLACEMENT_AXES,
    UMAP_PLACEMENT_BLOCK,
    UMAP_PLACEMENT_LEAN,
    UMAP_PUSHES_PER_PULL,
    UMAP_SEED,
    UMAP_START_NOISE,
    UMAP_START_SPAN,
    UMAP_STEPS_PER_EPOCH,
)
from nomarr.helpers.dataclasses.library_map_dataclass import MapPlaces

if TYPE_CHECKING:
    from collections.abc import Callable

    Progress = Callable[[str, int, int], None]
    ShouldStop = Callable[[], bool]


class UmapLayout:
    """UMAP over the cosine neighbours of the vectors, started from their principal axes."""

    name = "umap"

    def fit(
        self, vectors: np.ndarray, *, progress: Progress | None = None, should_stop: ShouldStop | None = None
    ) -> tuple[bytes, MapPlaces]:
        count = vectors.shape[0]
        report = progress or (lambda _phase, _done, _total: None)
        mean, axes = _principal_axes(vectors, should_stop)
        reduced = _reduce(vectors, mean, axes)
        # A third of the progress is finding the neighbours, a third is each drawing.
        near, similarity = nearest_songs(
            vectors,
            UMAP_NEIGHBOURS,
            progress=lambda done, _total: report("fitting", done, 3 * count),
            should_stop=should_stop,
        )
        distance = np.maximum(1.0 - similarity.astype(np.float32), 0.0)
        edges = _edges(near, distance)

        def draw(axes_drawn: int, before: int) -> np.ndarray:
            return _draw(
                edges,
                reduced[:, :axes_drawn],
                progress=lambda epoch: report("fitting", before * count + count * epoch // UMAP_EPOCHS, 3 * count),
                should_stop=should_stop,
            )

        raw = MapPlaces(plane=draw(2, before=1), space=draw(3, before=2))
        buffer = io.BytesIO()
        np.savez(buffer, mean=mean, axes=axes, reduced=reduced.astype(np.float16), plane=raw.plane, space=raw.space)
        return buffer.getvalue(), raw

    def project(self, basis: bytes, vectors: np.ndarray) -> MapPlaces:
        """The place of each vector's closest fitted song, leaning a little the way the two differ.

        The lean keeps several new songs with one closest match from hiding behind each other.
        """
        with np.load(io.BytesIO(basis), allow_pickle=False) as data:
            mean, axes, plane, space = data["mean"], data["axes"], data["plane"], data["space"]
            fitted = data["reduced"].astype(np.float32)
        fitted_length = (fitted * fitted).sum(axis=1)
        out = MapPlaces(
            plane=np.empty((vectors.shape[0], 2), dtype=np.float32),
            space=np.empty((vectors.shape[0], 3), dtype=np.float32),
        )
        for start in range(0, vectors.shape[0], UMAP_PLACEMENT_BLOCK):
            rows = slice(start, start + UMAP_PLACEMENT_BLOCK)
            new = _reduce(vectors[rows], mean, axes)
            closest = np.argmin(fitted_length - 2.0 * (new @ fitted.T), axis=1)
            lean = UMAP_PLACEMENT_LEAN * (new - fitted[closest])
            out.plane[rows] = plane[closest] + lean[:, :2]
            out.space[rows] = space[closest] + lean[:, :3]
        return out


def _unit(block: np.ndarray) -> np.ndarray:
    """Rows scaled to length one (cosine geometry), as float32."""
    block = block.astype(np.float32, copy=False)
    norms = np.linalg.norm(block, axis=1, keepdims=True)
    scaled: np.ndarray = block / np.where(norms > 0, norms, 1.0)
    return scaled


def _principal_axes(vectors: np.ndarray, should_stop: ShouldStop | None) -> tuple[np.ndarray, np.ndarray]:
    """Mean of the length-normalised vectors and their ``UMAP_PLACEMENT_AXES`` widest directions, widest first."""
    count, dims = vectors.shape
    total = np.zeros(dims, dtype=np.float64)
    gram = np.zeros((dims, dims), dtype=np.float64)
    for start in range(0, count, PROJECTION_BLOCK):
        if should_stop is not None and should_stop():
            raise InterruptedError
        block = _unit(vectors[start : start + PROJECTION_BLOCK])
        total += block.sum(axis=0, dtype=np.float64)
        gram += block.T @ block
    mean = total / count
    _, directions = np.linalg.eigh(gram / count - np.outer(mean, mean))
    axes = directions[:, ::-1][:, :UMAP_PLACEMENT_AXES]
    # A fixed sign, so a rebuild does not mirror the map.
    axes = axes * np.where(axes[np.abs(axes).argmax(axis=0), np.arange(axes.shape[1])] < 0, -1.0, 1.0)
    return mean.astype(np.float32), axes.astype(np.float32)


def _reduce(vectors: np.ndarray, mean: np.ndarray, axes: np.ndarray) -> np.ndarray:
    """*vectors* on the principal axes: float32 [songs, axes]."""
    out = np.empty((vectors.shape[0], axes.shape[1]), dtype=np.float32)
    for start in range(0, vectors.shape[0], PROJECTION_BLOCK):
        rows = slice(start, start + PROJECTION_BLOCK)
        out[rows] = (_unit(vectors[rows]) - mean) @ axes
    return out


def _pull_strengths(distance: np.ndarray) -> np.ndarray:
    """How strongly each song is joined to each neighbour (0 to 1): UMAP's smooth nearest-neighbour weights.

    The closest neighbour gets 1. Each song has its own fall-off, chosen so that its strengths add up to
    log2(neighbours + 1): songs in crowded and in empty regions are joined equally well.
    """
    beyond = np.maximum(distance - distance[:, :1], 0.0).astype(np.float64)
    target = np.log2(distance.shape[1] + 1)
    low = np.zeros(len(distance))
    high = np.full(len(distance), np.inf)
    fall_off = np.ones(len(distance))
    for _ in range(64):
        total = np.exp(-beyond / fall_off[:, None]).sum(axis=1)
        if np.all(np.abs(total - target) < 1e-5):
            break
        too_wide = total > target
        high = np.where(too_wide, fall_off, high)
        low = np.where(too_wide, low, fall_off)
        fall_off = np.where(np.isinf(high), fall_off * 2, (low + high) / 2)
    # Equal distances have no fall-off that fits; UMAP then uses a thousandth of the mean distance.
    fall_off = np.maximum(fall_off, max(1e-3 * float(distance.mean()), 1e-12))
    strengths: np.ndarray = np.exp(-beyond / fall_off[:, None])
    return strengths


def _edges(near: np.ndarray, distance: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The graph's edges as ``(song, song, strength)``: joined if either song counts the other as close."""
    count, neighbours = near.shape
    one_way = coo_matrix(
        (_pull_strengths(distance).ravel(), (np.repeat(np.arange(count), neighbours), near.ravel())),
        shape=(count, count),
    ).tocsr()
    other_way = one_way.T.tocsr()
    graph = (one_way + other_way - one_way.multiply(other_way)).tocoo()
    strength = (graph.data / graph.data.max()).astype(np.float32)
    drawn = strength >= 1.0 / UMAP_EPOCHS  # weaker edges would never get a turn
    return graph.row[drawn].astype(np.int32), graph.col[drawn].astype(np.int32), strength[drawn]


def _draw(
    edges: tuple[np.ndarray, np.ndarray, np.ndarray],
    start: np.ndarray,
    *,
    progress: Callable[[int], None],
    should_stop: ShouldStop | None,
) -> np.ndarray:
    """Move the songs from their places in *start* until neighbours sit together: float32, the shape of *start*."""
    rng = np.random.default_rng(UMAP_SEED)
    count, dimensions = start.shape
    low = start.min(axis=0)
    span = start.max(axis=0) - low
    places: np.ndarray = (UMAP_START_SPAN * (start - low) / np.where(span > 0, span, 1.0)).astype(np.float32)
    # Songs with the same vector would start on one spot, where nothing can push them apart.
    places += rng.normal(scale=UMAP_START_NOISE, size=places.shape).astype(np.float32)
    left, right, strength = edges
    offset = rng.random(len(strength), dtype=np.float32)

    def move(songs: np.ndarray, by: np.ndarray) -> None:
        for axis in range(dimensions):
            places[:, axis] += np.bincount(songs, by[:, axis], minlength=count).astype(np.float32)

    for epoch in range(UMAP_EPOCHS):
        if should_stop is not None and should_stop():
            raise InterruptedError
        step = 1.0 - epoch / UMAP_EPOCHS
        # An edge gets a turn in a share of the epochs equal to its strength.
        turns = np.flatnonzero(np.floor(strength * (epoch + 1) + offset) > np.floor(strength * epoch + offset))
        rng.shuffle(turns)
        for chosen in np.array_split(turns, UMAP_STEPS_PER_EPOCH):
            a, b = left[chosen], right[chosen]
            pull = step * _force(places[a] - places[b], pull=True)
            move(a, pull)
            move(b, -pull)
            a = np.repeat(a, UMAP_PUSHES_PER_PULL)
            b = rng.integers(0, count, len(a), dtype=np.int32)
            move(a, step * _force(places[a] - places[b], pull=False))  # a song paired with itself: no force
        progress(epoch + 1)
    return places


def _force(apart: np.ndarray, *, pull: bool) -> np.ndarray:
    """The move of the first song of each pair along *apart* (first minus second), from UMAP's distance curve."""
    squared = (apart * apart).sum(axis=1)
    curve = 1.0 + UMAP_CURVE_A * np.power(squared, UMAP_CURVE_B)
    if pull:
        # The power is negative: a floor keeps two songs on one spot from dividing by zero.
        size = -2.0 * UMAP_CURVE_A * UMAP_CURVE_B * np.power(np.maximum(squared, 1e-12), UMAP_CURVE_B - 1.0) / curve
    else:
        size = 2.0 * UMAP_CURVE_B / ((0.001 + squared) * curve)
    force: np.ndarray = np.clip(size[:, None] * apart, -UMAP_GRADIENT_CLIP, UMAP_GRADIENT_CLIP)
    return force
