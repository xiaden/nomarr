"""Tests for the typed ``find_similar_tracks`` workflow.

The workflow consumes typed :class:`SongVector` / :class:`VectorMatch` values
(never raw persistence keys), resolves the seed descriptor to an opaque
``nom1`` locator, excludes the seed track by comparing natural ``SongIdentity``,
and enriches matched identities through the shared descriptor builder. No
generated integer id crosses the workflow.
"""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import MagicMock

import pytest

from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.vector_dataclass import SongVector, VectorMatch
from nomarr.helpers.song_locator_codec import encode_song_locator
from nomarr.workflows.navidrome.find_similar_tracks_wf import find_similar_tracks

if TYPE_CHECKING:
    from nomarr.components.navidrome.descriptor_match_comp import TrackDescriptor

SEED: TrackDescriptor = {
    "title": "Seed",
    "artist": "Artist",
    "album": "Album",
    "album_artist": "",
    "duration_ms": None,
    "track_number": None,
    "disc_number": None,
    "year": None,
    "nomarr_file_key": None,
}

_LIB_ID = LibraryIdentity(library_uuid="6313b0d3-d270-47a8-9e0d-21e8255107e3", name="Music", root_path="/music")


def _sid(path: str) -> SongIdentity:
    return SongIdentity(library=_LIB_ID, normalized_path=path)


_SEED_SONG = _sid("songs/seed.mp3")
_SEED_TOKEN = encode_song_locator(_SEED_SONG)


def _descriptor(path: str, **overrides: object) -> TrackDescriptor:
    base: TrackDescriptor = {
        "title": "Song",
        "artist": "Artist",
        "album": "Album",
        "album_artist": "",
        "duration_ms": None,
        "track_number": None,
        "disc_number": None,
        "year": None,
        "nomarr_file_key": path,
    }
    base.update(overrides)  # type: ignore[typeddict-item]
    return base


def _seed_vector(song: SongIdentity = _SEED_SONG) -> SongVector:
    return SongVector(
        song=song,
        backbone="effnet",
        vector=(0.1, 0.2, 0.3),
        model_suite_hash="suite",
        num_segments=1,
        segmentation_hash=None,
        genres=None,
    )


def _make_db(
    *,
    seed_token: str | None = _SEED_TOKEN,
    seed_resolution_status: str = "",
    seed_song_vector: SongVector | None,
    descriptor_map: dict[SongIdentity, TrackDescriptor] | None = None,
) -> MagicMock:
    db = MagicMock()
    db.ml.get_song_vector.return_value = seed_song_vector
    db._seed_token = seed_token
    db._seed_resolution_status = seed_resolution_status
    db._descriptor_map = descriptor_map or {}
    return db


# Shared mutable state the fixture's search shim reads for per-test matches.
_captured_state: dict[str, object] = {"search": {}, "ann_matches": ()}


@pytest.fixture(autouse=True)
def comp_shims(monkeypatch: pytest.MonkeyPatch) -> None:
    """Route workflow component calls onto the mock DB surface."""
    _captured_state["ann_matches"] = ()
    _captured_state["search"] = {}

    def _resolve(db, seed_descriptor):  # type: ignore[no-untyped-def]
        return db._seed_token, db._seed_resolution_status

    def _search(db, *, backbone_id, seed_vector, result_limit, seasonal=None):  # type: ignore[no-untyped-def]
        _captured_state["search"] = {"result_limit": result_limit}
        return _captured_state["ann_matches"]

    def _descriptor_for_locator(db, locator):  # type: ignore[no-untyped-def]
        return db._descriptor_map.get(locator)

    monkeypatch.setattr(
        "nomarr.workflows.navidrome.find_similar_tracks_wf.resolve_seed_descriptor_to_file",
        _resolve,
    )
    monkeypatch.setattr(
        "nomarr.workflows.navidrome.find_similar_tracks_wf.search_similar_cold_track_vectors",
        _search,
    )
    monkeypatch.setattr(
        "nomarr.workflows.navidrome.find_similar_tracks_wf.descriptor_for_locator",
        _descriptor_for_locator,
    )


