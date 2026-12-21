"""Tests for ``nomarr.components.analytics.analytics_comp``."""

from __future__ import annotations

import json

import numpy as np
import pytest

from nomarr.components.analytics.analytics_comp import (
    compute_artist_tag_profile,
    compute_dominant_vibes,
    compute_mood_distribution,
    compute_tag_co_occurrence,
    compute_tag_correlation_matrix,
    compute_tag_frequencies,
)
from nomarr.helpers.dataclasses.song_tag_dataclass import TagRef
from nomarr.helpers.dataclasses.tag_incidence_dataclass import TagIncidence
from nomarr.helpers.dto.analytics_dto import (
    ComputeArtistTagProfileParams,
    ComputeTagCoOccurrenceParams,
    ComputeTagCorrelationMatrixParams,
    ComputeTagFrequenciesParams,
    TagSpec,
)


@pytest.mark.unit
class TestComputeTagFrequencies:
    """Tests for ``compute_tag_frequencies``."""

    def test_passthrough_preserves_nom_tag_rows(self) -> None:
        params = ComputeTagFrequenciesParams(
            namespace_prefix="nom:",
            total_files=5,
            nom_tag_rows=[("nom:mood-strict:happy", 3), ("nom:energy_tier:high", 2)],
            artist_rows=[("Beatles", 4)],
            genre_rows=[("Rock", 5)],
            album_rows=[("Abbey Road", 2)],
        )
        result = compute_tag_frequencies(params)
        assert result.nom_tags == [("nom:mood-strict:happy", 3), ("nom:energy_tier:high", 2)]

    def test_standard_tags_organized_by_category(self) -> None:
        params = ComputeTagFrequenciesParams(
            namespace_prefix="nom:",
            total_files=10,
            nom_tag_rows=[],
            artist_rows=[("Elvis", 7)],
            genre_rows=[("Country", 4)],
            album_rows=[("Blue Hawaii", 3)],
        )
        result = compute_tag_frequencies(params)
        assert result.standard_tags["artists"] == [("Elvis", 7)]
        assert result.standard_tags["genres"] == [("Country", 4)]
        assert result.standard_tags["albums"] == [("Blue Hawaii", 3)]

    def test_total_files_preserved(self) -> None:
        params = ComputeTagFrequenciesParams(
            namespace_prefix="nom:",
            total_files=42,
            nom_tag_rows=[],
            artist_rows=[],
            genre_rows=[],
            album_rows=[],
        )
        result = compute_tag_frequencies(params)
        assert result.total_files == 42

    def test_empty_inputs_produce_empty_results(self) -> None:
        params = ComputeTagFrequenciesParams(
            namespace_prefix="nom:",
            total_files=0,
            nom_tag_rows=[],
            artist_rows=[],
            genre_rows=[],
            album_rows=[],
        )
        result = compute_tag_frequencies(params)
        assert result.nom_tags == []
        assert result.standard_tags == {"artists": [], "genres": [], "albums": []}
        assert result.total_files == 0


def _incidence(carried: list[tuple[int, TagRef]]) -> TagIncidence:
    """A ``TagIncidence`` from ``(song number, tag)`` pairs; columns in order of first appearance."""
    tags: list[TagRef] = []
    songs: list[int] = []
    columns: list[int] = []
    for song, tag in carried:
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


def _mood(value: str, tier: str = "strict") -> TagRef:
    return TagRef(name=f"nom:mood-{tier}", value=value, namespace="nom")


_MOOD_NAMES = ("nom:mood-strict", "nom:mood-regular", "nom:mood-loose")


