"""Tests for the typed vector search service.

The service accepts a semantic ``SongIdentity`` locator, reads the typed
``db.ml`` vector intents (never an integer storage id), and returns
``VectorMatch`` values carrying the matched locator. Consumers encode the
opaque ``nom1`` wire token only at the interface boundary.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from nomarr.facades.vector_search import (
    MissingSeedVectorError,
    VectorIndexUnavailableError,
    VectorSearchFacade,
)
from nomarr.helpers.dataclasses.season_dataclass import SeasonalFilter
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.vector_dataclass import SongVector, VectorMatch


@pytest.fixture(autouse=True)
def _known_backbones(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("nomarr.facades.vector_search.discover_backbones", lambda _models_dir: ["effnet"])


@pytest.mark.spec("20261221-073412-a-similar-tracks-search-refuses-an-unknown-backbone-a-missing-index-and-")
@pytest.mark.unit
def test_unknown_backbone_is_invalid_input_not_unavailable() -> None:
    """See the record this names."""
    db = MagicMock()
    facade = VectorSearchFacade(db=db, config_svc=MagicMock())
    song = SongIdentity(
        library=LibraryIdentity(library_uuid="00000000-0000-0000-0000-000000000001"), normalized_path="a.flac"
    )

    with pytest.raises(ValueError, match="Unknown backbone"):
        facade.search_similar_tracks(song=song, backbone_id="nonexistent", limit=5)

    db.ml.has_vector_index.assert_not_called()


_LIB_ID = LibraryIdentity(library_uuid="6313b0d3-d270-57a8-9e0d-21e8255107e3", name="Music", root_path="/music")
_SEED_SONG = SongIdentity(library=_LIB_ID, normalized_path="songs/seed.mp3")


def _sid(path: str) -> SongIdentity:
    return SongIdentity(library=_LIB_ID, normalized_path=path)


def _sv(song: SongIdentity, vector: tuple[float, ...]) -> SongVector:
    return SongVector(
        song=song,
        backbone="effnet",
        vector=vector,
        model_suite_hash="suite",
        num_segments=1,
        segmentation_hash=None,
        genres=None,
    )


def _make_db() -> MagicMock:
    """Build a mock Database over the typed db.ml surface."""
    db = MagicMock()
    db.ml.has_vector_index.return_value = True
    db.ml.get_song_vector.return_value = _sv(_SEED_SONG, (0.1, 0.2, 0.3))
    db.ml.search_similar_vectors.return_value = ()
    db.seasonal.list_confirmed.return_value = {}
    return db


def _make_service(db: MagicMock) -> VectorSearchFacade:
    settings = {"seasonal_kept_out": "christmas"}
    return VectorSearchFacade(db=db, config_svc=MagicMock(get=lambda key, default=None: settings.get(key, default)))


def _match(path: str, score: float, vector: tuple[float, ...] | None) -> VectorMatch:
    return VectorMatch(song=_sid(path), backbone="effnet", score=score, vector=vector)


@pytest.mark.unit
class TestSearchSimilarTracksErrors:
    """503-before-404 and missing-seed behavior."""

    @pytest.mark.spec("20261221-073412-a-similar-tracks-search-refuses-an-unknown-backbone-a-missing-index-and-")
    def test_index_unavailable_raises_before_seed_lookup(self) -> None:
        db = _make_db()
        db.ml.has_vector_index.return_value = False
        service = _make_service(db)

        with pytest.raises(VectorIndexUnavailableError, match="No vector index available"):
            service.search_similar_tracks(_SEED_SONG, "effnet", limit=10)

        db.ml.get_song_vector.assert_not_called()

    @pytest.mark.spec("20261221-073412-a-similar-tracks-request-is-refused-when-the-seed-does-not-resolve-or-ha")
    def test_song_without_vector_raises_missing_seed(self) -> None:
        db = _make_db()
        db.ml.get_song_vector.return_value = None
        service = _make_service(db)

        with pytest.raises(MissingSeedVectorError, match="No vector found for backbone 'effnet'"):
            service.search_similar_tracks(_SEED_SONG, "effnet", limit=10)

        db.ml.search_similar_vectors.assert_not_called()

    @pytest.mark.spec("20261221-073410-a-song-locator-s-wire-form-is-the-nom1-prefix-plus-unpadded-url-safe-bas")
    def test_missing_seed_error_does_not_disclose_an_integer_handle(self) -> None:
        db = _make_db()
        db.ml.get_song_vector.return_value = None
        service = _make_service(db)

        with pytest.raises(MissingSeedVectorError) as exc_info:
            service.search_similar_tracks(_SEED_SONG, "effnet", limit=10)

        # The message names the backbone and nothing else: no row id, no path, no locator.
        assert str(exc_info.value) == ("No vector found for backbone 'effnet'. Track may not have been processed yet.")


@pytest.mark.unit
class TestSearchSimilarTracksSuccess:
    """Typed search and locator-carrying results."""

    @pytest.mark.spec("20261221-073412-vector-matches-below-min-score-are-dropped-after-the-limit-and-the-rest-")
    def test_filters_and_sorts_matches(self) -> None:
        db = _make_db()
        db.ml.search_similar_vectors.return_value = (
            _match("songs/a.mp3", 0.7, (0.7, 0.3)),
            _match("songs/b.mp3", 0.4, (0.4, 0.6)),
            _match("songs/c.mp3", -0.1, (0.0, 1.0)),
        )
        service = _make_service(db)

        results = service.search_similar_tracks(_SEED_SONG, "effnet", limit=10, min_score=0.6)

        assert results == [_match("songs/a.mp3", 0.7, (0.7, 0.3))]

    @pytest.mark.spec("20261221-073412-vector-matches-below-min-score-are-dropped-after-the-limit-and-the-rest-")
    def test_zero_threshold_keeps_zero_similarity_and_negative_threshold_keeps_negative(self) -> None:
        db = _make_db()
        db.ml.search_similar_vectors.return_value = (
            _match("songs/a.mp3", 0.0, (0.0, 1.0)),
            _match("songs/b.mp3", -0.2, (1.0, 0.0)),
        )
        service = _make_service(db)

        zero_results = service.search_similar_tracks(_SEED_SONG, "effnet", limit=10, min_score=0.0)
        negative_results = service.search_similar_tracks(_SEED_SONG, "effnet", limit=10, min_score=-0.2)

        assert zero_results == [_match("songs/a.mp3", 0.0, (0.0, 1.0))]
        assert negative_results == [
            _match("songs/a.mp3", 0.0, (0.0, 1.0)),
            _match("songs/b.mp3", -0.2, (1.0, 0.0)),
        ]
        assert db.ml.search_similar_vectors.call_args_list[0].kwargs["min_score"] == 0.0
        assert db.ml.search_similar_vectors.call_args_list[1].kwargs["min_score"] == -0.2

    @pytest.mark.spec("20261221-073412-vector-matches-below-min-score-are-dropped-after-the-limit-and-the-rest-")
    def test_default_min_score_keeps_zero_drops_negative(self) -> None:
        db = _make_db()
        db.ml.search_similar_vectors.return_value = (
            _match("songs/a.mp3", 0.0, (0.0, 1.0)),
            _match("songs/b.mp3", -0.2, (1.0, 0.0)),
        )
        service = _make_service(db)

        results = service.search_similar_tracks(_SEED_SONG, "effnet", limit=10)

        assert results == [_match("songs/a.mp3", 0.0, (0.0, 1.0))]

    @pytest.mark.spec("20261221-073412-vector-matches-below-min-score-are-dropped-after-the-limit-and-the-rest-")
    def test_skips_match_without_vector_payload(self) -> None:
        db = _make_db()
        db.ml.search_similar_vectors.return_value = (
            _match("songs/a.mp3", 0.9, None),
            _match("songs/b.mp3", 0.8, (0.1, 0.9)),
        )
        service = _make_service(db)

        results = service.search_similar_tracks(_SEED_SONG, "effnet", limit=10)

        assert results == [_match("songs/b.mp3", 0.8, (0.1, 0.9))]

    @pytest.mark.spec("20261223-194624-similar-songs-leave-out-confirmed-seasonal-songs-unless-the-starting-son")
    @pytest.mark.parametrize(
        ("source_is_seasonal", "expected"), [(False, SeasonalFilter("exclude", ("christmas",))), (True, None)]
    )
    @pytest.mark.proves(
        "A similar-tracks search from an ordinary song returns no song the user confirmed for a season kept out of everyday mixes; from a confirmed song of such a season it may."
    )
    def test_seasonal_songs_stay_out_unless_the_source_is_one(
        self, source_is_seasonal: bool, expected: SeasonalFilter | None
    ) -> None:
        db = _make_db()
        db.seasonal.list_confirmed.return_value = {_SEED_SONG: "christmas"} if source_is_seasonal else {}

        _make_service(db).search_similar_tracks(_SEED_SONG, "effnet", limit=10)

        assert db.ml.search_similar_vectors.call_args.kwargs["seasonal"] == expected
