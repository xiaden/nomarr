"""Temporal segmentation of a per-patch stream (the embedding research's ``temporal_global`` rule).

Patches are walked in time order. A patch joins the running section when it is
within ``threshold`` (unit-vector L2 distance) of the section's running
spherical centroid. When it is not, up to ``outlier_window`` following patches
are examined: if the stream returns within ``threshold`` the stray run is
*absorbed* (counted, not used) and the section continues; otherwise the section
ends and a new one starts at the stray run.

Silence is applied afterwards, as in the research: a section's usable members
are its non-absorbed, non-silent patches, and a section with none disappears.
This is a vector port of ``scripts/embedding_research/helpers/gram_segmentation``
(``derive_temporal_global_from_gram``); a test checks they produce the same cuts.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

OUTLIER_WINDOW = 3
_ZERO_CENTROID_NORM = np.float32(1e-6)


@dataclass(frozen=True)
class Section:
    """One section: patches ``[start, end)`` in time order, minus ``absorbed`` strays."""

    start: int
    end: int
    absorbed: tuple[int, ...]

    def members(self, usable: np.ndarray | None = None) -> np.ndarray:
        """Patch indices that represent the section (not absorbed; usable when a mask is given)."""
        indices = np.setdiff1d(np.arange(self.start, self.end), np.asarray(self.absorbed, dtype=np.int64))
        return indices if usable is None else indices[usable[indices]]


def unit_rows(stream: np.ndarray) -> np.ndarray:
    """Rows scaled to unit length (zero rows stay zero), float32."""
    values = np.asarray(stream, dtype=np.float32)
    norms = np.linalg.norm(values, axis=1, keepdims=True).astype(np.float32)
    return np.divide(values, np.where(norms > 0, norms, np.float32(1.0)), dtype=np.float32)


class _Running:
    """Running sum of unit rows, giving the distance from a row to the section's spherical centroid."""

    def __init__(self, unit: np.ndarray, first: int) -> None:
        self.unit = unit
        self.total = unit[first].astype(np.float64)

    def add(self, row: int) -> None:
        self.total += self.unit[row]

    def distance(self, row: int) -> float:
        norm = float(np.linalg.norm(self.total))
        vector = self.unit[row]
        row_sq = float(np.dot(vector, vector))
        if norm <= _ZERO_CENTROID_NORM:
            return float(np.sqrt(row_sq))
        return float(np.sqrt(max(row_sq + 1.0 - 2.0 * float(np.dot(vector, self.total)) / norm, 0.0)))


class _RunningMean:
    """Running mean of a scalar score stream; distance is the absolute difference from it."""

    def __init__(self, values: np.ndarray, first: int) -> None:
        self.values = values
        self.total = float(values[first])
        self.count = 1

    def add(self, row: int) -> None:
        self.total += float(self.values[row])
        self.count += 1

    def distance(self, row: int) -> float:
        return abs(float(self.values[row]) - self.total / self.count)


def _segment(count: int, start_running, threshold: float, outlier_window: int) -> list[Section]:
    if count == 0:
        return []
    sections: list[Section] = []
    running = start_running(0)
    start, absorbed = 0, []
    i = 1
    while i < count:
        if running.distance(i) <= threshold:
            running.add(i)
            i += 1
            continue
        stray = [i]
        j = i + 1
        returned = False
        while j < count and len(stray) <= outlier_window:
            if running.distance(j) <= threshold:
                absorbed.extend(stray)
                running.add(j)
                i = j + 1
                returned = True
                break
            stray.append(j)
            j += 1
        if not returned:
            sections.append(Section(start, stray[0], tuple(absorbed)))
            # The stray run seeds the next section.
            start, absorbed = stray[0], []
            running = start_running(stray[0])
            for row in stray[1:]:
                running.add(row)
            i = j
    sections.append(Section(start, count, tuple(absorbed)))
    return sections


def segment_stream(stream: np.ndarray, threshold: float, *, outlier_window: int = OUTLIER_WINDOW) -> list[Section]:
    """Cut a ``[n_patches, dim]`` embedding stream into time-ordered sections (see module docstring)."""
    unit = unit_rows(stream)
    return _segment(unit.shape[0], lambda first: _Running(unit, first), threshold, outlier_window)


def segment_scores(scores: np.ndarray, threshold: float, *, outlier_window: int = OUTLIER_WINDOW) -> list[Section]:
    """Cut a per-patch scalar score stream (one head label) with the same rule.

    Distance is the absolute difference from the section's running mean score.
    """
    values = np.asarray(scores, dtype=np.float64).reshape(-1)
    return _segment(values.shape[0], lambda first: _RunningMean(values, first), threshold, outlier_window)


def medoid(unit: np.ndarray, members: np.ndarray) -> int | None:
    """The member patch with the highest mean cosine to the other members (ties: earliest)."""
    if members.size == 0:
        return None
    block = unit[members] @ unit[members].T
    return int(members[int(np.argmax(block.mean(axis=1)))])


def silence_mask(loudness_db: np.ndarray, *, relative_db: float = 30.0, floor_db: float = -60.0) -> np.ndarray:
    """True where a patch is usable: not more than ``relative_db`` below the song's median, nor below ``floor_db``."""
    levels = np.asarray(loudness_db, dtype=np.float32)
    if levels.size == 0:
        return np.zeros(0, dtype=bool)
    usable: np.ndarray = (levels >= np.median(levels) - relative_db) & (levels >= floor_db)
    return usable
