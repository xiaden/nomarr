"""Song alchemy target: weighted adds minus weighted subtracts, unit length."""

from __future__ import annotations

import numpy as np
import pytest

from nomarr.components.ml.vectors.ml_song_alchemy_comp import AlchemyCancelledError, alchemy_target

_X, _Y, _Z = [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]


@pytest.mark.spec("20261223-055551-song-alchemy-steers-a-target-vector-toward-added-songs-and-away-from-sub")
@pytest.mark.proves(
    "The target is the unit-normalised sum of the added songs' unit vectors times their weights minus the subtracted songs' unit vectors times their weights."
)
def test_the_target_is_the_unit_weighted_sum_of_adds_minus_subtracts() -> None:
    target = alchemy_target([(_X, 1.0), (_Y, 1.0)], [(_Z, 1.0)])
    assert np.allclose(target, np.array([1, 1, -1]) / np.sqrt(3), atol=1e-6)
    assert np.isclose(np.linalg.norm(target), 1.0)


@pytest.mark.spec("20261223-055551-song-alchemy-steers-a-target-vector-toward-added-songs-and-away-from-sub")
@pytest.mark.proves(
    "The target is the unit-normalised sum of the added songs' unit vectors times their weights minus the subtracted songs' unit vectors times their weights."
)
def test_a_higher_weight_pulls_the_target_harder_and_vector_length_does_not_matter() -> None:
    even = alchemy_target([(_X, 1.0), (_Y, 1.0)], [])
    heavy = alchemy_target([(_X, 1.0), (_Y, 5.0)], [])
    assert heavy[1] > even[1] > 0.7
    assert np.allclose(alchemy_target([([5.0, 0.0, 0.0], 1.0)], []), _X)


@pytest.mark.spec("20261224-131634-song-path-and-song-alchemy-build-playlists-by-moving-through-the-sound-s")
@pytest.mark.proves(
    "A request they cannot honour is refused with the reason, and never answered with a shorter or different list."
)
def test_an_empty_add_list_or_cancelling_inputs_are_refused() -> None:
    with pytest.raises(ValueError, match="at least one"):
        alchemy_target([], [(_X, 1.0)])
    with pytest.raises(AlchemyCancelledError):
        alchemy_target([(_X, 2.0)], [(_X, 2.0)])
