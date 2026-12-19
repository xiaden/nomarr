"""Tests for nomarr.components.navidrome.playlist_builder_comp module.

The builders consume the G hard-cut contract: ANN results are typed
:class:`VectorMatch` values carrying a UUID-bearing :class:`SongIdentity`
locator, played-track context and playlist entries carry opaque ``nom1``
SongLocator tokens (never generated integer ``songs.id``/``file_id``), and the
cold vector read goes through ``db.ml.embedding_counts`` /
``db.ml.search_similar_vectors`` / ``db.ml.get_song_vector``. Tests mock those
authoritative facades with domain fixtures — no raw ``song_id`` rows.

Tokens are produced by the canonical codec so every builder assertion is
against the real wire format rather than a shape-only stand-in.
"""

from __future__ import annotations

from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from nomarr.components.navidrome.playlist_builder_comp import (
    _GENRE_MIN_SONGS,
    _MAX_GENRE_PLAYLISTS_CAP,
    _interleave_per_cluster,
    build_discovery_playlist,
    build_familiar_playlist,
    build_genre_playlists,
    build_hidden_gems_playlist,
    build_universal_playlist,
)
from nomarr.helpers.constants.genre_families import DEFAULT_GENRE_FAMILIES
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.song_tag_dataclass import SongTagAssignment
from nomarr.helpers.dataclasses.vector_dataclass import EmbeddingCounts, SongVector, VectorMatch
from nomarr.helpers.song_locator_codec import decode_song_locator, encode_song_locator

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

# Canonical lowercase hyphenated version-4 UUID (the only accepted spelling).
_LIB_UUID = "123e4567-e89b-42d3-a456-426614174000"
_LIB_ID = LibraryIdentity(library_uuid=_LIB_UUID, name="test-lib", root_path="/test-lib")


def _make_ctx(**overrides: object) -> dict:
    """Build a minimal NavidromePersonalPlaylistContext dict."""
    base: dict = {
        "backbone_id": "backbones/1",
        "clusters": [
            {
                "label": "Rock",
                "centroid": [0.1, 0.2, 0.3],
                "track_count": 500,
                "total_weight": 0.6,
            },
            {
                "label": "Jazz",
                "centroid": [0.4, 0.5, 0.6],
                "track_count": 200,
                "total_weight": 0.4,
            },
        ],
        "max_songs": 50,
        "played_file_ids": [],
        "played_tracks": [],
        "max_genre_playlists": 10,
        "half_life_days": 30.0,
        "artist_repeat_step": 0.18,
        "genre_families": DEFAULT_GENRE_FAMILIES,
    }
    base.update(overrides)
    return base


def _song_identity(song_id: int) -> SongIdentity:
    """Build a deterministic UUID-bearing locator encoding ``song_id`` in its path."""
    return SongIdentity(library=_LIB_ID, normalized_path=f"rel/{song_id}.mp3")


def _token_for(song_id: int) -> str:
    """Return the canonical opaque ``nom1`` token for a fixture song handle."""
    return encode_song_locator(_song_identity(song_id))


def _fid_from_path(normalized_path: str) -> int:
    """Reverse the encoding in :func:`_song_identity`."""
    return int(normalized_path.removeprefix("rel/").removesuffix(".mp3"))


def _make_result(song_id: int) -> VectorMatch:
    """Build a typed ANN :class:`VectorMatch` for a song handle."""
    return VectorMatch(song=_song_identity(song_id), backbone="backbones/1", score=0.5)


def _make_song_vector(song_id: int, seed: int) -> SongVector:
    return SongVector(
        song=_song_identity(song_id),
        backbone="backbones/1",
        vector=(float(seed), float(seed) + 1.0),
        model_suite_hash=None,
        num_segments=None,
        segmentation_hash=None,
        genres=None,
    )


def _make_wire_item(key: str) -> dict:
    """Build a generic wire-keyed item for the dead-code interleave helper."""
    return {"file_id": key}


def _assignments_for(song_id: int, tags_by_song_id: dict[int, dict[str, str]]) -> tuple[SongTagAssignment, ...]:
    values = tags_by_song_id.get(song_id, {})
    return tuple(SongTagAssignment(name=name, value=value) for name, value in values.items())


