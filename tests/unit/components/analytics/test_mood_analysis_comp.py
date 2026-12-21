"""Tests for ``nomarr.components.analytics.mood_analysis_comp``."""

from __future__ import annotations

import ast
from inspect import getsource
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from nomarr.components.analytics.mood_analysis_comp import (
    compute_mood_analysis,
    get_mood_balance,
    get_mood_correlations,
    get_mood_coverage,
    get_mood_value_counts,
)
from nomarr.components.library.library_song_query_comp import locators_for_carriers
from nomarr.components.library.song_query_types import TrackSong
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.song_dataclass import Song
from nomarr.helpers.dataclasses.song_tag_dataclass import TagRef
from nomarr.helpers.dataclasses.tag_incidence_dataclass import TagIncidence

_UUID = "123e4567-e89b-42d3-a456-426614174000"


def _locator(path: str) -> SongIdentity:
    return SongIdentity(library=LibraryIdentity(library_uuid=_UUID), normalized_path=path)


_MOOD_NAMES = ("nom:mood-strict", "nom:mood-regular", "nom:mood-loose")


def _incidence(carried: list[tuple[int, str, str]]) -> TagIncidence:
    """A ``TagIncidence`` from ``(song number, tag name, value)``; columns in order of first appearance."""
    tags: list[TagRef] = []
    songs: list[int] = []
    columns: list[int] = []
    for song, name, value in carried:
        tag = TagRef(name=name, value=value, namespace="nom")
        if tag not in tags:
            tags.append(tag)
        songs.append(song)
        columns.append(tags.index(tag))
    unique = sorted(set(songs))
    return TagIncidence(
        tags=tuple(tags),
        song_index=np.asarray([unique.index(song) for song in songs], dtype=np.int32),
        tag_index=np.asarray(columns, dtype=np.int32),
        song_count=len(unique),
    )


def _db(incidence: TagIncidence) -> MagicMock:
    db = MagicMock()
    db.library.tag_incidence.return_value = incidence
    return db


def _song(song_id: int, **overrides: object) -> Song:
    base: dict = {
        "path": f"/music/{song_id}.mp3",
        "normalized_path": f"{song_id}.mp3",
        "file_size": 100,
        "modified_time": 1000,
        "duration_seconds": None,
        "chromaprint": None,
        "needs_tagging": False,
        "is_valid": True,
        "tagged": False,
        "calibration_hash": None,
        "write_claimed_by": None,
        "last_tagged_at": None,
        "scanned_at": None,
        "created_at": 1000,
    }
    base.update(overrides)
    return Song(**base)


class TestTopMoodPairs:
    """Top co-occurring mood pairs per tier, read through ``compute_mood_analysis``."""

    @pytest.mark.unit
    @pytest.mark.mocked
    @pytest.mark.parametrize(
        ("tier", "expected_pairs"),
        [
            ("strict", [("bright", "calm", 1)]),
            ("regular", [("bright", "calm", 1), ("bright", "warm", 1), ("calm", "warm", 1)]),
            ("loose", [("bright", "calm", 2), ("bright", "warm", 1), ("calm", "warm", 1)]),
        ],
    )
    def test_hierarchy_grouping_and_duplicate_suppression(
        self, tier: str, expected_pairs: list[tuple[str, str, int]]
    ) -> None:
        """Spec: a looser tier's pairs include the stricter tiers' moods; a mood a song carries twice counts once."""
        incidence = _incidence(
            [
                (1, "nom:mood-strict", "calm"),
                (1, "nom:mood-regular", "calm"),
                (1, "nom:mood-strict", "bright"),
                (1, "nom:mood-regular", "warm"),
                (2, "nom:mood-regular", "bright"),
                (2, "nom:mood-loose", "calm"),
                (3, "nom:mood-loose", "zest"),
            ]
        )
        with patch("nomarr.components.analytics.mood_analysis_comp.get_library_stats", return_value={"total_files": 3}):
            result = compute_mood_analysis(_db(incidence))["top_pairs_by_tier"][tier]

        assert result == [{"mood1": mood1, "mood2": mood2, "count": count} for mood1, mood2, count in expected_pairs]

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_pairs_are_ordered_by_count_then_mood_names(self) -> None:
        """Spec: pair order is deterministic: count descending, then the two mood names."""
        incidence = _incidence(
            [
                (1, "nom:mood-strict", "zeta"),
                (1, "nom:mood-strict", "alpha"),
                (1, "nom:mood-strict", "mid"),
                (2, "nom:mood-strict", "zeta"),
                (2, "nom:mood-strict", "mid"),
            ]
        )
        with patch("nomarr.components.analytics.mood_analysis_comp.get_library_stats", return_value={"total_files": 2}):
            result = compute_mood_analysis(_db(incidence))["top_pairs_by_tier"]["strict"]

        assert result == [
            {"mood1": "mid", "mood2": "zeta", "count": 2},
            {"mood1": "alpha", "mood2": "mid", "count": 1},
            {"mood1": "alpha", "mood2": "zeta", "count": 1},
        ]


