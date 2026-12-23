"""Song alchemy: the target vector of songs to add and songs to subtract."""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

from nomarr.components.ml.vectors.ml_vector_math_comp import unit
from nomarr.helpers.constants.song_mix import SONG_ALCHEMY_CANCEL_TOLERANCE

if TYPE_CHECKING:
    from collections.abc import Sequence


class AlchemyCancelledError(ValueError):
    """The added and subtracted songs cancel out: there is no direction left to search."""


def alchemy_target(
    added: Sequence[tuple[Sequence[float], float]], subtracted: Sequence[tuple[Sequence[float], float]]
) -> np.ndarray:
    """The unit vector of the weighted sum of the added songs' unit vectors minus the subtracted ones'.

    Each song is ``(vector, weight)``.

    Raises:
        ValueError: nothing is added.
        AlchemyCancelledError: the sum is shorter than ``SONG_ALCHEMY_CANCEL_TOLERANCE`` times the sum of the
            weights, which is what half-precision storage error alone can leave of one recording.

    """
    if not added:
        msg = "Song alchemy needs at least one song to add."
        raise ValueError(msg)
    total = np.zeros(len(added[0][0]), dtype=np.float64)
    weights = sum(w for _, w in added) + sum(w for _, w in subtracted)
    for vector, weight in added:
        total += weight * unit(np.asarray(vector))
    for vector, weight in subtracted:
        total -= weight * unit(np.asarray(vector))
    if float(np.linalg.norm(total)) < SONG_ALCHEMY_CANCEL_TOLERANCE * weights:
        msg = "The songs to add and subtract cancel each other out."
        raise AlchemyCancelledError(msg)
    return unit(total)
