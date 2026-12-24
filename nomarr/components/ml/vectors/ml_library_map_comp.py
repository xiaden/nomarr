"""The library map's layout algorithms: vectors in, a point on a flat map out.

An algorithm *fits* a layout to a library's vectors and returns what it needs to place any vector later,
including vectors that were not there at fit time (new songs), without refitting. That basis is
stored as bytes next to the layout. Algorithms are chosen by name from ``LAYOUT_ALGORITHMS``; to add one,
implement :class:`LayoutAlgorithm` and register it, nothing else changes.

Coordinates leave this module scaled to the unit square: the same scaling, fitted on the library, is applied
to placed songs, so a placed song lands among the songs it was placed by.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

import numpy as np

from nomarr.components.ml.vectors.ml_umap_layout_comp import UmapLayout
from nomarr.helpers.constants.library_map import DEFAULT_LAYOUT_ALGORITHM, EDGE_CLIP_SHARE, MIN_SONGS_FOR_MAP

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    Progress = Callable[[str, int, int], None]
    ShouldStop = Callable[[], bool]


class LayoutAlgorithm(Protocol):
    """One way to lay vectors out on a plane."""

    name: str

    def fit(
        self, vectors: np.ndarray, *, progress: Progress | None = None, should_stop: ShouldStop | None = None
    ) -> tuple[bytes, np.ndarray]:
        """Lay *vectors* (float32 [songs, dims]) out: the basis that places vectors, and their raw coordinates."""
        ...

    def project(self, basis: bytes, vectors: np.ndarray) -> np.ndarray:
        """Raw plane coordinates (float32 [songs, 2]) of new *vectors* through a stored *basis*."""
        ...


@dataclass(frozen=True, slots=True)
class FittedLayout:
    """A fitted layout: the algorithm's basis plus how its raw coordinates map onto the unit square."""

    algorithm: str
    params: dict[str, float]
    basis: bytes
    origin: tuple[float, float]  # raw coordinate at the unit square's lower-left corner
    scale: float  # raw units per unit-square unit (one scale for both axes: distances keep their shape)


LAYOUT_ALGORITHMS: dict[str, LayoutAlgorithm] = {UmapLayout.name: UmapLayout()}
assert DEFAULT_LAYOUT_ALGORITHM in LAYOUT_ALGORITHMS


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
    settings = dict(params or {})
    basis, raw = LAYOUT_ALGORITHMS[algorithm].fit(vectors, progress=progress, should_stop=should_stop)
    origin, scale = _fit_unit_square(raw, settings.get("edge_clip", EDGE_CLIP_SHARE))
    fitted = FittedLayout(algorithm, settings, basis, origin, scale)
    return fitted, to_unit_square(fitted, raw)


def place_vectors(layout: FittedLayout, vectors: np.ndarray) -> np.ndarray:
    """Unit-square coordinates of vectors that were not there when *layout* was fitted."""
    return to_unit_square(layout, LAYOUT_ALGORITHMS[layout.algorithm].project(layout.basis, vectors))
