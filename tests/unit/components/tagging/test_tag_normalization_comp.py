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

    @pytest.mark.spec("20261224-131634-a-song-reads-the-same-whatever-file-format-it-is-stored-in")
    @pytest.mark.proves("mean the same and have one form in Nomarr, whether the file is MP3, MP4 or a Vorbis format")
    @pytest.mark.unit
    def test_normalizes_id3_tsrc(self) -> None:
        assert normalize_id3_tags({"TSRC": "USRC17607839"})["isrc"] == '["USRC17607839"]'

    @pytest.mark.spec("20261224-131634-a-song-reads-the-same-whatever-file-format-it-is-stored-in")
    @pytest.mark.proves("mean the same and have one form in Nomarr, whether the file is MP3, MP4 or a Vorbis format")
    @pytest.mark.unit
    def test_normalizes_mp4_freeform_isrc(self) -> None:
        tags = {"----:com.apple.iTunes:ISRC": [b"USRC17607839"]}
        assert normalize_mp4_tags(tags)["isrc"] == '["USRC17607839"]'

    @pytest.mark.spec("20261224-131634-a-song-reads-the-same-whatever-file-format-it-is-stored-in")
    @pytest.mark.proves("mean the same and have one form in Nomarr, whether the file is MP3, MP4 or a Vorbis format")
    @pytest.mark.unit
    def test_normalizes_vorbis_isrc(self) -> None:
        assert normalize_vorbis_tags({"ISRC": ["USRC17607839"]})["isrc"] == '["USRC17607839"]'


@pytest.mark.unit
@pytest.mark.parametrize(
    ("pair", "text"),
    [((3, 12), "3/12"), ((3, 0), "3")],
)
@pytest.mark.spec("20261224-131634-a-song-reads-the-same-whatever-file-format-it-is-stored-in")
@pytest.mark.proves("mean the same and have one form in Nomarr, whether the file is MP3, MP4 or a Vorbis format")
def test_mp4_track_and_disc_pairs_read_as_number_and_total(pair: tuple[int, int], text: str) -> None:
    """mutagen returns MP4 track and disc numbers as a list of (number, total) tuples."""
    tags = normalize_mp4_tags({"trkn": [pair], "disk": [pair]})

    assert tags == normalize_vorbis_tags({"tracknumber": [text], "discnumber": [text]})
    assert json.loads(tags["tracknumber"]) == [text]


@pytest.mark.unit
@pytest.mark.spec("20261225-042940-a-song-s-year-is-the-year-it-first-came-out-whatever-the-file-type")
@pytest.mark.proves("from the release date only when there is no original one")
def test_original_and_release_dates_stay_apart_in_every_format() -> None:
    expected = {"original_date": '["1971-06-01"]', "date": '["2005-03-04"]'}

    assert normalize_vorbis_tags({"ORIGINAL DATE": ["1971-06-01"], "DATE": ["2005-03-04"]}) == expected
    assert normalize_id3_tags({"TDOR": ["1971-06-01"], "TDRC": ["2005-03-04"]}) == expected
    assert (
        normalize_mp4_tags(
            {"----:com.apple.iTunes:Original Date": [b"1971-06-01"], "\xa9day": ["2005-03-04"]},
        )
        == expected
    )
