"""Tests for nomarr.components.metadata.entity_seeding_comp module."""

from __future__ import annotations

import pytest

from nomarr.components.metadata.entity_seeding_comp import (
    build_song_tag_assignments,
    extract_entity_tag_mapping,
)


class TestBuildSongTagAssignments:
    """Tests for the locator-addressed assignment command derivation."""

    @pytest.mark.spec("20261221-061019-audio-metadata-is-derived-from-source-tags-without-embedded-song-metadat")
    @pytest.mark.spec("20261221-061019-song-hydration-is-an-atomic-idempotent-intent-with-bounded-batch-commits")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_flattens_name_and_value_from_entity_tags(self) -> None:
        """Entity tags flatten into ``(name, value)`` assignment commands."""
        assignments = build_song_tag_assignments(
            {
                "artist": "Canonical Artist",
                "artists": ["Canonical Artist", "Guest Artist"],
                "album": "Selected Ambient Works",
                "title": "Xtal",
                "label": "Warp",
                "genre": ["Ambient", "Drone"],
                "year": 1994,
            }
        )

        assert [(a.name, a.value) for a in assignments] == [
            ("artist", "Canonical Artist"),
            ("artists", "Canonical Artist"),
            ("artists", "Guest Artist"),
            ("album", "Selected Ambient Works"),
            ("title", "Xtal"),
            ("label", "Warp"),
            ("genre", "Ambient"),
            ("genre", "Drone"),
            ("year", 1994),
        ]


class TestExtractEntityTagMapping:
    """Tests for the hydration-ready entity tag mapping derivation."""

    @pytest.mark.spec("20261221-061019-audio-metadata-is-derived-from-source-tags-without-embedded-song-metadat")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_builds_mapping_from_raw_metadata(self) -> None:
        """Entity fields are flattened into name → value-list mapping."""
        metadata = {
            "artist": "Canonical Artist",
            "artists": ["Canonical Artist", "Guest Artist"],
            "album": "Selected Ambient Works",
            "title": "Xtal",
            "label": "Warp",
            "genre": ["Ambient", "Drone"],
            "year": 1994,
        }

        mapping = extract_entity_tag_mapping(metadata)

        assert mapping["artist"] == ["Canonical Artist"]
        assert mapping["artists"] == ["Canonical Artist", "Guest Artist"]
        assert mapping["album"] == ["Selected Ambient Works"]
        assert mapping["title"] == ["Xtal"]
        assert mapping["label"] == ["Warp"]
        assert mapping["genre"] == ["Ambient", "Drone"]
        assert mapping["year"] == [1994]


@pytest.mark.spec("20261224-111040-a-tag-value-too-long-to-store-is-cut")
@pytest.mark.proves("A tag value longer than the database can hold is cut to fit, so the song still goes through.")
@pytest.mark.unit
def test_a_value_longer_than_the_tag_column_is_cut_so_the_song_still_hydrates() -> None:
    """A 300-character credit list must not fail the song's hydration for good."""
    from nomarr.helpers.constants.file_tags import TAG_VALUE_MAX_LENGTH

    long_credit = "A" * 300
    mapping = extract_entity_tag_mapping({"artist": "Short", "album": long_credit})

    assert mapping["album"] == ["A" * TAG_VALUE_MAX_LENGTH]
    assert mapping["artist"] == ["Short"]
