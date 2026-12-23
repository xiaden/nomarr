"""The library map's layout algorithms: vectors in, a point on a flat map out.

An algorithm *fits* a projection to a library's vectors and returns a model that can place any vector,
including vectors that were not there at fit time (new songs), without refitting. The fitted model is
stored as bytes next to the layout. Algorithms are chosen by name from ``LAYOUT_ALGORITHMS``; to add one
(UMAP, t-SNE), implement :class:`LayoutAlgorithm` and register it, nothing else changes.

Coordinates leave this module scaled to the unit square: the same scaling, fitted on the library, is applied
to placed songs, so a placed song lands where a rebuild of the same library would roughly put it.
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

import numpy as np

from nomarr.helpers.constants.library_map import (
    DEFAULT_LAYOUT_ALGORITHM,
    EDGE_CLIP_SHARE,
    MIN_SONGS_FOR_MAP,
    PCA_COMPONENTS,
    PROJECTION_BLOCK,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    Progress = Callable[[str, int, int], None]
    ShouldStop = Callable[[], bool]


class LayoutAlgorithm(Protocol):
    """One way to lay vectors out on a plane."""

    name: str

    def fit(
        self,
        vectors: np.ndarray,
        params: Mapping[str, float],
        *,
        progress: Progress | None = None,
        should_stop: ShouldStop | None = None,
    ) -> FittedLayout:
        """Fit to *vectors* (float32 [songs, dims]) and return the model that places vectors."""
        ...

    def project(self, basis: bytes, vectors: np.ndarray) -> np.ndarray:
        """Raw plane coordinates (float32 [songs, 2]) of *vectors* through a stored *basis*."""
        ...


@dataclass(frozen=True, slots=True)
class FittedLayout:
    """A fitted layout: the algorithm's basis plus how its raw coordinates map onto the unit square."""

    algorithm: str
    params: dict[str, float]
    basis: bytes
    origin: tuple[float, float]  # raw coordinate at the unit square's lower-left corner
    scale: float  # raw units per unit-square unit (one scale for both axes: distances keep their shape)


def _unit_rows(vectors: np.ndarray, rows: slice) -> np.ndarray:
    """Rows of *vectors* scaled to length one (cosine geometry), as float32."""
    block = vectors[rows].astype(np.float32, copy=False)
    norms = np.linalg.norm(block, axis=1, keepdims=True)
    return block / np.where(norms > 0, norms, 1.0)


class PcaLayout:
    """Principal components of the length-normalised vectors: the two directions songs differ in most."""

    name = "pca"

    def fit(
        self,
        vectors: np.ndarray,
        params: Mapping[str, float],
        *,
        progress: Progress | None = None,
        should_stop: ShouldStop | None = None,
    ) -> FittedLayout:
        count, dims = vectors.shape
        total = np.zeros(dims, dtype=np.float64)
        gram = np.zeros((dims, dims), dtype=np.float64)
        steps = 2 * count
        for start in range(0, count, PROJECTION_BLOCK):
            if should_stop is not None and should_stop():
                raise InterruptedError
            block = _unit_rows(vectors, slice(start, start + PROJECTION_BLOCK))
            total += block.sum(axis=0, dtype=np.float64)
            gram += (block.T @ block).astype(np.float64)
            if progress is not None:
                progress("fitting", min(start + PROJECTION_BLOCK, count), steps)
        mean = total / count
        covariance = gram / count - np.outer(mean, mean)
        _, vectors_of = np.linalg.eigh(covariance)
        axes = vectors_of[:, ::-1][:, :PCA_COMPONENTS].astype(np.float32)  # largest first
        for column in range(axes.shape[1]):
            if (
                axes[np.argmax(np.abs(axes[:, column])), column] < 0
            ):  # a fixed sign, so a rebuild does not mirror the map
                axes[:, column] = -axes[:, column]
        basis = _save_basis(mean.astype(np.float32), axes)
        raw = np.empty((count, 2), dtype=np.float32)
        for start in range(0, count, PROJECTION_BLOCK):
            if should_stop is not None and should_stop():
                raise InterruptedError
            stop = min(start + PROJECTION_BLOCK, count)
            raw[start:stop] = self.project(basis, vectors[start:stop])
            if progress is not None:
                progress("fitting", count + stop, steps)
        origin, scale = _fit_unit_square(raw, float(params.get("edge_clip", EDGE_CLIP_SHARE)))
        return FittedLayout(self.name, dict(params), basis, origin, scale)

    def project(self, basis: bytes, vectors: np.ndarray) -> np.ndarray:
        mean, axes = _load_basis(basis)
        out = np.empty((vectors.shape[0], 2), dtype=np.float32)
        for start in range(0, vectors.shape[0], PROJECTION_BLOCK):
            stop = start + PROJECTION_BLOCK
            out[start:stop] = (_unit_rows(vectors, slice(start, stop)) - mean) @ axes[:, :2]
        return out


