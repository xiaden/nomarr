"""The library map's layout: songs that sound alike land together, and new songs land beside the song they match."""

from __future__ import annotations

import numpy as np
import pytest

from nomarr.components.ml.vectors.ml_library_map_comp import LAYOUT_ALGORITHMS, fit_layout, place_vectors
from nomarr.helpers.constants.library_map import MIN_SONGS_FOR_MAP, SPACE_BALL_RADIUS
from nomarr.helpers.dataclasses.library_map_dataclass import MapPlaces


class _Drawn:
    """A layout algorithm whose coordinates are given."""

    name = "drawn"

    def __init__(self, raw: MapPlaces) -> None:
        self._raw = raw

    def fit(self, vectors: np.ndarray, **_: object) -> tuple[bytes, MapPlaces]:
        return b"", self._raw

    def project(self, basis: bytes, vectors: np.ndarray) -> MapPlaces:
        raise NotImplementedError


def _clusters(per_cluster: int = 40, dims: int = 32, seed: int = 0) -> tuple[np.ndarray, np.ndarray]:
    """Three well separated groups of vectors: ``(vectors, group of each row)``."""
    rng = np.random.default_rng(seed)
    centres = rng.normal(size=(3, dims)) * 4
    groups = np.repeat(np.arange(3), per_cluster)
    return (centres[groups] + rng.normal(size=(len(groups), dims)) * 0.3).astype(np.float32), groups


@pytest.mark.spec("20261223-055500-the-library-map-layout-is-a-stored-cache-computed-from-one-backbone-s-co")
@pytest.mark.unit
@pytest.mark.parametrize(("drawing", "dimensions"), [("plane", 2), ("space", 3)])
def test_vectors_of_one_sound_land_together_inside_the_unit_square_and_cube(drawing: str, dimensions: int) -> None:
    vectors, groups = _clusters()

    coordinates = getattr(fit_layout("umap", vectors)[1], drawing)

    assert coordinates.shape == (len(vectors), dimensions)
    assert coordinates.min() >= 0.0
    assert coordinates.max() <= 1.0
    centres = np.stack([coordinates[groups == g].mean(axis=0) for g in range(3)])
    spread = max(coordinates[groups == g].std(axis=0).max() for g in range(3))
    gaps = [np.linalg.norm(centres[a] - centres[b]) for a in range(3) for b in range(a)]
    assert min(gaps) > 3 * spread  # groups are apart by more than their own width


@pytest.mark.spec("20261223-055500-the-library-map-builds-itself-places-new-songs-by-projection-and-rebuild")
@pytest.mark.unit
@pytest.mark.parametrize("drawing", ["plane", "space"])
def test_a_new_song_lands_beside_the_fitted_song_it_sounds_most_like(drawing: str) -> None:
    vectors, _ = _clusters()
    new = vectors[::10]
    known = np.delete(vectors, np.arange(0, len(vectors), 10), axis=0)
    fitted, places = fit_layout("umap", known)

    placed = getattr(place_vectors(fitted, new), drawing)

    unit = lambda rows: rows / np.linalg.norm(rows, axis=1, keepdims=True)  # noqa: E731
    closest = np.argmax(unit(new) @ unit(known).T, axis=1)
    np.testing.assert_allclose(placed, getattr(places, drawing)[closest], atol=0.02)
    assert len(np.unique(placed, axis=0)) == len(new)  # none hides behind another


@pytest.mark.spec("20261223-055500-the-library-map-layout-is-a-stored-cache-computed-from-one-backbone-s-co")
@pytest.mark.unit
def test_songs_with_one_and_the_same_vector_do_not_break_the_map() -> None:
    vectors = np.ones((60, 8), dtype=np.float32)

    _, places = fit_layout("umap", vectors)

    for coordinates in (places.plane, places.space):
        assert np.isfinite(coordinates).all()
        assert len(np.unique(coordinates, axis=0)) > 1