class TestFindSimilarTracksHappyPath:
    """Successful descriptor-based similarity flow on typed matches."""

    @pytest.mark.spec("20261221-061057-nomarr-s-navidrome-api-exchanges-portable-track-descriptors-never-databa")
    @pytest.mark.unit
    @pytest.mark.proves(
        "the descriptive fields a plugin can match on, such as title, artist, album, duration and track position"
    )
    def test_returns_portable_descriptors_excluding_seed(self) -> None:
        db = _make_db(
            seed_song_vector=_seed_vector(),
            descriptor_map={
                _sid("songs/a.mp3"): _descriptor(
                    "songs/a.mp3",
                    title="Song A",
                    artist="Artist A",
                    album="Album A",
                    album_artist="Album Artist A",
                    duration_ms=201200,
                    track_number=3,
                    disc_number=1,
                    year=2024,
                    nomarr_file_key="2",
                )
            },
        )
        _captured_state["ann_matches"] = (
            VectorMatch(song=_SEED_SONG, backbone="effnet", score=1.0),
            VectorMatch(song=_sid("songs/a.mp3"), backbone="effnet", score=0.0),
        )

        results = find_similar_tracks(SEED, count=10, backbone_id="effnet", db=db)

        assert len(results) == 1
        result = results[0]
        assert result["title"] == "Song A"
        assert result["artist"] == "Artist A"
        assert result["album"] == "Album A"
        assert result["album_artist"] == "Album Artist A"
        assert result["duration_ms"] == 201200
        assert result["track_number"] == 3
        assert result["disc_number"] == 1
        assert result["year"] == 2024
        assert result["nomarr_file_key"] == "2"
        assert result["score"] == 0.0

    @pytest.mark.spec("20261222-034755-a-generated-playlist-or-mix-lists-each-song-once-and-leaves-out-its-seed")
    @pytest.mark.unit
    @pytest.mark.proves("The seed and its copies are left out of the result")
    def test_returns_one_copy_per_song_and_no_copy_of_the_seed(self) -> None:
        """Requirement: similar tracks list each song once and never the seed song.

        Spec: duplicate library copies of a song do not appear twice in an Instant Mix.
        """
        db = _make_db(
            seed_song_vector=_seed_vector(),
            descriptor_map={
                _SEED_SONG: _descriptor("songs/seed.mp3", title="Da Funk", artist="Daft Punk"),
                _sid("songs/seed-copy.mp3"): _descriptor("songs/seed-copy.mp3", title="Da Funk", artist="Daft Punk"),
                _sid("songs/a.mp3"): _descriptor("songs/a.mp3", title="Cream Of The Crop", artist="Getdown"),
                _sid("songs/b.mp3"): _descriptor("songs/b.mp3", title="Cream of the Crop", artist="Getdown"),
                _sid("songs/c.mp3"): _descriptor("songs/c.mp3", title="Other", artist="Getdown"),
            },
        )
        _captured_state["ann_matches"] = tuple(
            VectorMatch(song=_sid(path), backbone="effnet", score=0.9)
            for path in ("songs/seed-copy.mp3", "songs/a.mp3", "songs/b.mp3", "songs/c.mp3")
        )

        results = find_similar_tracks(SEED, count=10, backbone_id="effnet", db=db)

        assert [r["nomarr_file_key"] for r in results] == ["songs/a.mp3", "songs/c.mp3"]

    @pytest.mark.spec("20261222-034755-a-generated-playlist-spreads-each-artist-across-the-list")
    @pytest.mark.unit
    @pytest.mark.proves("An artist's later songs move down the list")
    def test_spreads_out_an_artists_songs(self) -> None:
        """Requirement: Instant Mix follows the artist re-ranking (artist_rerank_comp)."""
        paths = [f"songs/big{i}.mp3" for i in range(7)] + ["songs/other.mp3"]
        descriptor_map = {
            _sid(p): _descriptor(p, title=f"Song {i}", artist="Big" if "big" in p else "Other")
            for i, p in enumerate(paths)
        }
        db = _make_db(seed_song_vector=_seed_vector(), descriptor_map=descriptor_map)
        _captured_state["ann_matches"] = tuple(VectorMatch(song=_sid(p), backbone="effnet", score=0.9) for p in paths)

        results = find_similar_tracks(SEED, count=6, backbone_id="effnet", db=db)

        # count 6 -> step 1: Big's k-th song sits at 2k, so Other (rank 7) beats Big's 5th (8).
        assert [r["nomarr_file_key"] for r in results] == [*paths[:4], "songs/other.mp3", paths[4]]

    @pytest.mark.spec("20261221-061019-navidrome-data-remains-owned-by-the-plugin-and-crosses-nomarr-only-as-re")
    @pytest.mark.unit
    @pytest.mark.proves("must not recreate local Navidrome tables, repositories, or synchronization state")
    def test_does_not_use_navidrome_song_map_table(self) -> None:
        db = _make_db(
            seed_song_vector=_seed_vector(),
            descriptor_map={_sid("songs/match-1.mp3"): _descriptor("songs/match-1.mp3")},
        )
        _captured_state["ann_matches"] = (VectorMatch(song=_sid("songs/match-1.mp3"), backbone="effnet", score=0.5),)

        find_similar_tracks(SEED, count=10, backbone_id="effnet", db=db)

        assert db.app.mock_calls == []


