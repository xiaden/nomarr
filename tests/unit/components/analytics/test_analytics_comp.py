"""Tests for ``nomarr.components.analytics.analytics_comp``."""

from __future__ import annotations

import json

import numpy as np
import pytest

from nomarr.components.analytics.analytics_comp import (
    compute_tag_correlation_matrix,
)
from nomarr.helpers.dataclasses.song_tag_dataclass import TagRef
from nomarr.helpers.dataclasses.tag_incidence_dataclass import TagIncidence
from nomarr.helpers.dto.analytics_dto import (
    ComputeTagCorrelationMatrixParams,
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
class TestComputeTagCorrelationMatrix:
    """Tests for ``compute_tag_correlation_matrix``."""

    @pytest.mark.spec("20261224-131634-mood-and-tag-charts-count-songs-not-tags")
    @pytest.mark.proves("Every count, share and pairing in the charts is a number of songs")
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

    @pytest.mark.spec("20261224-131634-mood-and-tag-charts-count-songs-not-tags")
    @pytest.mark.proves("Nothing is left out silently, so an empty cell means no song has both")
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

    @pytest.mark.spec("20261224-131634-mood-and-tag-charts-count-songs-not-tags")
    @pytest.mark.proves("Every count, share and pairing in the charts is a number of songs")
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

    @pytest.mark.spec("20261224-131634-mood-and-tag-charts-count-songs-not-tags")
    @pytest.mark.proves("a song counts once however often or in however many tiers it carries a value")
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