@pytest.mark.unit
class TestComputeMoodDistribution:
    """Tests for ``compute_mood_distribution``."""

    def test_returns_empty_tiers_for_empty_input(self) -> None:
        result = compute_mood_distribution({})
        assert result.mood_strict == {}
        assert result.mood_regular == {}
        assert result.mood_loose == {}
        assert result.top_moods == []

    def test_counts_strict_mood_values(self) -> None:
        counts = {
            ("mood-strict", json.dumps(["happy", "energetic"])): 1,
            ("mood-strict", json.dumps(["happy"])): 1,
        }
        result = compute_mood_distribution(counts)
        assert result.mood_strict["happy"] == 2
        assert result.mood_strict["energetic"] == 1

    def test_distributes_across_all_three_tiers(self) -> None:
        counts = {
            ("mood-strict", json.dumps(["happy"])): 1,
            ("mood-regular", json.dumps(["calm"])): 1,
            ("mood-loose", json.dumps(["dreamy"])): 1,
        }
        result = compute_mood_distribution(counts)
        assert "happy" in result.mood_strict
        assert "calm" in result.mood_regular
        assert "dreamy" in result.mood_loose

    def test_top_moods_aggregates_across_tiers(self) -> None:
        counts = {
            ("mood-strict", json.dumps(["happy", "happy"])): 1,
            ("mood-regular", json.dumps(["happy"])): 1,
        }
        result = compute_mood_distribution(counts)
        top_moods_dict = dict(result.top_moods)
        assert top_moods_dict["happy"] == 3

    def test_ignores_unknown_mood_types(self) -> None:
        counts = {("mood-unknown", json.dumps(["mystery"])): 1}
        result = compute_mood_distribution(counts)
        assert result.mood_strict == {}
        assert result.mood_regular == {}
        assert result.mood_loose == {}

    def test_counts_one_scalar_value_per_stored_row(self) -> None:
        """See the record this names."""
        counts = {("nom:mood-strict", "Happy"): 2, ("nom:mood-loose", "Dark"): 1}
        result = compute_mood_distribution(counts)
        assert result.mood_strict == {"Happy": 2}
        assert result.mood_loose == {"Dark": 1}


@pytest.mark.unit
class TestComputeTagCorrelationMatrix:
    """Tests for ``compute_tag_correlation_matrix``."""

    def test_returns_empty_when_no_mood_rows(self) -> None:
        params = ComputeTagCorrelationMatrixParams(
            namespace="nom:",
            top_n=10,
            incidence=_incidence([]),
            mood_tag_names=_MOOD_NAMES,
            tier_tag_keys=[],
        )
        result = compute_tag_correlation_matrix(params)
        assert result.mood_correlations == {}
        assert result.mood_tier_correlations == {}

    def test_two_moods_compute_mutual_correlation(self) -> None:
        # song 1 has "happy", song 2 has both "happy" and "calm"
        params = ComputeTagCorrelationMatrixParams(
            namespace="nom:",
            top_n=10,
            incidence=_incidence(
                [
                    (1, _mood(json.dumps(["happy"]))),
                    (2, _mood(json.dumps(["happy", "calm"]))),
                    (3, _mood(json.dumps(["calm"]))),
                ]
            ),
            mood_tag_names=_MOOD_NAMES,
            tier_tag_keys=[],
        )
        result = compute_tag_correlation_matrix(params)
        # happy appears in songs 1,2 (2 songs); calm appears in songs 2,3 (2 songs)
        # happy->calm: intersection(1,2)&(2,3)={2} = 1 / 2 = 0.5
        assert "happy" in result.mood_correlations
        assert result.mood_correlations["happy"]["calm"] == 0.5

    def test_respects_top_n_limit(self) -> None:
        incidence = _incidence([(i, _mood(json.dumps([f"mood_{i}"]))) for i in range(20)])
        params = ComputeTagCorrelationMatrixParams(
            namespace="nom:",
            top_n=5,
            incidence=incidence,
            mood_tag_names=_MOOD_NAMES,
            tier_tag_keys=[],
        )
        result = compute_tag_correlation_matrix(params)
        assert len(result.mood_correlations) <= 5

    def test_handles_malformed_json_rows_gracefully(self) -> None:
        params = ComputeTagCorrelationMatrixParams(
            namespace="nom:",
            top_n=10,
            incidence=_incidence([(1, _mood("bad json")), (2, _mood(json.dumps(["happy"])))]),
            mood_tag_names=_MOOD_NAMES,
            tier_tag_keys=[],
        )
        result = compute_tag_correlation_matrix(params)
        # Should not raise; just skip malformed rows
        assert isinstance(result.mood_correlations, dict)

    def test_mood_tier_correlation_is_share_of_mood_songs_carrying_each_tier_value(self) -> None:
        """Spec: mood-to-tier correlation = songs with the mood and tier value / songs with the mood, rounded to 3 places."""
        energy = "nom:energy_tier"
        tier = lambda value: TagRef(name=energy, value=value, namespace="nom")  # noqa: E731
        params = ComputeTagCorrelationMatrixParams(
            namespace="nom",
            top_n=10,
            incidence=_incidence(
                [
                    (1, _mood("happy")),
                    (2, _mood("happy")),
                    (3, _mood("happy")),
                    (4, _mood("calm")),
                    (1, tier("high")),
                    (2, tier("high")),
                    (3, tier("low")),
                    (4, tier("high")),
                ]
            ),
            mood_tag_names=_MOOD_NAMES,
            tier_tag_keys=[energy],
        )
        result = compute_tag_correlation_matrix(params)
        assert result.mood_tier_correlations["happy"] == {"high_energy": 0.667, "low_energy": 0.333}
        assert result.mood_tier_correlations["calm"] == {"high_energy": 1.0}
        assert result.mood_correlations["happy"] == {"calm": 0.0}

    def test_a_song_with_a_mood_in_two_tiers_counts_once(self) -> None:
        """Spec: correlations count songs, not assignments (same mood in strict and loose is one song)."""
        params = ComputeTagCorrelationMatrixParams(
            namespace="nom",
            top_n=10,
            incidence=_incidence(
                [
                    (1, _mood("happy", "strict")),
                    (1, _mood("happy", "loose")),
                    (1, _mood("calm", "loose")),
                    (2, _mood("happy", "strict")),
                ]
            ),
            mood_tag_names=_MOOD_NAMES,
            tier_tag_keys=[],
        )
        result = compute_tag_correlation_matrix(params)
        assert result.mood_correlations["happy"] == {"calm": 0.5}
        assert result.mood_correlations["calm"] == {"happy": 1.0}


