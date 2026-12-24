"""Tests for nomarr.components.metadata.entity_seeding_comp module."""

from __future__ import annotations

import pytest

from nomarr.components.metadata.entity_seeding_comp import (
    extract_entity_tag_mapping,
)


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
