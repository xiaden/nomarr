"""Seasonal songs in personal playlists: left out of everyday mixes, and the only songs of a season's mix.

"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from nomarr.components.navidrome import playlist_builder_comp as builders
from nomarr.helpers.dataclasses.season_dataclass import SeasonalFilter
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.song_locator_codec import encode_song_locator
from nomarr.workflows.navidrome.generate_playlists_wf import generate_playlists

_LIB = LibraryIdentity(library_uuid="fe2223d4-9b05-47af-9714-e3f08a868b99", name="lib", root_path="/music")
_CAROL = SongIdentity(library=_LIB, normalized_path="carol.flac")
_POP = SongIdentity(library=_LIB, normalized_path="pop.flac")
_PROFILE = {"clusters": [{"label": "x", "centroid": [0.1, 0.2], "track_count": 1, "total_weight": 1.0}]}


def _plays() -> list[dict[str, object]]:
    return [{"file_id": encode_song_locator(song), "playcount": 3, "last_played": 1} for song in (_CAROL, _POP)]


def _run(types: list[str], **kwargs: object) -> tuple[MagicMock, MagicMock]:
    db = MagicMock()
    db.seasonal.list_confirmed.return_value = {_CAROL: "christmas"}
    builder = MagicMock(return_value=[{"playlist_type": types[0], "playlist_name": "n", "file_ids": ["a"] * 20}])
    with (
        patch("nomarr.workflows.navidrome.generate_playlists_wf.compute_taste_profile", return_value=_PROFILE) as taste,
        patch.dict("nomarr.workflows.navidrome.generate_playlists_wf._BUILDERS", {types[0]: builder}, clear=False),
    ):
        generate_playlists(
            db,
            user_id="u",
            top_plays=_plays(),  # type: ignore[arg-type]
            backbone_id="effnet",
            enabled_types=types,
            half_life_days=30.0,
            max_songs=10,
            min_songs=1,
            **kwargs,  # type: ignore[arg-type]
        )
    return taste, builder


@pytest.mark.spec("20261223-055921-confirmed-seasonal-songs-are-left-out-of-every-list-that-is-not-their-se")
@pytest.mark.unit
@pytest.mark.proves(
    "Plays of those songs are dropped from the taste profile unless the request is the seasonal mix or seasonal_songs is 'include'."
)
def test_plays_of_seasonal_songs_do_not_shape_an_everyday_taste_profile() -> None:
    taste, builder = _run(["universal"], kept_out=("christmas",))
    assert [p["file_id"] for p in taste.call_args.kwargs["top_plays"]] == [encode_song_locator(_POP)]
    assert builder.call_args.args[1]["kept_out"] == ("christmas",)


@pytest.mark.spec("20261223-055921-confirmed-seasonal-songs-are-left-out-of-every-list-that-is-not-their-se")
@pytest.mark.unit
@pytest.mark.proves(
    "Plays of those songs are dropped from the taste profile unless the request is the seasonal mix or seasonal_songs is 'include'."
)
def test_a_request_may_let_seasonal_songs_in() -> None:
    taste, builder = _run(["universal"], kept_out=())
    assert len(taste.call_args.kwargs["top_plays"]) == 2
    assert builder.call_args.args[1]["kept_out"] == ()


@pytest.mark.spec("20261223-055921-the-seasonal-mix-is-built-from-the-user-s-own-taste-restricted-to-confir")
@pytest.mark.unit
@pytest.mark.proves("Plays of seasonal songs are kept in the taste profile for this type only.")
def test_a_seasonal_mix_reads_every_play_and_carries_its_season() -> None:
    taste, builder = _run(["seasonal"], season="christmas", kept_out=("christmas",))
    assert len(taste.call_args.kwargs["top_plays"]) == 2
    assert builder.call_args.args[1]["season"] == "christmas"


def _ctx(**overrides: object) -> dict[str, object]:
    return {
        "backbone_id": "effnet",
        "clusters": [{"label": "x", "centroid": [0.1, 0.2], "track_count": 1, "total_weight": 1.0}],
        "max_songs": 5,
        "played_file_ids": [],
        "played_tracks": [],
        "max_genre_playlists": 5,
        "half_life_days": 30.0,
        "artist_repeat_step": 0.0,
        "genre_families": "",
        "kept_out": ("christmas",),
        "season": None,
        **overrides,
    }


def _search_db(songs: list[SongIdentity]) -> MagicMock:
    db = MagicMock()
    db.ml.embedding_counts.return_value = SimpleNamespace(cold_count=10)
    db.ml.search_similar_vectors.return_value = tuple(SimpleNamespace(song=s, score=0.9) for s in songs)
    db.library.list_songs_by_identity.side_effect = lambda songs_: [
        SimpleNamespace(normalized_path=s.normalized_path) for s in songs_
    ]
    db.library.list_song_tags_for_songs.return_value = {}
    return db


@pytest.mark.spec("20261223-055921-confirmed-seasonal-songs-are-left-out-of-every-list-that-is-not-their-se")
@pytest.mark.unit
@pytest.mark.parametrize(
    ("kept_out", "expected"), [(("christmas",), SeasonalFilter("exclude", ("christmas",))), ((), None)]
)
@pytest.mark.proves("Genre and other personal playlists search with the filter.")
def test_every_everyday_search_leaves_out_the_kept_out_seasons(kept_out: tuple[str, ...], expected: object) -> None:
    for build in (
        builders.build_familiar_playlist,
        builders.build_discovery_playlist,
        builders.build_hidden_gems_playlist,
        builders.build_universal_playlist,
    ):
        db = _search_db([_POP])
        build(db, _ctx(kept_out=kept_out, played_file_ids=[encode_song_locator(_POP)]))  # type: ignore[arg-type]
        assert db.ml.search_similar_vectors.call_args.kwargs["seasonal"] == expected, build.__name__


@pytest.mark.spec("20261223-055921-the-seasonal-mix-is-built-from-the-user-s-own-taste-restricted-to-confir")
@pytest.mark.unit
@pytest.mark.proves("seed an ANN search with the 'only' filter for that season")
def test_the_seasonal_builder_searches_only_its_season_and_names_the_mix() -> None:
    db = _search_db([_CAROL])
    (entry,) = builders.build_seasonal_playlist(db, _ctx(season="christmas"))  # type: ignore[arg-type]
    assert db.ml.search_similar_vectors.call_args.kwargs["seasonal"] == SeasonalFilter("only", ("christmas",))
    assert (entry["playlist_type"], entry["playlist_name"]) == ("seasonal_christmas", "Your Christmas Mix")
    assert entry["file_ids"] == [encode_song_locator(_CAROL)]


@pytest.mark.spec("20261223-055921-the-seasonal-mix-is-built-from-the-user-s-own-taste-restricted-to-confir")
@pytest.mark.unit
@pytest.mark.parametrize("season", [None, "easter", ""])
@pytest.mark.proves("A season with no confirmed songs or an unknown season returns an empty playlist.")
def test_a_seasonal_mix_for_no_known_season_is_empty(season: str | None) -> None:
    db = _search_db([_CAROL])
    assert builders.build_seasonal_playlist(db, _ctx(season=season)) == []  # type: ignore[arg-type]
    db.ml.search_similar_vectors.assert_not_called()