def _make_db(
    cold_count: int = 1000,
    search_results: list[list[VectorMatch]] | None = None,
    vectors: dict[int, SongVector] | None = None,
    tags_by_song_id: dict[int, dict[str, str]] | None = None,
    known_songs: bool = True,
) -> MagicMock:
    """Build a mock Database with pre-configured ml/library namespaces.

    ``db.ml.embedding_counts`` returns typed :class:`EmbeddingCounts`; each call
    to ``db.ml.search_similar_vectors`` returns the next list (converted to a
    tuple) from ``search_results``, else an empty tuple. ``db.library`` resolves
    opaque tokens through ``get_library_by_uuid`` and locators through
    ``list_songs_by_identity``; ``list_song_tags_for_songs`` returns the configured sealed tag
    assignments keyed by the requested locator.
    """
    db = MagicMock()
    db.ml.embedding_counts = MagicMock(return_value=EmbeddingCounts(hot_count=0, cold_count=cold_count))
    db.ml.search_similar_vectors = MagicMock()
    if search_results is not None:
        db.ml.search_similar_vectors.side_effect = [tuple(lst) for lst in search_results]
    else:
        db.ml.search_similar_vectors.return_value = ()

    db.library.get_library_by_uuid = MagicMock(
        return_value=SimpleNamespace(library_uuid=_LIB_UUID, name="test-lib", root_path="/test-lib")
    )

    # Every matched song still exists unless ``known_songs`` is False (one batched read per library).
    db.library.list_songs_by_identity = MagicMock(
        side_effect=lambda locators: (
            [SimpleNamespace(normalized_path=locator.normalized_path) for locator in locators] if known_songs else []
        )
    )

    configured_tags = tags_by_song_id or {}

    def _tags(locators: list[SongIdentity], name_starts_with: str | None = None) -> dict[SongIdentity, object]:
        return {
            locator: tuple(
                a
                for a in _assignments_for(_fid_from_path(locator.normalized_path), configured_tags)
                if name_starts_with is None or a.name.startswith(name_starts_with)
            )
            for locator in locators
        }

    db.library.list_song_tags_for_songs = MagicMock(side_effect=_tags)

    configured_vectors = vectors or {}

    def _get_song_vector(_backbone: str, song: SongIdentity) -> SongVector | None:
        return configured_vectors.get(_fid_from_path(song.normalized_path))

    db.ml.get_song_vector = MagicMock(side_effect=_get_song_vector)
    return db


# ===================================================================
# Tests for _interleave_per_cluster()
# ===================================================================


@pytest.mark.unit
@pytest.mark.mocked
def test_interleave_empty_results_returns_empty() -> None:
    result = _interleave_per_cluster({}, {"A": 1.0}, target_size=10)
    assert result == []


@pytest.mark.unit
@pytest.mark.mocked
def test_interleave_target_size_zero_returns_empty() -> None:
    results = {"A": [_make_wire_item("1")]}
    result = _interleave_per_cluster(results, {"A": 1.0}, target_size=0)
    assert result == []


@pytest.mark.unit
@pytest.mark.mocked
def test_interleave_all_empty_clusters_returns_empty() -> None:
    results = {"A": [], "B": []}
    result = _interleave_per_cluster(results, {"A": 1.0, "B": 1.0}, target_size=10)
    assert result == []


@pytest.mark.unit
@pytest.mark.mocked
def test_interleave_single_cluster_returns_up_to_target() -> None:
    results = {"A": [_make_wire_item(f"f{i}") for i in range(20)]}
    result = _interleave_per_cluster(results, {"A": 1.0}, target_size=5)
    assert result == [f"f{i}" for i in range(5)]


@pytest.mark.unit
@pytest.mark.mocked
def test_interleave_single_cluster_fewer_than_target() -> None:
    results = {"A": [_make_wire_item("f1"), _make_wire_item("f2")]}
    result = _interleave_per_cluster(results, {"A": 1.0}, target_size=10)
    assert result == ["f1", "f2"]