class TestComputeMoodAnalysis:
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_reads_the_mood_tags_once_for_the_requested_library(self) -> None:
        """Spec: the whole analysis comes from one read of the three mood tag names, scoped by library UUID."""
        library = Library(name="main", root_path="/music", library_uuid=_UUID)
        db = _db(_incidence([(1, "nom:mood-strict", "calm")]))
        with patch(
            "nomarr.components.analytics.mood_analysis_comp.get_library_stats", return_value={"total_files": 1}
        ) as stats:
            result = compute_mood_analysis(db, library)

        db.library.tag_incidence.assert_called_once_with(_MOOD_NAMES, library=LibraryIdentity(library_uuid=_UUID))
        stats.assert_called_once_with(db, library)
        assert set(result) == {"coverage", "balance", "top_pairs_by_tier", "dominant_vibes"}
        assert result["balance"]["strict"] == [{"mood": "calm", "count": 1}]
        assert result["dominant_vibes"] == [{"mood": "calm", "percentage": 100.0}]


@pytest.mark.unit
@pytest.mark.mocked
def test_mood_analysis_counts_only_the_incidence_it_is_given_for_the_library() -> None:
    """Spec: analytics for one library (by UUID) cover only that library's songs; scoping happens in the read."""
    requested = Library(name="requested", root_path="/one", library_uuid=_UUID)
    db = _db(
        _incidence(
            [
                (1, "nom:mood-strict", "calm"),
                (1, "nom:mood-regular", "warm"),
                (1, "nom:mood-loose", "vivid"),
            ]
        )
    )
    with patch("nomarr.components.analytics.mood_analysis_comp.get_library_stats", return_value={"total_files": 2}):
        analysis = compute_mood_analysis(db, requested)

    db.library.tag_incidence.assert_called_once_with(_MOOD_NAMES, library=LibraryIdentity(library_uuid=_UUID))
    assert analysis == {
        "coverage": {
            "total_files": 2,
            "tiers": {
                "strict": {"tagged": 1, "percentage": 50.0},
                "regular": {"tagged": 1, "percentage": 50.0},
                "loose": {"tagged": 1, "percentage": 50.0},
            },
        },
        "balance": {
            "strict": [{"mood": "calm", "count": 1}],
            "regular": [{"mood": "warm", "count": 1}],
            "loose": [{"mood": "vivid", "count": 1}],
        },
        "top_pairs_by_tier": {
            "strict": [],
            "regular": [{"mood1": "calm", "mood2": "warm", "count": 1}],
            "loose": [
                {"mood1": "calm", "mood2": "vivid", "count": 1},
                {"mood1": "calm", "mood2": "warm", "count": 1},
                {"mood1": "vivid", "mood2": "warm", "count": 1},
            ],
        },
        "dominant_vibes": [
            {"mood": "calm", "percentage": 33.3},
            {"mood": "warm", "percentage": 33.3},
            {"mood": "vivid", "percentage": 33.3},
        ],
    }