class TestFindSimilarTracksErrors:
    """Error conditions in the descriptor flow."""

    @pytest.mark.spec("20261221-073412-a-similar-tracks-request-is-refused-when-the-seed-does-not-resolve-or-ha")
    @pytest.mark.unit
    @pytest.mark.proves("the seed descriptor does not resolve to a library song")
    def test_raises_when_seed_descriptor_not_resolved(self) -> None:
        db = _make_db(seed_token=None, seed_resolution_status="descriptor_unresolved", seed_song_vector=None)

        with pytest.raises(ValueError, match="Seed descriptor could not be resolved"):
            find_similar_tracks(SEED, count=10, backbone_id="effnet", db=db)

    @pytest.mark.spec("20261221-073412-a-similar-tracks-request-is-refused-when-the-seed-does-not-resolve-or-ha")
    @pytest.mark.unit
    @pytest.mark.proves("or the seed has no stored vector")
    def test_raises_when_no_vector_exists(self) -> None:
        db = _make_db(seed_song_vector=None)

        with pytest.raises(ValueError, match="No vector embedding found"):
            find_similar_tracks(SEED, count=10, backbone_id="effnet", db=db)


class TestFindSimilarTracksSeasonalSongs:
    """Confirmed seasonal songs stay out of an instant mix unless asked for."""

    @staticmethod
    def _run(monkeypatch: pytest.MonkeyPatch, *, confirmed: set[SongIdentity], **kwargs: object) -> object:
        seen: dict[str, object] = {}

        def _search(db, *, backbone_id, seed_vector, result_limit, seasonal=None):  # type: ignore[no-untyped-def]
            seen["seasonal"] = seasonal
            return ()

        monkeypatch.setattr(
            "nomarr.workflows.navidrome.find_similar_tracks_wf.search_similar_cold_track_vectors",
            _search,
        )
        db = _make_db(seed_song_vector=_seed_vector())
        db.seasonal.list_confirmed.return_value = confirmed
        find_similar_tracks(SEED, count=10, backbone_id="effnet", db=db, **kwargs)  # type: ignore[arg-type]
        return seen["seasonal"]

    @pytest.mark.spec("20261223-055921-confirmed-seasonal-songs-are-left-out-of-every-list-that-is-not-their-se")
    @pytest.mark.unit
    @pytest.mark.proves(
        "Instant Mix (similar-track), song path and song alchemy exclude unless a seed song is itself confirmed for a kept-out season or seasonal_songs is 'include'."
    )
    def test_everyday_seed_excludes_seasonal_songs(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from nomarr.helpers.dataclasses.season_dataclass import SeasonalFilter

        assert self._run(monkeypatch, confirmed=set(), kept_out=("christmas",)) == SeasonalFilter(
            "exclude", ("christmas",)
        )

    @pytest.mark.spec("20261223-055921-confirmed-seasonal-songs-are-left-out-of-every-list-that-is-not-their-se")
    @pytest.mark.unit
    @pytest.mark.proves(
        "Instant Mix (similar-track), song path and song alchemy exclude unless a seed song is itself confirmed for a kept-out season or seasonal_songs is 'include'."
    )
    def test_seasonal_seed_and_include_flag_lift_the_exclusion(self, monkeypatch: pytest.MonkeyPatch) -> None:
        assert self._run(monkeypatch, confirmed={_SEED_SONG}, kept_out=("christmas",)) is None
        assert self._run(monkeypatch, confirmed=set(), kept_out=()) is None
