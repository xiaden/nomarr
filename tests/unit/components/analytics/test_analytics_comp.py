"""Tests for ``nomarr.components.analytics.analytics_comp``."""

from __future__ import annotations

import json

import numpy as np
import pytest

from nomarr.components.analytics.analytics_comp import (
    compute_mood_distribution,
    compute_mood_tier_counts,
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
    def test_every_mood_is_compared_with_every_mood_and_with_itself(self) -> None:
        """The grid holds 100% on its diagonal, and a cell that was left out never shows as 0%.

        Each row kept only its 10 highest correlates and skipped the diagonal, and only the
        top 20 moods were included; dropped cells showed as 0% on the page.
        """
        moods = [f"mood_{i:02d}" for i in range(22)]
        incidence = _incidence([(song, _mood(json.dumps(moods))) for song in range(3)])
        params = ComputeTagCorrelationMatrixParams(
            namespace="nom:",
            incidence=incidence,
            mood_tag_names=_MOOD_NAMES,
            tier_tag_keys=[],
        )
        result = compute_tag_correlation_matrix(params)
        assert sorted(result.mood_correlations) == moods
        assert all(row == dict.fromkeys(moods, 1.0) for row in result.mood_correlations.values())

    @pytest.mark.spec("20261221-073412-mood-correlations-are-shares-of-the-songs-carrying-the-first-mood")
    def test_mood_tier_correlation_is_share_of_mood_songs_carrying_each_tier_value(self) -> None:
        """Spec: mood-to-tier correlation = songs with the mood and tier value / songs with the mood, rounded to 3 places."""
        energy = "nom:energy_tier"
        tier = lambda value: TagRef(name=energy, value=value, namespace="nom")  # noqa: E731
        params = ComputeTagCorrelationMatrixParams(
            namespace="nom",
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
        assert result.mood_correlations["happy"] == {"happy": 1.0, "calm": 0.0}

    @pytest.mark.spec("20261221-073412-mood-analysis-counts-songs-per-mood-in-each-tier-ordered-by-count-then-n")
    def test_a_song_with_a_mood_in_two_tiers_counts_once(self) -> None:
        """Spec: correlations count songs, not assignments (same mood in strict and loose is one song)."""
        params = ComputeTagCorrelationMatrixParams(
            namespace="nom",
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
        assert result.mood_correlations["happy"] == {"happy": 1.0, "calm": 0.5}
        assert result.mood_correlations["calm"] == {"calm": 1.0, "happy": 1.0}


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
class TestComputeMoodTierCounts:
    """Tests for ``compute_mood_tier_counts``."""

    @pytest.mark.spec("20261221-073412-mood-analysis-counts-songs-per-mood-in-each-tier-ordered-by-count-then-n")
    def test_each_tier_keeps_its_own_count_ordered_by_count_then_name(self) -> None:
        """A mood's songs per tier are shown as they are, never summed across tiers."""
        counts = {
            ("nom:mood-strict", "Happy"): 1,
            ("nom:mood-regular", "Happy"): 2,
            ("nom:mood-loose", "Happy"): 3,
            ("nom:mood-loose", "Calm"): 3,
            ("nom:mood-loose", "Dark"): 5,
            ("nom:genre", "rock"): 9,
        }
        result = compute_mood_tier_counts(counts)
        assert [(i.mood, i.strict, i.regular, i.loose) for i in result] == [
            ("Dark", 0, 0, 5),
            ("Happy", 1, 2, 3),
            ("Calm", 0, 0, 3),
        ]
