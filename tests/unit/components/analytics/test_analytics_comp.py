"""Tests for ``nomarr.components.analytics.analytics_comp``."""

from __future__ import annotations

import json

import numpy as np
import pytest

from nomarr.components.analytics.analytics_comp import (
    compute_dominant_vibes,
    compute_mood_distribution,
    compute_tag_co_occurrence,
    compute_tag_correlation_matrix,
)
from nomarr.helpers.dataclasses.song_tag_dataclass import TagRef
from nomarr.helpers.dataclasses.tag_incidence_dataclass import TagIncidence
from nomarr.helpers.dto.analytics_dto import (
    ComputeTagCoOccurrenceParams,
    ComputeTagCorrelationMatrixParams,
    TagSpec,
)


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

    @pytest.mark.spec("20261221-073412-mood-analysis-counts-songs-per-mood-in-each-tier-ordered-by-count-then-n")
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

    @pytest.mark.spec("20261221-073412-mood-analysis-counts-songs-per-mood-in-each-tier-ordered-by-count-then-n")
    def test_counts_one_scalar_value_per_stored_row(self) -> None:
        """See the record this names."""
        counts = {("nom:mood-strict", "Happy"): 2, ("nom:mood-loose", "Dark"): 1}
        result = compute_mood_distribution(counts)
        assert result.mood_strict == {"Happy": 2}
        assert result.mood_loose == {"Dark": 1}


@pytest.mark.unit
class TestComputeTagCorrelationMatrix:
    """Tests for ``compute_tag_correlation_matrix``."""

    @pytest.mark.spec("20261221-073412-mood-correlations-are-shares-of-the-songs-carrying-the-first-mood")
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

    @pytest.mark.spec("20261221-073412-mood-correlations-are-shares-of-the-songs-carrying-the-first-mood")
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

    @pytest.mark.spec("20261221-073412-mood-correlations-are-shares-of-the-songs-carrying-the-first-mood")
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

    @pytest.mark.spec("20261221-073412-mood-analysis-counts-songs-per-mood-in-each-tier-ordered-by-count-then-n")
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
class TestComputeTagCoOccurrence:
    """Tests for ``compute_tag_co_occurrence``."""

    @pytest.mark.spec("20261221-061019-tag-analytics-computes-bounded-arbitrary-tag-co-occurrence-matrices")
    def test_empty_tags_produce_empty_matrix(self) -> None:
        params = ComputeTagCoOccurrenceParams(x_tags=[], y_tags=[], tag_data={})
        result = compute_tag_co_occurrence(params)
        assert result.matrix == []
        assert result.x_tags == []
        assert result.y_tags == []

    @pytest.mark.spec("20261221-061019-tag-analytics-computes-bounded-arbitrary-tag-co-occurrence-matrices")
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

    @pytest.mark.spec("20261221-061019-tag-analytics-computes-bounded-arbitrary-tag-co-occurrence-matrices")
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

    @pytest.mark.spec("20261221-061019-tag-analytics-computes-bounded-arbitrary-tag-co-occurrence-matrices")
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

    @pytest.mark.spec("20261221-073412-dominant-vibes-sum-counts-across-tiers-and-return-the-top-5-with-their-p")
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

    @pytest.mark.spec("20261221-073412-dominant-vibes-sum-counts-across-tiers-and-return-the-top-5-with-their-p")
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

    @pytest.mark.spec("20261221-073412-dominant-vibes-sum-counts-across-tiers-and-return-the-top-5-with-their-p")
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

    @pytest.mark.spec("20261221-073412-dominant-vibes-sum-counts-across-tiers-and-return-the-top-5-with-their-p")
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