@pytest.mark.unit
@pytest.mark.mocked
def test_a_library_without_a_uuid_scopes_nothing() -> None:
    """Spec: a library not yet given a UUID cannot scope the read, so the whole collection is counted."""
    db = _db(_incidence([]))
    with patch("nomarr.components.analytics.mood_analysis_comp.get_library_stats", return_value={"total_files": 0}):
        compute_mood_analysis(db, Library(name="new", root_path="/new"))

    db.library.tag_incidence.assert_called_once_with(_MOOD_NAMES, library=None)


def _executable_source_tokens(source: str) -> set[str]:
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if (
            isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
            and node.body
            and isinstance(node.body[0], ast.Expr)
            and isinstance(node.body[0].value, ast.Constant)
            and isinstance(node.body[0].value.value, str)
        ):
            node.body.pop(0)
    tokens: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            tokens.add(node.id)
        elif isinstance(node, ast.Attribute):
            tokens.add(node.attr)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            tokens.add(node.value)
    return tokens


@pytest.mark.unit
def test_analytics_source_reads_the_public_tag_incidence_only() -> None:
    source = getsource(__import__("nomarr.components.analytics.mood_analysis_comp", fromlist=["compute_mood_analysis"]))
    tokens = _executable_source_tokens(source)
    assert "TagIncidence" in tokens and "tag_incidence" in tokens
    for forbidden in (
        # Persistence rows, generated/integer identity, and resolver surfaces.
        "SongRow",
        "row_to_domain",
        "raw_row",
        "persistence_row",
        "SongUpsert",
        "SongUpsertInput",
        "song_id",
        "file_id",
        "generated_id",
        "integer_identity",
        "resolver",
        "shim",
        "alias",
        "dual_path",
        "transaction",
        "library_id",
        "folder_id",
        "songs.id",
        "storage_id",
        "integer_id",
        "resolve_song_identity",
        "resolve_song_identities",
        "get_song_by_id",
        "require_library_song_id",
        "list_all_song_ids",
        "get_songs_by_ids_with_tags",
        # Resolver, adapter, shim, alias, and dual-path ownership.
        "integer_adapter",
        "integer_fallback",
        "resolver_shim",
        "compatibility_shim",
        "legacy_alias",
        "dual_path",
        "dual-path",
        # Caller-managed transaction ownership.
        "sessionmaker",
        "begin_nested",
        "begin_transaction",
        "caller_transaction",
        "caller-managed transaction",
        # External ML and tag-repository/mood persistence ownership.
        "MlDb",
        "ml_inference",
        "replace_song_inference_results",
        "persist_backbone_vector",
        "OutputStreamWrite",
        "TagRepository",
        "SongTagRepository",
        "LibraryTagsDb",
        "tag_repo",
        "replace_song_tags",
        "save_mood_tags",
        "replace_mood_tags",
        "replace_mood_tags_batch",
        "MoodReplacementCommand",
        "CalibrationMoodMarker",
        "_commit_mood_batch",
        "mood_tags_to_assignments",
    ):
        assert all(forbidden not in token for token in tokens)