@pytest.mark.unit
@pytest.mark.mocked
def test_interleave_proportional_weights_largest_remainder() -> None:
    """Verify largest-remainder slot allocation with known weights."""
    results = {
        "A": [_make_wire_item(f"a{i}") for i in range(10)],
        "B": [_make_wire_item(f"b{i}") for i in range(10)],
        "C": [_make_wire_item(f"c{i}") for i in range(10)],
    }
    weights = {"A": 0.5, "B": 0.3, "C": 0.2}
    result = _interleave_per_cluster(results, weights, target_size=10)

    a_count = sum(1 for x in result if x.startswith("a"))
    b_count = sum(1 for x in result if x.startswith("b"))
    c_count = sum(1 for x in result if x.startswith("c"))
    assert a_count == 5
    assert b_count == 3
    assert c_count == 2
    assert len(result) == 10


@pytest.mark.unit
@pytest.mark.mocked
def test_interleave_largest_remainder_distributes_leftover() -> None:
    """When floors don't sum to target, largest fractional remainders get +1."""
    results = {
        "A": [_make_wire_item(f"a{i}") for i in range(5)],
        "B": [_make_wire_item(f"b{i}") for i in range(5)],
    }
    weights = {"A": 0.5, "B": 0.5}
    result = _interleave_per_cluster(results, weights, target_size=5)
    assert len(result) == 5
    a_count = sum(1 for x in result if x.startswith("a"))
    b_count = sum(1 for x in result if x.startswith("b"))
    assert a_count + b_count == 5
    assert abs(a_count - b_count) == 1


@pytest.mark.unit
@pytest.mark.mocked
def test_interleave_zero_total_weight_even_split() -> None:
    """When all weights are zero, fallback to even split across sorted labels."""
    results = {
        "B": [_make_wire_item(f"b{i}") for i in range(5)],
        "A": [_make_wire_item(f"a{i}") for i in range(5)],
    }
    weights = {"A": 0.0, "B": 0.0}
    result = _interleave_per_cluster(results, weights, target_size=4)
    a_count = sum(1 for x in result if x.startswith("a"))
    b_count = sum(1 for x in result if x.startswith("b"))
    assert a_count == 2
    assert b_count == 2
    assert len(result) == 4


@pytest.mark.unit
@pytest.mark.mocked
def test_interleave_round_robin_descending_weight_order() -> None:
    """Round-robin should interleave in descending weight order."""
    results = {
        "A": [_make_wire_item(f"a{i}") for i in range(5)],
        "B": [_make_wire_item(f"b{i}") for i in range(5)],
    }
    weights = {"A": 0.7, "B": 0.3}
    result = _interleave_per_cluster(results, weights, target_size=4)

    assert result[0] == "a0"  # First from A (highest weight)
    assert result[1] == "b0"  # Then B
    assert len(result) == 4


@pytest.mark.unit
@pytest.mark.mocked
def test_interleave_clusters_exhausted_returns_partial() -> None:
    """When clusters run out before target_size, return what we have."""
    results = {
        "A": [_make_wire_item("a1")],
        "B": [_make_wire_item("b1")],
    }
    weights = {"A": 0.5, "B": 0.5}
    result = _interleave_per_cluster(results, weights, target_size=100)
    assert len(result) == 2
    assert set(result) == {"a1", "b1"}


@pytest.mark.unit
@pytest.mark.mocked
def test_interleave_no_mutation_of_input_lists() -> None:
    """Original result lists must not be modified."""
    original_a = [_make_wire_item("1"), _make_wire_item("2")]
    original_b = [_make_wire_item("1"), _make_wire_item("2")]
    results = {"A": deepcopy(original_a), "B": deepcopy(original_b)}
    weights = {"A": 0.5, "B": 0.5}

    _interleave_per_cluster(results, weights, target_size=4)

    assert results["A"] == original_a
    assert results["B"] == original_b


# ===================================================================
# Tests for build_familiar_playlist()
# ===================================================================


@pytest.mark.unit
@pytest.mark.mocked
def test_familiar_no_played_tracks_returns_empty() -> None:
    ctx = _make_ctx(played_file_ids=[])
    db = _make_db()
    result = build_familiar_playlist(db, ctx)
    assert result == []


@pytest.mark.unit
@pytest.mark.mocked
def test_familiar_empty_cold_collection_returns_empty() -> None:
    ctx = _make_ctx()
    db = _make_db(cold_count=0)
    result = build_familiar_playlist(db, ctx)
    assert result == []


