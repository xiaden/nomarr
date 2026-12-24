"""Unit tests for nomarr.components.tagging.tag_normalization_comp module.

Tests tag normalization functions for different audio formats.
"""

import json

import pytest

from nomarr.components.tagging.tag_normalization_comp import (
    normalize_id3_tags,
    normalize_mp4_tags,
    normalize_vorbis_tags,
)


class TestNormalizationIsrc:
    """ISRC metadata is normalized for every supported tag representation."""

    @pytest.mark.spec("20261221-073412-a-song-s-isrc-is-read-from-every-container-into-one-canonical-isrc-tag")
    @pytest.mark.unit
    @pytest.mark.proves(
        "A song's ISRC is read from ID3 TSRC, the MP4 freeform ISRC atom and the Vorbis ISRC comment into the same canonical isrc tag"
    )
    def test_normalizes_id3_tsrc(self) -> None:
        assert normalize_id3_tags({"TSRC": "USRC17607839"})["isrc"] == '["USRC17607839"]'

    @pytest.mark.spec("20261221-073412-a-song-s-isrc-is-read-from-every-container-into-one-canonical-isrc-tag")
    @pytest.mark.unit
    @pytest.mark.proves("the MP4 freeform ISRC atom")
    def test_normalizes_mp4_freeform_isrc(self) -> None:
        tags = {"----:com.apple.iTunes:ISRC": [b"USRC17607839"]}
        assert normalize_mp4_tags(tags)["isrc"] == '["USRC17607839"]'

    @pytest.mark.spec("20261221-073412-a-song-s-isrc-is-read-from-every-container-into-one-canonical-isrc-tag")
    @pytest.mark.unit
    @pytest.mark.proves("the Vorbis ISRC comment into the same canonical isrc tag")
    def test_normalizes_vorbis_isrc(self) -> None:
        assert normalize_vorbis_tags({"ISRC": ["USRC17607839"]})["isrc"] == '["USRC17607839"]'


@pytest.mark.unit
@pytest.mark.parametrize(
    ("pair", "text"),
    [((3, 12), "3/12"), ((3, 0), "3")],
)
@pytest.mark.spec("20261223-194624-track-and-disc-numbers-are-read-from-every-container-as-number-or-number")
@pytest.mark.proves("the number/total pairs in MP4 files are read as numbers")
def test_mp4_track_and_disc_pairs_read_as_number_and_total(pair: tuple[int, int], text: str) -> None:
    """mutagen returns MP4 track and disc numbers as a list of (number, total) tuples."""
    tags = normalize_mp4_tags({"trkn": [pair], "disk": [pair]})

    assert tags == normalize_vorbis_tags({"tracknumber": [text], "discnumber": [text]})
    assert json.loads(tags["tracknumber"]) == [text]