class TestGetMoodCoverage:
    """Tests for ``get_mood_coverage``."""

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_returns_zero_coverage_when_no_files(self) -> None:
        """Zero files should produce zero coverage for every tier."""
        mock_db = _db(_incidence([]))

        with patch(
            "nomarr.components.analytics.mood_analysis_comp.get_library_stats",
            return_value={"total_files": 0},
        ) as get_library_stats_mock:
            result = get_mood_coverage(mock_db)

        assert result == {
            "total_files": 0,
            "tiers": {
                "strict": {"tagged": 0, "percentage": 0.0},
                "regular": {"tagged": 0, "percentage": 0.0},
                "loose": {"tagged": 0, "percentage": 0.0},
            },
        }
        get_library_stats_mock.assert_called_once_with(mock_db, None)

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_tagged_files_without_any_mood_tag_are_zero_in_every_tier(self) -> None:
        with patch(
            "nomarr.components.analytics.mood_analysis_comp.get_library_stats",
            return_value={"total_files": 4},
        ):
            result = get_mood_coverage(_db(_incidence([])))

        assert result["tiers"] == {t: {"tagged": 0, "percentage": 0.0} for t in ("strict", "regular", "loose")}

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_returns_percentage_for_each_tier(self) -> None:
        """Tier counts are songs carrying any tag of the tier (not assignments), as rounded percentages."""
        mock_db = _db(
            _incidence(
                [
                    (1, "nom:mood-strict", "happy"),
                    (1, "nom:mood-strict", "calm"),
                    (2, "nom:mood-strict", "calm"),
                    (3, "nom:mood-regular", "warm"),
                    (4, "nom:mood-regular", "bright"),
                    (3, "nom:mood-regular", "bright"),
                    (5, "nom:mood-loose", "dreamy"),
                ]
            )
        )
        with patch(
            "nomarr.components.analytics.mood_analysis_comp.get_library_stats",
            return_value={"total_files": 10},
        ) as get_library_stats_mock:
            result = get_mood_coverage(mock_db)

        assert result == {
            "total_files": 10,
            "tiers": {
                "strict": {"tagged": 2, "percentage": 20.0},
                "regular": {"tagged": 2, "percentage": 20.0},
                "loose": {"tagged": 1, "percentage": 10.0},
            },
        }
        get_library_stats_mock.assert_called_once_with(mock_db, None)


class TestGetMoodBalance:
    """Tests for ``get_mood_balance``."""

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_returns_empty_tiers_when_no_data(self) -> None:
        """Each tier should return an empty list when no song carries a mood tag."""
        result = get_mood_balance(_db(_incidence([])))

        assert result == {"strict": [], "regular": [], "loose": []}

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_counts_plain_mood_values(self) -> None:
        """Songs carrying a plain mood value are counted within their tier."""
        result = get_mood_balance(_db(_incidence([(1, "nom:mood-strict", "happy"), (2, "nom:mood-strict", "happy")])))

        assert result == {
            "strict": [{"mood": "happy", "count": 2}],
            "regular": [],
            "loose": [],
        }

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_splits_parenthetical_compound_values(self) -> None:
        """Compound mood tuples should increment each cleaned mood separately."""
        result = get_mood_balance(_db(_incidence([(1, "nom:mood-strict", "(happy,sad)")])))

        assert result == {
            "strict": [
                {"mood": "happy", "count": 1},
                {"mood": "sad", "count": 1},
            ],
            "regular": [],
            "loose": [],
        }

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_orders_by_count_then_name_and_scopes_to_library(self) -> None:
        """Spec: balance lists moods by count descending then name, for the requested library's UUID."""
        library = Library(name="main", root_path="/music", library_uuid=_UUID)
        db = _db(
            _incidence(
                [
                    (1, "nom:mood-strict", "b"),
                    (2, "nom:mood-strict", "a"),
                    (3, "nom:mood-strict", "c"),
                    (4, "nom:mood-strict", "c"),
                ]
            )
        )

        result = get_mood_balance(db, library)

        assert result["strict"] == [
            {"mood": "c", "count": 2},
            {"mood": "a", "count": 1},
            {"mood": "b", "count": 1},
        ]
        db.library.tag_incidence.assert_called_once_with(_MOOD_NAMES, library=LibraryIdentity(library_uuid=_UUID))


class TestGetMoodCorrelations:
    """Tests for ``get_mood_correlations``."""

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_reads_moods_and_every_tier_tag_in_name_order_and_correlates(self) -> None:
        """Spec: tier tags are every tag name ending ``_tier`` (name order); correlations come from one read."""
        db = _db(
            _incidence(
                [
                    (1, "nom:mood-strict", "happy"),
                    (2, "nom:mood-strict", "happy"),
                    (1, "nom:energy_tier", "high"),
                    (2, "nom:energy_tier", "low"),
                ]
            )
        )
        db.library.list_all_tag_names.return_value = ["nom:tempo_tier", "artist", "nom:energy_tier"]

        result = get_mood_correlations(db, "nom", top_n=10)

        db.library.list_all_tag_names.assert_called_once_with(limit=None)
        db.library.tag_incidence.assert_called_once_with((*_MOOD_NAMES, "nom:energy_tier", "nom:tempo_tier"))
        assert result.mood_tier_correlations == {"happy": {"high_energy": 0.5, "low_energy": 0.5}}


