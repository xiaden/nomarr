"""Talk (recordings of people talking) is left out of every list the workflows make, inside the search."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from nomarr.components.navidrome import playlist_builder_comp as builders
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.song_locator_codec import encode_song_locator
from nomarr.workflows.navidrome.generate_playlists_wf import generate_playlists
from nomarr.workflows.song_mix import find_song_alchemy, find_song_alchemy_wf, find_song_path, find_song_path_wf

_LIB = LibraryIdentity(library_uuid="fe2223d4-9b05-47af-9714-e3f08a868b99", name="lib", root_path="/music")
_SKIT = SongIdentity(library=_LIB, normalized_path="skit.flac")
_POP = SongIdentity(library=_LIB, normalized_path="pop.flac")
_ROCK = SongIdentity(library=_LIB, normalized_path="rock.flac")
_TALK = frozenset({_SKIT})
_PROFILE = {"clusters": [{"label": "x", "centroid": [0.1, 0.2], "track_count": 1, "total_weight": 1.0}]}

_LEAVES_OUT = (
    "Nomarr leaves them out of personal playlists, mixes, similar songs, song paths and text search, "
    "and plays of them do not count toward a listener's taste."
)
_SEED_LIFTS = (
    "A starting track the person chose that is itself talk lifts this, "
    "and so does a text search that asks for talk in words."
)
_SPEC = "20261225-100102-talk-is-left-out-of-every-playlist-mix-and-search-result-nomarr-makes"


def _plays() -> list[dict[str, object]]:
    return [{"file_id": encode_song_locator(song), "playcount": 3, "last_played": 1} for song in (_SKIT, _POP)]


def _run(types: list[str], **kwargs: object) -> tuple[MagicMock, MagicMock]:
    db = MagicMock()
    db.seasonal.list_confirmed.return_value = {}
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


@pytest.mark.spec(_SPEC)
@pytest.mark.proves(_LEAVES_OUT)
@pytest.mark.unit
@pytest.mark.parametrize("kind", ["familiar", "discovery", "hidden_gems", "universal", "genre", "seasonal"])
def test_plays_of_talk_do_not_shape_taste_and_every_type_leaves_talk_out(kind: str) -> None:
    taste, builder = _run([kind], talk=_TALK, season="christmas", kept_out=("christmas",))
    assert [p["file_id"] for p in taste.call_args.kwargs["top_plays"]] == [encode_song_locator(_POP)]
    assert builder.call_args.args[1]["leave_out"] == _TALK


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
        "kept_out": (),
        "season": "christmas",
        "leave_out": _TALK,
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


@pytest.mark.spec(_SPEC)
@pytest.mark.proves(_LEAVES_OUT)
@pytest.mark.unit
def test_every_builder_search_carries_the_talk_set_including_the_seasonal_one() -> None:
    for build in (
        builders.build_familiar_playlist,
        builders.build_discovery_playlist,
        builders.build_hidden_gems_playlist,
        builders.build_universal_playlist,
        builders.build_seasonal_playlist,
    ):
        db = _search_db([_POP])
        build(db, _ctx(played_file_ids=[encode_song_locator(_POP)]))  # type: ignore[arg-type]
        assert db.ml.search_similar_vectors.call_args.kwargs["leave_out"] == _TALK, build.__name__


def _path_db() -> MagicMock:
    db = MagicMock()
    db.ml.get_song_vector.return_value = SimpleNamespace(vector=[1.0, 0.0])
    db.ml.search_neighbours_batch.return_value = SimpleNamespace(
        songs=(), vectors=np.zeros((0, 2), dtype=np.float32), hits=(np.array([], dtype=np.int64),)
    )
    db.ml.search_similar_vectors.return_value = ()
    db.seasonal.list_confirmed.return_value = {}
    return db


def _find_path(db: MagicMock, start: SongIdentity, end: SongIdentity, talk: frozenset[SongIdentity]) -> None:
    keys = SimpleNamespace(artist="a", copy_key=None)

    def walk(_start, _end, _length, search_many, **_kw):  # type: ignore[no-untyped-def]
        search_many([np.array([1.0, 0.0])], 5)
        return []

    with (
        patch.object(find_song_path_wf, "song_keys", side_effect=lambda _db, songs: dict.fromkeys(songs, keys)),
        patch.object(find_song_path_wf, "build_song_path", side_effect=walk),
        patch.object(find_song_path_wf, "descriptors_for_locators", return_value={}),
        patch.object(find_song_path_wf, "step_similarities", return_value=[]),
    ):
        find_song_path(start, end, 10, "effnet", db, talk=talk)


@pytest.mark.spec(_SPEC)
@pytest.mark.proves(_LEAVES_OUT)
@pytest.mark.unit
def test_a_song_path_leaves_talk_out_unless_an_end_is_talk() -> None:
    db = _path_db()
    _find_path(db, _POP, _ROCK, _TALK)
    assert db.ml.search_neighbours_batch.call_args.kwargs["leave_out"] == _TALK


@pytest.mark.spec(_SPEC)
@pytest.mark.proves(_SEED_LIFTS)
@pytest.mark.unit
@pytest.mark.parametrize("ends", [(_SKIT, _POP), (_POP, _SKIT)])
def test_a_song_path_with_a_talk_end_may_pass_through_talk(ends: tuple[SongIdentity, SongIdentity]) -> None:
    db = _path_db()
    _find_path(db, *ends, _TALK)
    assert not db.ml.search_neighbours_batch.call_args.kwargs["leave_out"]


def _alchemy(added: list[SongIdentity], subtracted: list[SongIdentity]) -> MagicMock:
    db = _path_db()
    with (
        patch.object(find_song_alchemy_wf, "song_keys", return_value={}),
        patch.object(find_song_alchemy_wf, "descriptors_for_locators", return_value={}),
    ):
        find_song_alchemy([(s, 1.0) for s in added], [(s, 0.5) for s in subtracted], 10, "effnet", db, talk=_TALK)
    return db


@pytest.mark.spec(_SPEC)
@pytest.mark.proves(_LEAVES_OUT)
@pytest.mark.unit
def test_song_alchemy_leaves_talk_out_even_when_a_subtracted_song_is_talk() -> None:
    db = _alchemy([_POP], [_SKIT])
    assert db.ml.search_similar_vectors.call_args.kwargs["leave_out"] == _TALK


@pytest.mark.spec(_SPEC)
@pytest.mark.proves(_SEED_LIFTS)
@pytest.mark.unit
def test_song_alchemy_with_an_added_talk_song_may_hold_talk() -> None:
    db = _alchemy([_POP, _SKIT], [])
    assert not db.ml.search_similar_vectors.call_args.kwargs["leave_out"]
