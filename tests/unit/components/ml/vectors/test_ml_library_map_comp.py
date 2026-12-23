"""The library map's layout: similar vectors land together, placed vectors land where a fit would put them."""

from __future__ import annotations

import numpy as np
import pytest

from nomarr.components.ml.vectors.ml_library_map_comp import LAYOUT_ALGORITHMS, fit_layout, place_vectors
from nomarr.helpers.constants.library_map import MIN_SONGS_FOR_MAP


def _clusters(per_cluster: int = 40, dims: int = 32, seed: int = 0) -> tuple[np.ndarray, np.ndarray]:
    """Three well separated groups of vectors: ``(vectors, group of each row)``."""
    rng = np.random.default_rng(seed)
    centres = rng.normal(size=(3, dims)) * 4
    groups = np.repeat(np.arange(3), per_cluster)
    return (centres[groups] + rng.normal(size=(len(groups), dims)) * 0.3).astype(np.float32), groups


@pytest.mark.spec("20261223-055500-the-library-map-layout-is-a-stored-cache-computed-from-one-backbone-s-co")
@pytest.mark.unit
def test_vectors_of_one_sound_land_together_inside_the_unit_square() -> None:
    vectors, groups = _clusters()

    _, coordinates = fit_layout("pca", vectors)

    assert coordinates.shape == (len(vectors), 2)
    assert coordinates.min() >= 0.0
    assert coordinates.max() <= 1.0
    centres = np.stack([coordinates[groups == g].mean(axis=0) for g in range(3)])
    spread = max(coordinates[groups == g].std(axis=0).max() for g in range(3))
    gaps = [np.linalg.norm(centres[a] - centres[b]) for a in range(3) for b in range(a)]
    assert min(gaps) > 3 * spread  # groups are apart by more than their own width


@pytest.mark.spec("20261223-055500-the-library-map-layout-is-a-stored-cache-computed-from-one-backbone-s-co")
@pytest.mark.unit
def test_a_song_placed_through_the_stored_layout_lands_where_the_fit_put_it() -> None:
    vectors, _ = _clusters()
    fitted, coordinates = fit_layout("pca", vectors)

    placed = place_vectors(fitted, vectors[10:20])

    np.testing.assert_allclose(placed, coordinates[10:20], atol=1e-5)


@pytest.mark.spec("20261223-055500-the-library-map-layout-is-a-stored-cache-computed-from-one-backbone-s-co")
@pytest.mark.unit
def test_a_song_unlike_every_fitted_song_is_pulled_to_the_edge_not_off_the_map() -> None:
    vectors, _ = _clusters()
    fitted, _ = fit_layout("pca", vectors)
    stranger = np.full((1, vectors.shape[1]), 50.0, dtype=np.float32)
    stranger[0, ::2] *= -1

    placed = place_vectors(fitted, stranger)

    assert placed.min() >= 0.0
    assert placed.max() <= 1.0


@pytest.mark.spec("20261223-055500-the-library-map-layout-is-a-stored-cache-computed-from-one-backbone-s-co")
@pytest.mark.unit
def test_a_few_outliers_do_not_squash_everyone_else_into_the_middle() -> None:
    vectors, _ = _clusters(per_cluster=400)
    vectors[0] = vectors[0] * 100  # one very odd song

    _, coordinates = fit_layout("pca", vectors)

    assert coordinates[1:].max() - coordinates[1:].min() > 0.5  # the rest still fill the map


@pytest.mark.spec("20261223-055500-the-library-map-layout-is-a-stored-cache-computed-from-one-backbone-s-co")
@pytest.mark.unit
def test_a_rebuild_of_the_same_vectors_gives_the_same_map() -> None:
    vectors, _ = _clusters()

    first = fit_layout("pca", vectors)[1]
    second = fit_layout("pca", vectors.copy())[1]

    np.testing.assert_allclose(first, second, atol=1e-6)


@pytest.mark.spec("20261223-055500-the-library-map-layout-is-a-stored-cache-computed-from-one-backbone-s-co")
@pytest.mark.unit
def test_an_unknown_algorithm_and_too_few_songs_are_refused() -> None:
    vectors, _ = _clusters()

    with pytest.raises(ValueError, match="Unknown layout algorithm"):
        fit_layout("umap-from-the-future", vectors)
    with pytest.raises(ValueError, match="at least"):
        fit_layout("pca", vectors[: MIN_SONGS_FOR_MAP - 1])
    assert "pca" in LAYOUT_ALGORITHMS


@pytest.mark.spec("20261223-055500-the-library-map-builds-itself-places-new-songs-by-projection-and-rebuild")
@pytest.mark.unit
def test_a_build_stops_between_blocks_when_asked() -> None:
    vectors, _ = _clusters()

    with pytest.raises(InterruptedError):
        fit_layout("pca", vectors, should_stop=lambda: True)


@pytest.mark.spec("20261223-055500-the-library-map-builds-itself-places-new-songs-by-projection-and-rebuild")
@pytest.mark.unit
def test_a_build_reports_progress_that_reaches_its_total() -> None:
    vectors, _ = _clusters()
    seen: list[tuple[str, int, int]] = []

    fit_layout("pca", vectors, progress=lambda phase, done, total: seen.append((phase, done, total)))

    assert seen
    assert seen[-1][1] == seen[-1][2]
