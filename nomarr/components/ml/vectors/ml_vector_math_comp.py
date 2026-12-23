"""Unit-vector arithmetic shared by song paths and song alchemy."""

from __future__ import annotations

import numpy as np

from nomarr.helpers.constants.song_mix import SONG_PATH_OPPOSITE_TOLERANCE


class OppositeVectorsError(ValueError):
    """Two unit vectors point in opposite directions, so no single arc joins them."""


def unit(vector: np.ndarray) -> np.ndarray:
    """*vector* scaled to length 1 (float32); a zero vector is returned unchanged."""
    v = np.asarray(vector, dtype=np.float32)
    norm = float(np.linalg.norm(v))
    return v / norm if norm > 0 else v


def slerp(a: np.ndarray, b: np.ndarray, fraction: float) -> np.ndarray:
    """Point *fraction* of the way along the great-circle arc from unit vector *a* to unit vector *b*.

    Nearly identical vectors fall back to the straight line renormalised, so the result is always a unit
    vector.

    Raises:
        OppositeVectorsError: *a* and *b* are opposite (every great circle through *a* reaches *b*).

    """
    if float(np.linalg.norm(a + b)) < SONG_PATH_OPPOSITE_TOLERANCE:
        msg = "The two vectors are opposite; there is no single arc between them."
        raise OppositeVectorsError(msg)
    angle = float(np.arccos(np.clip(float(a @ b), -1.0, 1.0)))
    sine = float(np.sin(angle))
    if sine < 1e-6:
        return unit((1.0 - fraction) * a + fraction * b)
    mixed = (np.sin((1.0 - fraction) * angle) * a + np.sin(fraction * angle) * b) / sine
    return np.asarray(mixed, dtype=np.float32)