@pytest.mark.unit
class TestComputeArtistTagProfile:
    """Tests for ``compute_artist_tag_profile``."""

    def test_returns_empty_profile_when_file_count_is_zero(self) -> None:
        params = ComputeArtistTagProfileParams(
            artist="The Beatles",
            file_count=0,
            namespace_prefix="nom:",
            tag_rows=[],
            limit=10,
        )
        result = compute_artist_tag_profile(params)
        assert result.artist == "The Beatles"
        assert result.file_count == 0
        assert result.top_tags == []
        assert result.moods == []
        assert result.avg_tags_per_file == 0.0

    def test_counts_tags_and_computes_averages(self) -> None:
        params = ComputeArtistTagProfileParams(
            artist="Bowie",
            file_count=2,
            namespace_prefix="nom:",
            tag_rows=[
                ("nom:energy_tier", json.dumps(["high"])),
                ("nom:energy_tier", json.dumps(["medium"])),
                ("nom:bpm", json.dumps([120.0])),
            ],
            limit=10,
        )
        result = compute_artist_tag_profile(params)
        assert result.file_count == 2
        tag_names = [t[0] for t in result.top_tags]
        assert "energy_tier" in tag_names
        assert "bpm" in tag_names

    def test_separates_mood_tags_from_regular_tags(self) -> None:
        params = ComputeArtistTagProfileParams(
            artist="Imagine Dragons",
            file_count=1,
            namespace_prefix="nom:",
            tag_rows=[
                ("nom:mood-strict", json.dumps(["energetic", "fierce"])),
                ("nom:energy_tier", json.dumps(["high"])),
            ],
            limit=10,
        )
        result = compute_artist_tag_profile(params)
        mood_names = [m[0] for m in result.moods]
        assert "energetic" in mood_names
        assert "fierce" in mood_names
        tag_names = [t[0] for t in result.top_tags]
        assert "mood-strict" not in tag_names

    def test_avg_tags_per_file_calculated_correctly(self) -> None:
        params = ComputeArtistTagProfileParams(
            artist="Artist",
            file_count=4,
            namespace_prefix="nom:",
            tag_rows=[
                ("nom:energy_tier", json.dumps(["high"])),
                ("nom:energy_tier", json.dumps(["low"])),
            ],
            limit=10,
        )
        result = compute_artist_tag_profile(params)
        # 2 non-mood tag occurrences over 4 files
        assert result.avg_tags_per_file == 0.5