@pytest.mark.unit
@pytest.mark.mocked
def test_familiar_normal_case_filters_to_played() -> None:
    """ANN results are filtered to only include played locator tokens."""
    played = [_token_for(i) for i in (1, 2, 3)]
    ctx = _make_ctx(played_file_ids=played, max_songs=10)

    ann_c1 = [_make_result(1), _make_result(99), _make_result(2)]
    ann_c2 = [_make_result(3), _make_result(98)]
    db = _make_db(cold_count=1000, search_results=[ann_c1, ann_c2])

    result = build_familiar_playlist(db, ctx)

    assert len(result) == 1
    entry = result[0]
    assert entry["playlist_type"] == "familiar"
    assert entry["playlist_name"] == "Your Favorites"
    assert set(entry["file_ids"]).issubset(set(played))
    assert len(entry["file_ids"]) > 0
    for token in entry["file_ids"]:
        assert token.startswith("nom1")
        assert decode_song_locator(token).library_uuid == _LIB_UUID


@pytest.mark.unit
@pytest.mark.mocked
def test_familiar_no_played_in_ann_results_returns_empty_file_ids() -> None:
    """When no ANN results match played tracks, file_ids is empty but entry still returned."""
    ctx = _make_ctx(played_file_ids=[_token_for(1)], max_songs=10)

    ann_c1 = [_make_result(99), _make_result(98)]
    ann_c2 = [_make_result(97)]
    db = _make_db(cold_count=1000, search_results=[ann_c1, ann_c2])

    result = build_familiar_playlist(db, ctx)

    assert len(result) == 1
    assert result[0]["file_ids"] == []


@pytest.mark.unit
@pytest.mark.mocked
def test_familiar_multiple_clusters_proportional_mix() -> None:
    """Multiple clusters produce interleaved results proportional to weight."""
    played = [_token_for(i) for i in range(100)]
    ctx = _make_ctx(played_file_ids=played, max_songs=10)

    ann_c1 = [_make_result(i) for i in range(10)]
    ann_c2 = [_make_result(i) for i in range(10, 20)]
    db = _make_db(cold_count=1000, search_results=[ann_c1, ann_c2])

    result = build_familiar_playlist(db, ctx)

    assert len(result) == 1
    entry = result[0]
    assert len(entry["file_ids"]) == 10
    assert set(entry["file_ids"]).issubset(set(played))


# ===================================================================
# Tests for build_discovery_playlist()
# ===================================================================


@pytest.mark.unit
@pytest.mark.mocked
def test_discovery_empty_cold_collection_returns_empty() -> None:
    ctx = _make_ctx()
    db = _make_db(cold_count=0)
    result = build_discovery_playlist(db, ctx)
    assert result == []


@pytest.mark.unit
@pytest.mark.mocked
def test_discovery_normal_case_excludes_played() -> None:
    """ANN results exclude played locator tokens."""
    played = [_token_for(1), _token_for(2)]
    ctx = _make_ctx(played_file_ids=played, max_songs=10)

    ann_c1 = [_make_result(1), _make_result(10), _make_result(11)]
    ann_c2 = [_make_result(2), _make_result(12)]
    db = _make_db(cold_count=1000, search_results=[ann_c1, ann_c2])

    result = build_discovery_playlist(db, ctx)

    assert len(result) == 1
    entry = result[0]
    assert entry["playlist_type"] == "discovery"
    assert entry["playlist_name"] == "Discover Weekly"
    assert _token_for(1) not in entry["file_ids"]
    assert _token_for(2) not in entry["file_ids"]
    assert entry["file_ids"]
    assert all(token.startswith("nom1") for token in entry["file_ids"])


@pytest.mark.unit
@pytest.mark.mocked
def test_discovery_all_results_are_played_returns_empty_file_ids() -> None:
    """When all ANN results are played tracks, file_ids is empty."""
    played = [_token_for(i) for i in (1, 2, 3)]
    ctx = _make_ctx(played_file_ids=played, max_songs=10)

    ann_c1 = [_make_result(1), _make_result(2)]
    ann_c2 = [_make_result(3)]
    db = _make_db(cold_count=1000, search_results=[ann_c1, ann_c2])

    result = build_discovery_playlist(db, ctx)

    assert len(result) == 1
    assert result[0]["file_ids"] == []


