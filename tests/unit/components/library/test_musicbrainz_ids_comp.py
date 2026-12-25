"""MusicBrainz IDs are read from every container into canonical source tags."""

from __future__ import annotations

import pytest
from mutagen.id3 import ID3, TXXX, UFID
from mutagen.mp4 import MP4FreeForm, MP4Tags

from nomarr.components.library.musicbrainz_ids_comp import read_musicbrainz_ids
from nomarr.components.metadata.entity_seeding_comp import extract_entity_tag_mapping

REC = "b9ad642e-b012-41c7-b72a-42cf4911f9ff"
ART1 = "5b11f4ce-a62d-471e-81fc-a69a8278c7da"
ART2 = "a74b1b7f-71a5-4011-9441-d0b5e4122711"
REL = "1d4d7e5c-8f53-4a4c-9e09-0a4f3d1b6a11"
RG = "2f4f3b0e-7d8e-4c3a-8d9a-3d9b5b1e0c22"
WORK = "3a5a4c1f-8e9f-4d4b-9eab-4eac6c2f1d33"


class TestReadMusicBrainzIds:
    @pytest.mark.spec("20261223-054122-a-file-s-musicbrainz-ids-are-read-from-every-container-into-five-canonic")
    @pytest.mark.proves("UFID and TXXX frames in ID3, freeform atoms in MP4, comments in Vorbis formats")
    def test_id3_reads_ufid_recording_and_txxx_others(self) -> None:
        tags = ID3()
        tags.add(UFID(owner="http://musicbrainz.org", data=REC.encode()))
        tags.add(TXXX(encoding=3, desc="MusicBrainz Artist Id", text=[ART1, ART2]))
        tags.add(TXXX(encoding=3, desc="MusicBrainz Album Id", text=[REL]))
        tags.add(TXXX(encoding=3, desc="MusicBrainz Release Group Id", text=[RG]))
        tags.add(TXXX(encoding=3, desc="MusicBrainz Work Id", text=[WORK]))
        assert read_musicbrainz_ids(tags) == {
            "musicbrainz_recordingid": [REC],
            "musicbrainz_artistid": [ART1, ART2],
            "musicbrainz_albumid": [REL],
            "musicbrainz_releasegroupid": [RG],
            "musicbrainz_workid": [WORK],
        }

    @pytest.mark.spec("20261223-054122-a-file-s-musicbrainz-ids-are-read-from-every-container-into-five-canonic")
    @pytest.mark.proves("All artist IDs are kept, de-duplicated")
    def test_vorbis_comments_in_either_case_and_lowercased_ids(self) -> None:
        tags = {"MUSICBRAINZ_TRACKID": [REC.upper()], "musicbrainz_artistid": [ART1, ART1]}
        assert read_musicbrainz_ids(tags) == {"musicbrainz_recordingid": [REC], "musicbrainz_artistid": [ART1]}

    @pytest.mark.spec("20261223-054122-a-file-s-musicbrainz-ids-are-read-from-every-container-into-five-canonic")
    @pytest.mark.proves("UFID and TXXX frames in ID3, freeform atoms in MP4, comments in Vorbis formats")
    def test_mp4_freeform_atoms(self) -> None:
        tags = MP4Tags()
        tags["----:com.apple.iTunes:MusicBrainz Track Id"] = [MP4FreeForm(REC.encode())]
        tags["----:com.apple.iTunes:MusicBrainz Album Id"] = [MP4FreeForm(REL.encode())]
        assert read_musicbrainz_ids(tags) == {"musicbrainz_recordingid": [REC], "musicbrainz_albumid": [REL]}

    @pytest.mark.spec("20261223-054122-a-file-s-musicbrainz-ids-are-read-from-every-container-into-five-canonic")
    @pytest.mark.proves("'Release Track Id' (the track on a release) is not the recording and is not read.")
    def test_release_track_id_is_not_the_recording(self) -> None:
        assert read_musicbrainz_ids({"MUSICBRAINZ_RELEASETRACKID": [REC]}) == {}

    @pytest.mark.spec("20261223-054122-a-file-s-musicbrainz-ids-are-read-from-every-container-into-five-canonic")
    @pytest.mark.proves("A value that is not a UUID is ignored")
    def test_values_that_are_not_uuids_are_ignored(self) -> None:
        tags = {"MUSICBRAINZ_TRACKID": ["not-a-uuid"], "MUSICBRAINZ_ALBUMID": [""]}
        assert read_musicbrainz_ids(tags) == {}

    @pytest.mark.spec("20261223-054122-a-file-s-musicbrainz-ids-are-read-from-every-container-into-five-canonic")
    @pytest.mark.proves("read from the places Picard writes them")
    def test_ufid_of_another_owner_is_ignored(self) -> None:
        tags = ID3()
        tags.add(UFID(owner="http://example.com", data=REC.encode()))
        tags.add(UFID(owner="http://musicbrainz.org.example", data=REC.encode()))
        assert read_musicbrainz_ids(tags) == {}

    @pytest.mark.spec("20261223-054122-a-file-s-musicbrainz-ids-are-read-from-every-container-into-five-canonic")
    @pytest.mark.proves("of the other IDs the first in the file wins")
    def test_first_of_several_recording_ids_wins(self) -> None:
        other = "c0ffee00-1111-4222-8333-444455556666"
        assert read_musicbrainz_ids({"MUSICBRAINZ_TRACKID": [REC, other]}) == {"musicbrainz_recordingid": [REC]}


class TestEntityTags:
    @pytest.mark.spec("20261225-230708-a-file-s-musicbrainz-ids-are-stored-as-ordinary-tags-of-the-song")
    @pytest.mark.proves("are stored as ordinary tags on the song, the same way artist, album and ISRC are")
    def test_ids_become_source_tags_beside_the_isrc(self) -> None:
        mapping = extract_entity_tag_mapping(
            {
                "title": "Song",
                "isrc": "USRC17607839",
                "musicbrainz": {"musicbrainz_recordingid": [REC], "musicbrainz_artistid": [ART1, ART2]},
            }
        )
        assert mapping["musicbrainz_recordingid"] == [REC]
        assert mapping["musicbrainz_artistid"] == [ART1, ART2]
        assert mapping["isrc"] == ["USRC17607839"]
        assert not any(name.startswith("nom:") for name in mapping)

    @pytest.mark.spec("20261225-230708-nomarr-stores-what-a-file-says-and-invents-nothing")
    @pytest.mark.proves("never makes up a value that is missing or malformed")
    def test_a_file_without_ids_adds_no_musicbrainz_tags(self) -> None:
        mapping = extract_entity_tag_mapping({"title": "Song", "musicbrainz": {}})
        assert not any(name.startswith("musicbrainz") for name in mapping)