@pytest.mark.unit
class TestComputeTagCoOccurrence:
    """Tests for ``compute_tag_co_occurrence``."""

    def test_empty_tags_produce_empty_matrix(self) -> None:
        params = ComputeTagCoOccurrenceParams(x_tags=[], y_tags=[], tag_data={})
        result = compute_tag_co_occurrence(params)
        assert result.matrix == []
        assert result.x_tags == []
        assert result.y_tags == []

    def test_intersection_count_in_matrix(self) -> None:
        x_tags = [TagSpec(key="mood-strict", value="happy")]
        y_tags = [TagSpec(key="mood-strict", value="calm")]
        tag_data = {
            ("mood-strict", "happy"): {"file_1", "file_2", "file_3"},
            ("mood-strict", "calm"): {"file_2", "file_3", "file_4"},
        }
        params = ComputeTagCoOccurrenceParams(x_tags=x_tags, y_tags=y_tags, tag_data=tag_data)
        result = compute_tag_co_occurrence(params)
        # matrix[0][0] = intersection of calm&happy = {file_2, file_3} = 2
        assert result.matrix[0][0] == 2

    def test_zero_intersection_when_no_shared_files(self) -> None:
        x_tags = [TagSpec(key="genre", value="rock")]
        y_tags = [TagSpec(key="genre", value="jazz")]
        tag_data = {
            ("genre", "rock"): {"file_1", "file_2"},
            ("genre", "jazz"): {"file_3", "file_4"},
        }
        params = ComputeTagCoOccurrenceParams(x_tags=x_tags, y_tags=y_tags, tag_data=tag_data)
        result = compute_tag_co_occurrence(params)
        assert result.matrix[0][0] == 0

    def test_missing_tag_in_data_treated_as_empty_set(self) -> None:
        x_tags = [TagSpec(key="genre", value="country")]
        y_tags = [TagSpec(key="mood-strict", value="happy")]
        tag_data: dict[tuple[str, str], set[str]] = {}  # no entries
        params = ComputeTagCoOccurrenceParams(x_tags=x_tags, y_tags=y_tags, tag_data=tag_data)
        result = compute_tag_co_occurrence(params)
        assert result.matrix[0][0] == 0


@pytest.mark.unit
class TestComputeDominantVibes:
    """Tests for ``compute_dominant_vibes``."""

    def test_returns_empty_for_empty_balance(self) -> None:
        result = compute_dominant_vibes({})
        assert result == []

    def test_returns_empty_when_all_tiers_empty(self) -> None:
        result = compute_dominant_vibes({"strict": [], "regular": [], "loose": []})
        assert result == []

    def test_returns_top_5_moods(self) -> None:
        balance = {
            "strict": [
                {"mood": "a", "count": 10},
                {"mood": "b", "count": 8},
                {"mood": "c", "count": 6},
                {"mood": "d", "count": 4},
                {"mood": "e", "count": 2},
                {"mood": "f", "count": 1},
            ]
        }
        result = compute_dominant_vibes(balance)
        assert len(result) == 5
        assert result[0]["mood"] == "a"

    def test_aggregates_counts_across_tiers(self) -> None:
        balance = {
            "strict": [{"mood": "happy", "count": 3}],
            "regular": [{"mood": "happy", "count": 5}],
            "loose": [{"mood": "happy", "count": 2}],
        }
        result = compute_dominant_vibes(balance)
        assert len(result) == 1
        assert result[0]["mood"] == "happy"
        # total = 10, percentage = 100%
        assert result[0]["percentage"] == 100.0

    def test_percentage_sums_correctly(self) -> None:
        balance = {
            "strict": [
                {"mood": "happy", "count": 7},
                {"mood": "sad", "count": 3},
            ]
        }
        result = compute_dominant_vibes(balance)
        assert len(result) == 2
        percentages = [r["percentage"] for r in result]
        assert abs(sum(percentages) - 100.0) < 0.1

    def test_sorts_by_frequency_descending(self) -> None:
        balance = {
            "strict": [
                {"mood": "calm", "count": 2},
                {"mood": "energetic", "count": 8},
                {"mood": "happy", "count": 5},
            ]
        }
        result = compute_dominant_vibes(balance)
        assert result[0]["mood"] == "energetic"
        assert result[1]["mood"] == "happy"
        assert result[2]["mood"] == "calm"