# ===================================================================
# Tests for build_hidden_gems_playlist()
# ===================================================================


@pytest.mark.unit
@pytest.mark.mocked
def test_hidden_gems_empty_cold_collection_returns_empty() -> None:
    ctx = _make_ctx(played_file_ids=[_token_for(1)])
    db = _make_db(cold_count=0)

    result = build_hidden_gems_playlist(db, ctx)

    assert result == []


@pytest.mark.unit
@pytest.mark.mocked
def test_hidden_gems_no_known_artists_skips_artist_filter() -> None:
    """When no known artists, behaves like discovery (no artist exclusion)."""
    ctx = _make_ctx(played_file_ids=[_token_for(1)], max_songs=10)

    db = _make_db(cold_count=1000, search_results=[[_make_result(10), _make_result(11)], [_make_result(12)], [], []])

    result = build_hidden_gems_playlist(db, ctx)

    assert len(result) == 1
    entry = result[0]
    assert entry["playlist_type"] == "hidden_gems"
    assert entry["playlist_name"] == "Hidden Gems"
    assert set(entry["file_ids"]) == {_token_for(10), _token_for(11), _token_for(12)}


@pytest.mark.unit
@pytest.mark.mocked
def test_hidden_gems_known_artists_excludes_artist_tracks() -> None:
    """Tracks by known artists are excluded from results."""
    ctx = _make_ctx(played_file_ids=[_token_for(1)], max_songs=10)

    ann_c1 = [_make_result(10), _make_result(11), _make_result(12)]
    ann_c2 = [_make_result(13)]
    db = _make_db(
        cold_count=1000,
        search_results=[ann_c1, ann_c2, [], []],
        tags_by_song_id={
            1: {"artist": "Known Artist"},
            10: {"artist": "Unknown Artist"},
            11: {"artist": "Known Artist"},
            12: {"artist": "Another Unknown"},
            13: {"artist": "Yet Another"},
        },
    )

    result = build_hidden_gems_playlist(db, ctx)

    assert len(result) == 1
    entry = result[0]
    assert _token_for(11) not in entry["file_ids"]
    assert _token_for(10) in entry["file_ids"]
    assert _token_for(12) in entry["file_ids"]
    assert _token_for(13) in entry["file_ids"]


@pytest.mark.unit
@pytest.mark.mocked
def test_hidden_gems_both_played_and_artist_exclusion() -> None:
    """Both played tracks and known-artist tracks are excluded."""
    ctx = _make_ctx(played_file_ids=[_token_for(1), _token_for(2)], max_songs=10)

    ann_c1 = [_make_result(1), _make_result(10), _make_result(11)]
    ann_c2 = [_make_result(2), _make_result(12)]
    db = _make_db(
        cold_count=1000,
        search_results=[ann_c1, ann_c2, [], []],
        tags_by_song_id={
            1: {"artist": "Known Artist"},
            2: {"artist": "Known Artist"},
            10: {"artist": "Known Artist"},
            11: {"artist": "Unknown"},
            12: {"artist": "Other Unknown"},
        },
    )

    result = build_hidden_gems_playlist(db, ctx)

    assert len(result) == 1
    entry = result[0]
    assert _token_for(1) not in entry["file_ids"]
    assert _token_for(2) not in entry["file_ids"]
    assert _token_for(10) not in entry["file_ids"]
    assert _token_for(11) in entry["file_ids"]
    assert _token_for(12) in entry["file_ids"]


@pytest.mark.unit
@pytest.mark.mocked
def test_hidden_gems_leaves_out_discovery_songs() -> None:
    """Requirement: Hidden Gems never repeats a song Discovery picked.

    Spec: the two playlists do not open with the same tracks; copies of a Discovery song are left out too.
    """
    ctx = _make_ctx(played_file_ids=[_token_for(1)], max_songs=10)
    gems_search = [[_make_result(10), _make_result(11), _make_result(12)], [_make_result(13)]]
    discovery_search = [[_make_result(10)], [_make_result(20)]]
    db = _make_db(
        cold_count=1000,
        search_results=[*gems_search, *discovery_search],
        tags_by_song_id={
            1: {"artist": "Known Artist"},
            10: {"title": "Song Ten", "artist": "Band"},
            12: {"title": "Song Twenty", "artist": "Other Band"},
            20: {"title": "song twenty", "artist": "Other Band"},
        },
    )

    result = build_hidden_gems_playlist(db, ctx)

    assert result[0]["file_ids"] == [_token_for(11), _token_for(13)]


