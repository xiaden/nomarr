"""Which mood each song has most of, compared with the rest of the library."""

from __future__ import annotations

import numpy as np
from scipy.stats import rankdata

from nomarr.helpers.constants.library_map import NO_MOOD_CODE

_STRENGTH_LEVELS = 255


def strongest_moods(scores: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The mood each song ranks highest in, and how strongly: two uint8 arrays, one entry per song.

    *scores* is [songs, moods], ``nan`` where a song has no score. Every mood is ranked over the library first, so the
    moods compete on equal terms however their scores are spread. A song with no score at all gets ``NO_MOOD_CODE``.
    The strength runs from 0 (the least pronounced song of the library) to 255 (the most).
    """
    scored = ~np.isnan(scores)
    share = np.zeros(scores.shape, dtype=np.float64)
    for mood in range(scores.shape[1]):
        rows = scored[:, mood]
        if rows.any():
            share[rows, mood] = rankdata(scores[rows, mood]) / rows.sum()
    known = scored.any(axis=1)
    codes = np.full(len(scores), NO_MOOD_CODE, dtype=np.uint8)
    codes[known] = share[known].argmax(axis=1)
    strength = np.zeros(len(scores), dtype=np.uint8)
    if known.any():
        strength[known] = np.rint(rankdata(share[known].max(axis=1)) / known.sum() * _STRENGTH_LEVELS)
    return codes, strength
