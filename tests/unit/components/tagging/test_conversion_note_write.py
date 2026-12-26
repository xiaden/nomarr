"""The conversion note survives every tag write.

A tag write clears the ``nom`` namespace of the file first, and the note is the only copy of what a
converted file was made from once the database is gone. Proves, on real files of every format, that the
note is written back in every write mode (none included) and with no tags at all; that a note the
database knows nothing of is kept; and that the note is never one of the song's tags.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import TYPE_CHECKING

import mutagen
import pytest
from mutagen.id3 import ID3

from nomarr.components.conversion.conversion_note_comp import read_conversion_note
from nomarr.components.tagging.tag_write_plan_comp import filter_tags_for_mode, nom_tags, with_conversion_note
from nomarr.components.tagging.tagging_writer_comp import TagWriter
from nomarr.helpers.dataclasses.song_tag_dataclass import SongTagAssignment
from nomarr.helpers.dto.path_dto import LibraryPath
from nomarr.helpers.tag_key_mapping import FileTagNames

if TYPE_CHECKING:
    from collections.abc import Mapping

_SPEC = "20261226-024250-writing-tags-never-removes-the-conversion-note"
_FIXTURES = Path(__file__).resolve().parents[4] / "tests/fixtures/library/good/AllFormats/SameTrack"
_NOTE = "mp3 128k 44.1kHz, lowpass 16.0kHz"
_OTHER = "flac 16-bit 44.1kHz"
_ASSIGNMENTS = (
    SongTagAssignment(namespace="nom", name="nom:mood-strict", value="happy", source="nomarr"),
    SongTagAssignment(namespace="nom", name="nom:bpm", value=120, source="nomarr"),
)


def _file(tmp_path: Path, ext: str) -> Path:
    path = tmp_path / f"song.{ext}"
    if ext == "mp3":
        path.write_bytes(b"\x00" * 64)  # ID3 frames are written in front of whatever the audio is
    else:
        shutil.copy2(_FIXTURES / f"cooltrack.{ext}", path)
    return path


def _tags(path: Path) -> Mapping[str, object]:  # mutagen mappings, not dicts: iterate ``.keys()``
    tags = ID3(path) if path.suffix == ".mp3" else mutagen.File(path).tags
    return tags or {}


def _note_of(path: Path) -> str | None:
    return read_conversion_note(_tags(path))


def _nom_names(path: Path) -> set[str]:
    keys = {str(key).removeprefix("TXXX:").removeprefix("----:com.apple.iTunes:") for key in _tags(path).keys()}  # noqa: SIM118
    names = {key.lower().replace(":", "_").replace("-", "_") for key in keys}  # one spelling for every container
    return {name for name in names if name.startswith("nom_")}


@pytest.mark.spec(_SPEC)
@pytest.mark.proves("It is written back in every write mode, none included.")
@pytest.mark.unit
@pytest.mark.parametrize("ext", ["mp3", "m4a", "flac", "ogg", "opus"])
@pytest.mark.parametrize("mode", ["none", "minimal", "full"])
def test_the_note_is_written_back_in_every_mode_and_nothing_else_survives_that_the_mode_drops(
    tmp_path: Path, ext: str, mode: str
) -> None:
    path = _file(tmp_path, ext)
    writer = TagWriter()
    # An earlier full write left moods, scores and an older note behind.
    writer.write_unplaced(
        path, with_conversion_note(filter_tags_for_mode(_ASSIGNMENTS, FileTagNames(), "full"), _OTHER), ext=ext
    )
    assert _note_of(path) == _OTHER

    tags = filter_tags_for_mode(_ASSIGNMENTS, FileTagNames(), mode)
    writer.write_unplaced(path, with_conversion_note(tags, _NOTE), ext=ext)

    assert _note_of(path) == _NOTE
    expected = {"none": set(), "minimal": {"nom_mood_strict"}, "full": {"nom_mood_strict", "nom_bpm"}}[mode]
    assert _nom_names(path) - {"nom_conversionnote"} == expected


@pytest.mark.spec(_SPEC)
@pytest.mark.proves("the note is the only copy of its facts once the database is gone")
@pytest.mark.unit
@pytest.mark.parametrize("ext", ["mp3", "m4a", "flac", "opus"])
def test_a_note_the_database_has_no_record_of_stays_and_a_recorded_one_replaces_it(tmp_path: Path, ext: str) -> None:
    path = _file(tmp_path, ext)
    writer = TagWriter()
    writer.write_unplaced(path, with_conversion_note(None, _OTHER), ext=ext)

    writer.write_unplaced(
        path, filter_tags_for_mode(_ASSIGNMENTS, FileTagNames(), "full"), ext=ext, keep_conversion_note=True
    )
    assert _note_of(path) == _OTHER

    writer.write_unplaced(path, with_conversion_note(None, _NOTE), ext=ext, keep_conversion_note=True)
    assert _note_of(path) == _NOTE  # the database's record wins

    # A file with no note gets none, and without keeping, the clearing takes the note with the rest.
    writer.write_unplaced(path, None, ext=ext)
    assert _note_of(path) is None


@pytest.mark.spec(_SPEC)
@pytest.mark.proves("It is written back in every write mode, none included.")
@pytest.mark.unit
def test_the_note_goes_through_the_safe_write_too(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = _file(tmp_path, "opus")
    monkeypatch.setattr("nomarr.components.tagging.safe_write_comp._supports_hardlinks", lambda *_a, **_k: True)
    lib_path = LibraryPath(relative=path.name, absolute=path, library_id=1, status="valid")

    result = TagWriter().write_safe(
        lib_path,
        with_conversion_note(None, _NOTE),
        tmp_path,
        int(path.stat().st_mtime * 1000),
        path.stat().st_size,
    )

    assert result.success is True
    assert _note_of(path) == _NOTE


@pytest.mark.spec(_SPEC)
@pytest.mark.proves("the note is the only copy of its facts once the database is gone")
@pytest.mark.unit
def test_the_note_is_bookkeeping_and_is_not_among_the_tags_a_song_has() -> None:
    tags = with_conversion_note(filter_tags_for_mode(_ASSIGNMENTS, FileTagNames(), "full"), _NOTE)

    assert tags is not None
    assert "nom:conversionnote" in {tag.name for tag in tags}
    # The database's tags (what lists, playlists and statistics read) are built from assignments alone.
    assert "nom:conversionnote" not in {tag.name for tag in (nom_tags(_ASSIGNMENTS, FileTagNames()) or ())}
    assert with_conversion_note(None, None) is None
    only = with_conversion_note(None, _NOTE)
    assert only is not None
    assert [tag.name for tag in only] == ["nom:conversionnote"]