@pytest.mark.unit
@pytest.mark.mocked
def test_discovery_follows_the_artist_reranking_at_the_set_step() -> None:
    """Requirement: every personal playlist follows the artist re-ranking (artist_rerank_comp), at the step set in Settings.

    One rule holds for every playlist type; its step is adjustable in Settings.
    """
    ctx = _make_ctx(max_songs=6, artist_repeat_step=0.5)  # step 3 places
    big = [_make_result(i) for i in range(10, 17)]
    db = _make_db(
        cold_count=1000,
        search_results=[big, [_make_result(30)]],
        tags_by_song_id={**{i: {"artist": "Big"} for i in range(10, 17)}, 30: {"artist": "Other"}},
    )

    result = build_discovery_playlist(db, ctx)

    # Big's songs sit at ranks 0, 1+3, 2+6, ...; Other (rank 7) lands between Big's 2nd and 3rd.
    assert result[0]["file_ids"] == [
        _token_for(10),
        _token_for(11),
        _token_for(30),
        *(_token_for(i) for i in range(12, 15)),
    ]


@pytest.mark.unit
@pytest.mark.mocked
def test_discovery_keeps_one_copy_of_each_song() -> None:
    """Requirement: a playlist holds one copy of a song, the best-ranked one.

    Spec: same title + artist repeats are removed, so duplicate library files do not land back to back.
    """
    ctx = _make_ctx(max_songs=10)
    db = _make_db(
        cold_count=1000,
        search_results=[[_make_result(10), _make_result(11), _make_result(12)], [_make_result(13)]],
        tags_by_song_id={
            10: {"title": "Super Cool", "artist": "Band"},
            11: {"title": "Super Cool", "artist": "Band"},
            12: {"title": "Cream Of The Crop", "artist": "Getdown"},
            13: {"title": "Cream of the Crop", "artist": "Getdown"},
        },
    )

    result = build_discovery_playlist(db, ctx)

    assert result[0]["file_ids"] == [_token_for(10), _token_for(12)]


# ===================================================================
# Tests for build_universal_playlist()
# ===================================================================


@pytest.mark.unit
@pytest.mark.mocked
def test_universal_empty_cold_collection_returns_empty() -> None:
    ctx = _make_ctx()
    db = _make_db(cold_count=0)
    result = build_universal_playlist(db, ctx)
    assert result == []


@pytest.mark.unit
@pytest.mark.mocked
def test_universal_normal_case_stride_sampling() -> None:
    """Stride sampling selects every Nth result from each cluster."""
    ctx = _make_ctx(max_songs=5)

    ann_c1 = [_make_result(i) for i in range(1, 21)]
    ann_c2 = [_make_result(i) for i in range(21, 41)]
    db = _make_db(cold_count=1000, search_results=[ann_c1, ann_c2])

    result = build_universal_playlist(db, ctx)

    assert len(result) == 1
    entry = result[0]
    assert entry["playlist_type"] == "universal"
    assert entry["playlist_name"] == "Your Mix"
    assert entry["file_ids"]
    assert all(token.startswith("nom1") for token in entry["file_ids"])


@pytest.mark.unit
@pytest.mark.mocked
def test_universal_shuffle_is_applied() -> None:
    """Results should be shuffled — verify by running multiple times and checking order differs."""
    ctx = _make_ctx(max_songs=20)

    ann_c1 = [_make_result(i) for i in range(1, 41)]
    ann_c2 = [_make_result(i) for i in range(41, 81)]

    results_sets = []
    for _ in range(5):
        db = _make_db(cold_count=1000, search_results=[ann_c1, ann_c2])
        result = build_universal_playlist(db, ctx)
        results_sets.append(tuple(result[0]["file_ids"]))

    unique_orders = set(results_sets)
    assert len(unique_orders) > 1, "Shuffle should produce different orderings across runs"