@pytest.mark.spec("20261223-055500-the-library-map-layout-is-a-stored-cache-computed-from-one-backbone-s-co")
@pytest.mark.unit
def test_a_song_unlike_every_fitted_song_is_pulled_to_the_edge_not_off_the_map() -> None:
    vectors, _ = _clusters()
    fitted, _ = fit_layout("umap", vectors)
    stranger = np.full((1, vectors.shape[1]), 50.0, dtype=np.float32)
    stranger[0, ::2] *= -1

    placed = place_vectors(fitted, stranger)

    for coordinates in (placed.plane, placed.space):
        assert coordinates.min() >= 0.0
        assert coordinates.max() <= 1.0


@pytest.mark.spec("20261223-055500-the-library-map-layout-is-a-stored-cache-computed-from-one-backbone-s-co")
@pytest.mark.unit
def test_a_few_outliers_do_not_squash_everyone_else_into_the_middle(monkeypatch: pytest.MonkeyPatch) -> None:
    raw = np.random.default_rng(0).random((4000, 3)).astype(np.float32)
    raw[0] = 1000.0  # one song far away from all others
    monkeypatch.setitem(LAYOUT_ALGORITHMS, "with-an-outlier", _Drawn(MapPlaces(plane=raw[:, :2], space=raw)))

    _, places = fit_layout("with-an-outlier", np.ones((4000, 4), dtype=np.float32))

    assert np.ptp(places.plane[1:], axis=0).min() > 0.9  # the rest still fill the map
    assert places.plane[0].tolist() == [1.0, 1.0]
    from_middle = np.linalg.norm(places.space[1:] - 0.5, axis=1)
    assert np.quantile(from_middle, 0.98) == pytest.approx(SPACE_BALL_RADIUS, abs=0.01)
    assert places.space[0].tolist() == [1.0, 1.0, 1.0]


@pytest.mark.spec("20261223-055500-the-library-map-layout-is-a-stored-cache-computed-from-one-backbone-s-co")
@pytest.mark.unit
def test_a_rebuild_of_the_same_vectors_gives_the_same_map() -> None:
    vectors, _ = _clusters()

    first = fit_layout("umap", vectors)[1]
    second = fit_layout("umap", vectors.copy())[1]

    np.testing.assert_allclose(first.plane, second.plane, atol=1e-6)
    np.testing.assert_allclose(first.space, second.space, atol=1e-6)


@pytest.mark.spec("20261223-055500-the-library-map-layout-is-a-stored-cache-computed-from-one-backbone-s-co")
@pytest.mark.unit
def test_an_unknown_algorithm_and_too_few_songs_are_refused() -> None:
    vectors, _ = _clusters()

    with pytest.raises(ValueError, match="Unknown layout algorithm"):
        fit_layout("drawn-by-hand", vectors)
    with pytest.raises(ValueError, match="at least"):
        fit_layout("umap", vectors[: MIN_SONGS_FOR_MAP - 1])
    assert "umap" in LAYOUT_ALGORITHMS


@pytest.mark.spec("20261223-055500-the-library-map-builds-itself-places-new-songs-by-projection-and-rebuild")
@pytest.mark.unit
def test_a_build_stops_between_blocks_when_asked() -> None:
    vectors, _ = _clusters()

    with pytest.raises(InterruptedError):
        fit_layout("umap", vectors, should_stop=lambda: True)


@pytest.mark.spec("20261223-055500-the-library-map-builds-itself-places-new-songs-by-projection-and-rebuild")
@pytest.mark.unit
def test_a_build_reports_progress_that_reaches_its_total() -> None:
    vectors, _ = _clusters()
    seen: list[tuple[str, int, int]] = []

    fit_layout("umap", vectors, progress=lambda phase, done, total: seen.append((phase, done, total)))

    assert seen
    assert seen[-1][1] == seen[-1][2]