LAYOUT_ALGORITHMS: dict[str, LayoutAlgorithm] = {PcaLayout.name: PcaLayout()}
assert DEFAULT_LAYOUT_ALGORITHM in LAYOUT_ALGORITHMS


def _save_basis(mean: np.ndarray, axes: np.ndarray) -> bytes:
    buffer = io.BytesIO()
    np.savez(buffer, mean=mean, axes=axes)
    return buffer.getvalue()


def _load_basis(basis: bytes) -> tuple[np.ndarray, np.ndarray]:
    with np.load(io.BytesIO(basis), allow_pickle=False) as data:
        return data["mean"], data["axes"]


def _fit_unit_square(raw: np.ndarray, edge_clip: float) -> tuple[tuple[float, float], float]:
    """Origin and scale that fit the middle of *raw* into the unit square, centred, both axes at one scale."""
    low = np.quantile(raw, edge_clip, axis=0)
    high = np.quantile(raw, 1.0 - edge_clip, axis=0)
    span = float(max(high[0] - low[0], high[1] - low[1]))
    if not span > 0:
        span = 1.0
    centre = (low + high) / 2
    return (float(centre[0] - span / 2), float(centre[1] - span / 2)), span


def to_unit_square(layout: FittedLayout, raw: np.ndarray) -> np.ndarray:
    """Raw coordinates as unit-square coordinates (float32, clipped to the edge)."""
    origin = np.array(layout.origin, dtype=np.float32)
    scaled: np.ndarray = np.clip((raw - origin) / np.float32(layout.scale), 0.0, 1.0)
    return scaled.astype(np.float32)


def fit_layout(
    algorithm: str,
    vectors: np.ndarray,
    params: Mapping[str, float] | None = None,
    *,
    progress: Progress | None = None,
    should_stop: ShouldStop | None = None,
) -> tuple[FittedLayout, np.ndarray]:
    """Fit *algorithm* to *vectors*: the fitted layout and every vector's unit-square coordinates.

    Raises:
        ValueError: unknown algorithm, or fewer than ``MIN_SONGS_FOR_MAP`` vectors.
        InterruptedError: *should_stop* turned true between blocks.

    """
    if algorithm not in LAYOUT_ALGORITHMS:
        msg = f"Unknown layout algorithm {algorithm!r}; known: {', '.join(sorted(LAYOUT_ALGORITHMS))}"
        raise ValueError(msg)
    if vectors.shape[0] < MIN_SONGS_FOR_MAP:
        msg = f"A map needs at least {MIN_SONGS_FOR_MAP} songs with vectors"
        raise ValueError(msg)
    chosen = LAYOUT_ALGORITHMS[algorithm]
    fitted = chosen.fit(vectors, params or {}, progress=progress, should_stop=should_stop)
    return fitted, to_unit_square(fitted, chosen.project(fitted.basis, vectors))


def place_vectors(layout: FittedLayout, vectors: np.ndarray) -> np.ndarray:
    """Unit-square coordinates of vectors that were not there when *layout* was fitted."""
    return to_unit_square(layout, LAYOUT_ALGORITHMS[layout.algorithm].project(layout.basis, vectors))