@pytest.mark.unit
@pytest.mark.mocked
def test_universal_empty_results_returns_empty_file_ids() -> None:
    """When ANN returns empty for all clusters, file_ids is empty."""
    ctx = _make_ctx(max_songs=10)
    db = _make_db(cold_count=1000, search_results=[[], []])
    result = build_universal_playlist(db, ctx)
    assert len(result) == 1
    assert result[0]["file_ids"] == []


# ===================================================================
# Tests for build_genre_playlists()
# ===================================================================


@pytest.mark.unit
@pytest.mark.mocked
def test_genre_no_clusters_returns_empty() -> None:
    ctx = _make_ctx(clusters=[])
    db = _make_db()
    result = build_genre_playlists(db, ctx)
    assert result == []


@pytest.mark.unit
@pytest.mark.mocked
def test_genre_empty_cold_collection_returns_empty() -> None:
    ctx = _make_ctx()
    db = _make_db(cold_count=0)
    result = build_genre_playlists(db, ctx)
    assert result == []


@pytest.mark.unit
@pytest.mark.mocked
def test_genre_no_played_tracks_returns_empty() -> None:
    """When played_tracks is empty, genre playlists returns empty."""
    ctx = _make_ctx()
    ctx["played_tracks"] = []
    db = _make_db(cold_count=1000)
    result = build_genre_playlists(db, ctx)
    assert result == []


# ===================================================================
# Genre playlist builder — targeted unit tests
# ===================================================================


def test_genre_min_songs_constant_is_reasonable() -> None:
    """_GENRE_MIN_SONGS must be a positive integer (minimum viable playlist size)."""
    assert _GENRE_MIN_SONGS >= 1


def test_genre_max_cap_constant_is_25() -> None:
    """_MAX_GENRE_PLAYLISTS_CAP limits playlist count to 25."""
    assert _MAX_GENRE_PLAYLISTS_CAP == 25


@pytest.mark.unit
@pytest.mark.mocked
def test_genre_empty_no_tracks_returns_empty() -> None:
    """When played_tracks is empty, genre playlists are empty."""
    ctx = _make_ctx(clusters=[{"label": "Rock", "centroid": [0.1], "track_count": 100, "total_weight": 1.0}])
    ctx["played_tracks"] = []
    ctx["played_file_ids"] = []
    db = _make_db()
    result = build_genre_playlists(db, ctx)
    assert result == []


@pytest.mark.unit
@pytest.mark.mocked
def test_genre_builds_playlist_from_played_tracks() -> None:
    """Genre builder resolves played vectors, builds centroid, searches, adapts results."""
    played = [1, 2, 3]
    played_tokens = [_token_for(fid) for fid in played]
    ctx = _make_ctx(
        played_file_ids=played_tokens,
        max_songs=50,
        played_tracks=[{"file_id": token, "playcount": 5, "last_played": 100_000_000} for token in played_tokens],
    )
    vectors = {fid: _make_song_vector(fid, seed=fid) for fid in played}
    tags_by_song_id = {fid: {"genre": "Rock"} for fid in played}
    # > _GENRE_MIN_SONGS matches from the cold search.
    search = [_make_result(i) for i in range(1000, 1000 + _GENRE_MIN_SONGS + 20)]
    db = _make_db(cold_count=1000, search_results=[search], vectors=vectors, tags_by_song_id=tags_by_song_id)

    result = build_genre_playlists(db, ctx)

    assert len(result) == 1
    entry = result[0]
    assert entry["playlist_type"] == "genre_rock"
    assert entry["playlist_name"] == "Your Rock Mix"
    assert len(entry["file_ids"]) == ctx["max_songs"]
    expected = {_token_for(i) for i in range(1000, 1050)}
    assert set(entry["file_ids"]) == expected


def _genre_case(artist_of: dict[int, str], max_songs: int) -> list[str]:
    """Run the genre builder over ranked results 1000.. with the given artist tags."""
    played = [1, 2, 3]
    played_tokens = [_token_for(fid) for fid in played]
    ctx = _make_ctx(
        played_file_ids=played_tokens,
        max_songs=max_songs,
        played_tracks=[{"file_id": token, "playcount": 5, "last_played": 100_000_000} for token in played_tokens],
    )
    tags = {fid: {"genre": "Rock"} for fid in played}
    tags.update({fid: {"artist": artist} for fid, artist in artist_of.items()})
    search = [_make_result(i) for i in sorted(artist_of)]
    db = _make_db(
        cold_count=1000,
        search_results=[search],
        vectors={fid: _make_song_vector(fid, seed=fid) for fid in played},
        tags_by_song_id=tags,
    )
    return build_genre_playlists(db, ctx)[0]["file_ids"]