class TestGetMoodValueCounts:
    """Tests for ``get_mood_value_counts``."""

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_counts_songs_per_tier_and_value(self) -> None:
        db = _db(
            _incidence(
                [
                    (1, "nom:mood-strict", "happy"),
                    (2, "nom:mood-strict", "happy"),
                    (2, "nom:mood-regular", "calm"),
                    (3, "nom:mood-loose", "dreamy"),
                ]
            )
        )

        assert get_mood_value_counts(db) == {
            ("nom:mood-strict", "happy"): 2,
            ("nom:mood-regular", "calm"): 1,
            ("nom:mood-loose", "dreamy"): 1,
        }
        db.library.tag_incidence.assert_called_once_with(_MOOD_NAMES, library=None)

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_passes_library_uuid_when_filtering_distribution(self) -> None:
        """The natural ``Library`` scope reaches the read as a ``LibraryIdentity``."""
        db = _db(_incidence([(2, "nom:mood-regular", "warm")]))
        library = Library(name="main", root_path="/music", library_uuid=_UUID)

        assert get_mood_value_counts(db, library=library) == {("nom:mood-regular", "warm"): 1}
        db.library.tag_incidence.assert_called_once_with(_MOOD_NAMES, library=LibraryIdentity(library_uuid=_UUID))


@pytest.mark.unit
@pytest.mark.mocked
def test_locators_for_carriers_preserves_order_scopes_uuid_and_drops_stale() -> None:
    """Public locator projection preserves input order and rejects stale/missing songs."""
    db = MagicMock()
    first_library = Library(name="first", root_path="/one", library_uuid=_UUID)
    second_uuid = "223e4567-e89b-42d3-a456-426614174000"
    second_library = Library(name="second", root_path="/two", library_uuid=second_uuid)
    db.library.list_libraries.return_value = [first_library, second_library]
    first = _song(1, normalized_path="one.mp3")
    stale = _song(2, normalized_path="stale.mp3")
    second = _song(3, normalized_path="two.mp3")

    def resolve(requested: list[SongIdentity]) -> list[Song]:
        available = {
            (_UUID, "one.mp3"): first,
            (second_uuid, "two.mp3"): second,
        }
        return [
            available[key]
            for key in ((item.library.library_uuid, item.normalized_path) for item in requested)
            if key in available
        ]

    db.library.list_songs_by_identity.side_effect = resolve
    carriers = [
        TrackSong(song=second, metadata={}, isrc=None),
        TrackSong(song=stale, metadata={}, isrc=None),
        TrackSong(song=first, metadata={}, isrc=None),
    ]

    assert locators_for_carriers(db, carriers) == [
        _locator("two.mp3").__class__(library=LibraryIdentity(library_uuid=second_uuid), normalized_path="two.mp3"),
        None,
        _locator("one.mp3"),
    ]


@pytest.mark.unit
@pytest.mark.mocked
def test_locators_for_carriers_ignores_libraries_without_uuid() -> None:
    db = MagicMock()
    db.library.list_libraries.return_value = [Library(name="new", root_path="/new")]
    carrier = TrackSong(song=_song(1), metadata={}, isrc=None)

    assert locators_for_carriers(db, [carrier]) == [None]
    db.library.list_songs_by_identity.assert_not_called()


@pytest.mark.unit
@pytest.mark.mocked
def test_locators_for_carriers_empty_input_is_a_noop() -> None:
    db = MagicMock()

    assert locators_for_carriers(db, []) == []
    db.library.list_libraries.assert_not_called()
    db.library.list_songs_by_identity.assert_not_called()


@pytest.mark.unit
@pytest.mark.mocked
def test_locators_for_carriers_rejects_malformed_input_deterministically() -> None:
    db = MagicMock()

    with pytest.raises(TypeError, match="only typed song carriers"):
        locators_for_carriers(db, [object()])  # type: ignore[list-item]

    db.library.list_libraries.assert_not_called()
    db.library.list_songs_by_identity.assert_not_called()
