"""Tests for writing curated genre/artist/album/title edits back into the file's own fields."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from mutagen.flac import FLAC
from mutagen.id3 import ID3, TCON, TIT2, TPE1
from mutagen.mp4 import MP4
from mutagen.oggopus import OggOpus

from nomarr.components.library.metadata_extraction_comp import extract_metadata
from nomarr.components.metadata.entity_seeding_comp import extract_entity_tag_mapping
from nomarr.components.tagging.standard_tags_comp import standard_tag_changes
from nomarr.components.tagging.tagging_writer_comp import TagWriter
from nomarr.helpers.constants.file_tags import TAG_VALUE_MAX_LENGTH
from nomarr.helpers.dto.path_dto import LibraryPath

_FIXTURE_DIR = Path(__file__).resolve().parents[4] / "tests/fixtures/library/good/AllFormats/SameTrack"


def _read(path: Path) -> dict[str, list[str | int | float]]:
    """The file's values exactly as Nomarr's reader turns them into database tags."""
    lib_path = LibraryPath(relative=path.name, absolute=path, library_id=1, status="valid")
    return extract_entity_tag_mapping(extract_metadata(lib_path))


def _write(path: Path, standard: dict[str, list[str]]) -> None:
    lib_path = LibraryPath(relative=path.name, absolute=path, library_id=1, status="valid")
    TagWriter().write(lib_path, None, standard)


def _mp3(tmp_path: Path) -> Path:
    """A tiny valid MP3 (silent MPEG-1 Layer III frames) tagged the way taggers commonly do."""
    path = tmp_path / "song.mp3"
    path.write_bytes((b"\xff\xfb\x90\x64" + b"\x00" * 413) * 20)
    id3 = ID3()
    id3.add(TCON(encoding=3, text=["Rock; Artcore"]))
    id3.add(TPE1(encoding=3, text=["Earth, Wind & Fire"]))
    id3.add(TIT2(encoding=3, text=["September"]))
    id3.save(str(path))
    return path


def _m4a(tmp_path: Path) -> Path:
    path = tmp_path / "song.m4a"
    shutil.copy2(_FIXTURE_DIR / "cooltrack.m4a", path)
    mp4 = MP4(str(path))
    if mp4.tags is None:
        mp4.add_tags()
    assert mp4.tags is not None
    mp4.tags["\xa9gen"] = ["Rock; Artcore"]
    mp4.tags["\xa9ART"] = ["Earth, Wind & Fire"]
    mp4.tags["\xa9nam"] = ["September"]
    mp4.save()
    return path


def _flac(tmp_path: Path) -> Path:
    path = tmp_path / "song.flac"
    shutil.copy2(_FIXTURE_DIR / "cooltrack.flac", path)
    flac = FLAC(str(path))
    if flac.tags is None:
        flac.add_tags()
    assert flac.tags is not None
    flac.tags["GENRE"] = ["Rock; Artcore"]
    flac.tags["ARTIST"] = ["Earth, Wind & Fire"]
    flac.tags["TITLE"] = ["September"]
    flac.save()
    return path


def _opus(tmp_path: Path) -> Path:
    path = tmp_path / "song.opus"
    shutil.copy2(_FIXTURE_DIR / "cooltrack.opus", path)
    opus = OggOpus(str(path))
    assert opus.tags is not None
    opus.tags["GENRE"] = ["Rock; Artcore"]
    opus.tags["ARTIST"] = ["Earth, Wind & Fire"]
    opus.tags["TITLE"] = ["September"]
    opus.save()
    return path


_MAKERS = [
    pytest.param(_mp3, id="mp3"),
    pytest.param(_m4a, id="m4a"),
    pytest.param(_flac, id="flac"),
    pytest.param(_opus, id="opus"),
]


class TestStandardTagChanges:
    @pytest.mark.spec("20261221-073412-curated-standard-tags-are-written-back-into-the-file-s-own-fields-change")
    @pytest.mark.proves("A file's own field is rewritten only when its values differ from the database")
    def test_unedited_song_rewrites_nothing(self) -> None:
        # Spec: tag writes carry every changed tag, and only changed ones; a song
        # nobody edited keeps its fields as they are.
        read = {"genre": ["Rock", "Pop"], "artist": ["A"], "artists": ["A"], "title": ["T"]}
        assert standard_tag_changes(read, read) == {}

    @pytest.mark.spec("20261221-073412-curated-standard-tags-are-written-back-into-the-file-s-own-fields-change")
    @pytest.mark.proves("A file's own field is rewritten only when its values differ from the database")
    def test_repeats_are_not_changes(self) -> None:
        # Spec: repeated values are not changes.
        assert standard_tag_changes({"genre": ["Rock", "Pop"]}, {"genre": ["Rock", "Pop", "Rock"]}) == {}

    @pytest.mark.spec("20261221-073412-curated-standard-tags-are-written-back-into-the-file-s-own-fields-change")
    @pytest.mark.proves("Multi-valued fields compare in order.")
    def test_reorder_rewrites_the_field_in_database_order(self) -> None:
        # Spec: multi-valued fields compare in order, so a reorder made in Curate reaches the file.
        assert standard_tag_changes({"genre": ["Pop", "Rock"]}, {"genre": ["Rock", "Pop"]}) == {
            "genre": ["Pop", "Rock"]
        }
        changes = standard_tag_changes(
            {"artist": ["B"], "artists": ["B", "A"]}, {"artist": ["B"], "artists": ["A", "B"]}
        )
        assert changes == {"artists": ["B", "A"], "artist": ["B"]}

    @pytest.mark.spec("20261221-073412-curated-standard-tags-are-written-back-into-the-file-s-own-fields-change")
    @pytest.mark.proves("A file's own field is rewritten only when its values differ from the database")
    def test_removed_genre_rewrites_genre_in_database_order(self) -> None:
        # Spec: Curate's Remove reaches the file.
        changes = standard_tag_changes({"genre": ["Pop", "Folk"]}, {"genre": ["Rock", "Pop", "Folk"]})
        assert changes == {"genre": ["Pop", "Folk"]}

    @pytest.mark.spec("20261223-194624-renaming-merging-splitting-or-removing-an-artist-in-curate-also-changes-")
    @pytest.mark.proves("Changing only one would let the next read of the file put the old name back.")
    def test_artist_edit_writes_artist_and_artists_together(self) -> None:
        # Spec: the reader derives artist and artists from each other, so a rename writes both.
        changes = standard_tag_changes(
            {"artist": ["Earth, Wind & Fire"], "artists": ["Earth, Wind & Fire"]},
            {"artist": ["Earth, Wind & Fire"], "artists": ["Earth", "Wind & Fire"]},
        )
        assert changes == {"artists": ["Earth, Wind & Fire"], "artist": ["Earth, Wind & Fire"]}

    @pytest.mark.spec("20261221-073412-curated-standard-tags-are-written-back-into-the-file-s-own-fields-change")
    @pytest.mark.proves("A file's own field is rewritten only when its values differ from the database")
    def test_an_artist_the_database_holds_only_cut_is_not_rewritten(self) -> None:
        # Spec: the reader cuts a value to TAG_VALUE_MAX_LENGTH; the file's longer artist is not a difference.
        cut = "A" * TAG_VALUE_MAX_LENGTH
        changes = standard_tag_changes(
            {"artist": [cut], "artists": ["A", "B"]},
            {"artist": [cut], "artists": ["A"]},
        )
        assert changes == {"artists": ["A", "B"]}


@pytest.mark.integration
@pytest.mark.parametrize("make", _MAKERS)
class TestCuratedEditsReachTheFile:
    @pytest.mark.spec("20261221-073412-curated-standard-tags-are-written-back-into-the-file-s-own-fields-change")
    @pytest.mark.proves("A file's own field is rewritten only when its values differ from the database")
    def test_written_file_reads_back_as_the_database(self, tmp_path: Path, make) -> None:
        # Spec: after a tag write, reading the file gives the curated database values.
        path = make(tmp_path)
        db_values = {
            "genre": ["Rock"],
            "artist": ["Earth, Wind & Fire"],
            "artists": ["Earth, Wind & Fire"],
            "title": ["September (Remastered)"],
        }
        _write(path, standard_tag_changes(db_values, _read(path)))
        read = _read(path)
        assert read["genre"] == ["Rock"]
        assert read["artist"] == ["Earth, Wind & Fire"]
        assert read["artists"] == ["Earth, Wind & Fire"]
        assert read["title"] == ["September (Remastered)"]
        assert standard_tag_changes(db_values, read) == {}

    @pytest.mark.spec("20261221-073412-curated-standard-tags-are-written-back-into-the-file-s-own-fields-change")
    @pytest.mark.proves('strings such as "Rock; Artcore" or artists such as "Earth, Wind & Fire" stay as they are')
    def test_unchanged_fields_keep_their_raw_form(self, tmp_path: Path, make) -> None:
        # Spec: only edited fields are rewritten; an untouched "Rock; Artcore" string stays one string.
        path = make(tmp_path)
        before = _read(path)
        db_values = {**before, "title": ["Another Title"]}
        changes = standard_tag_changes(db_values, before)
        assert set(changes) == {"title"}
        _write(path, changes)
        if path.suffix == ".mp3":
            assert ID3(str(path)).getall("TCON")[0].text == ["Rock; Artcore"]
        elif path.suffix == ".m4a":
            assert MP4(str(path)).tags["\xa9gen"] == ["Rock; Artcore"]  # type: ignore[index]
        elif path.suffix == ".flac":
            assert FLAC(str(path)).tags["GENRE"] == ["Rock; Artcore"]  # type: ignore[index]
        else:
            assert OggOpus(str(path)).tags["GENRE"] == ["Rock; Artcore"]  # type: ignore[index]
        assert _read(path)["title"] == ["Another Title"]

    @pytest.mark.spec("20261221-073412-curated-standard-tags-are-written-back-into-the-file-s-own-fields-change")
    @pytest.mark.proves("A field whose last value was removed is taken out of the file.")
    def test_removing_every_genre_clears_it(self, tmp_path: Path, make) -> None:
        # Spec: Remove of a song's last genre leaves the file with no genre.
        path = make(tmp_path)
        before = _read(path)
        db_values = {name: values for name, values in before.items() if name != "genre"}
        _write(path, standard_tag_changes(db_values, before))
        assert "genre" not in _read(path)

    @pytest.mark.spec("20261221-073412-curated-standard-tags-are-written-back-into-the-file-s-own-fields-change")
    @pytest.mark.proves("Multi-valued fields compare in order.")
    def test_reordered_genres_read_back_in_database_order(self, tmp_path: Path, make) -> None:
        # Spec: a reorder made in Curate reaches the file and reads back in the database's order.
        path = make(tmp_path)
        _write(path, {"genre": ["Rock", "Pop", "Folk"]})
        db_values = {**_read(path), "genre": ["Folk", "Rock", "Pop"]}
        _write(path, standard_tag_changes(db_values, _read(path)))
        assert _read(path)["genre"] == ["Folk", "Rock", "Pop"]
        assert standard_tag_changes(db_values, _read(path)) == {}