@pytest.mark.unit
@pytest.mark.mocked
def test_genre_mix_spreads_out_an_artists_songs() -> None:
    """Requirement: a genre mix re-ranks by artist (artist_rerank_comp), default step 0.18 of the length.

    """
    # Ranked: 10 songs by Big first, then 110 songs by 110 different artists.
    artist_of = {1000 + i: "Big" for i in range(10)}
    artist_of.update({1010 + i: f"Artist {i}" for i in range(_GENRE_MIN_SONGS + 10)})

    file_ids = _genre_case(artist_of, max_songs=20)

    # 20 songs -> step round(3.6) = 4: Big's k-th song sits at rank k + 4k.
    big = [_token_for(1000 + i) for i in range(5)]
    others = [_token_for(1010 + i) for i in range(15)]
    assert file_ids == [*big[:3], *others[:5], big[3], *others[5:10], big[4], *others[10:15]]


@pytest.mark.unit
@pytest.mark.mocked
def test_genre_mix_of_one_artist_still_fills() -> None:
    """Requirement: re-ranking drops nothing: a genre held by one artist still fills, in rank order.

    """
    artist_of = {1000 + i: "Solo" for i in range(_GENRE_MIN_SONGS + 10)}

    file_ids = _genre_case(artist_of, max_songs=20)

    assert file_ids == [_token_for(1000 + i) for i in range(20)]


@pytest.mark.unit
@pytest.mark.mocked
def test_genre_below_min_songs_is_skipped() -> None:
    """A genre whose search returns fewer than _GENRE_MIN_SONGS is skipped."""
    played = [1, 2, 3]
    played_tokens = [_token_for(fid) for fid in played]
    ctx = _make_ctx(
        played_file_ids=played_tokens,
        max_songs=50,
        played_tracks=[{"file_id": token, "playcount": 5, "last_played": 100_000_000} for token in played_tokens],
    )
    vectors = {fid: _make_song_vector(fid, seed=fid) for fid in played}
    tags_by_song_id = {fid: {"genre": "Rock"} for fid in played}
    # Far fewer than _GENRE_MIN_SONGS matches.
    search = [_make_result(i) for i in range(1000, 1005)]
    db = _make_db(cold_count=1000, search_results=[search], vectors=vectors, tags_by_song_id=tags_by_song_id)

    result = build_genre_playlists(db, ctx)

    assert result == []


@pytest.mark.unit
@pytest.mark.mocked
def test_genre_mixes_are_one_per_family() -> None:
    """Requirement: genre tags of one family make one mix, named after the family (genre_family_comp).

    Without families, death metal, heavy metal, melodic death metal, metal, power metal and symphonic metal
    each get a mix.
    """
    played = [1, 2, 3, 4]
    played_tokens = [_token_for(fid) for fid in played]
    ctx = _make_ctx(
        played_file_ids=played_tokens,
        max_songs=20,
        played_tracks=[{"file_id": token, "playcount": 5, "last_played": 100_000_000} for token in played_tokens],
    )
    tags = {
        1: {"genre": "Death Metal"},
        2: {"genre": "Power Metal"},
        3: {"genre": "Metal"},
        4: {"genre": "Symphonic Metal"},
    }
    tags.update({1000 + i: {"artist": f"Artist {i}"} for i in range(_GENRE_MIN_SONGS + 10)})
    db = _make_db(
        cold_count=1000,
        search_results=[[_make_result(1000 + i) for i in range(_GENRE_MIN_SONGS + 10)]],
        vectors={fid: _make_song_vector(fid, seed=fid) for fid in played},
        tags_by_song_id=tags,
    )

    playlists = build_genre_playlists(db, ctx)

    assert [(p["playlist_type"], p["playlist_name"]) for p in playlists] == [("genre_metal", "Your Metal Mix")]
