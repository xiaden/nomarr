"""A song's year is read the same way from every file type, from real files written with mutagen."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from mutagen.flac import FLAC
from mutagen.id3 import ID3, TDOR, TDRC, TXXX
from mutagen.mp4 import MP4, MP4FreeForm
from mutagen.oggopus import OggOpus

from nomarr.components.library.metadata_extraction_comp import extract_metadata, resolve_year
from nomarr.helpers.dto.path_dto import LibraryPath

pytestmark = pytest.mark.unit

_SPEC = "20261225-042940-a-song-s-year-is-the-year-it-first-came-out-whatever-the-file-type"
_FIXTURE_DIR = Path(__file__).resolve().parents[4] / "tests/fixtures/library/good/AllFormats/SameTrack"
_ORIGINAL_QUOTE = "The year is read from the original year or original date in the file"
_RELEASE_QUOTE = "from the release date only when there is no original one"
_PLACEHOLDER_QUOTE = "A year before 1000 is no year"
_NO_YEAR_QUOTE = "a song without a real one has no year"

_PLACEHOLDER = "0001-01-01"


def _read_year(path: Path) -> int | None:
    lib_path = LibraryPath(relative=path.name, absolute=path, library_id=1, status="valid")
    return extract_metadata(lib_path)["year"]


def _vorbis(make_path: Path, cls: type[FLAC] | type[OggOpus], fixture: str, fields: dict[str, str]) -> Path:
    shutil.copy2(_FIXTURE_DIR / fixture, make_path)
    audio = cls(str(make_path))
    if audio.tags is None:
        audio.add_tags()
    assert audio.tags is not None
    for key in ("DATE", "YEAR", "ORIGINALDATE", "ORIGINALYEAR"):
        if key in audio.tags:
            del audio.tags[key]
    for key, value in fields.items():
        audio.tags[key] = [value]
    audio.save()
    return make_path


def _opus(tmp_path: Path, original: dict[str, str], release: str | None) -> Path:
    fields = dict(original)
    if release is not None:
        fields["DATE"] = release
    return _vorbis(tmp_path / "song.opus", OggOpus, "cooltrack.opus", fields)


def _flac(tmp_path: Path, original: dict[str, str], release: str | None) -> Path:
    fields = dict(original)
    if release is not None:
        fields["DATE"] = release
    return _vorbis(tmp_path / "song.flac", FLAC, "cooltrack.flac", fields)


def _mp3(tmp_path: Path, original: dict[str, str], release: str | None) -> Path:
    path = tmp_path / "song.mp3"
    path.write_bytes((b"\xff\xfb\x90\x64" + b"\x00" * 413) * 20)
    id3 = ID3()
    for name, value in original.items():
        if name == "TDOR":
            id3.add(TDOR(encoding=3, text=[value]))
        else:
            id3.add(TXXX(encoding=3, desc=name, text=[value]))
    if release is not None:
        id3.add(TDRC(encoding=3, text=[release]))
    id3.save(str(path))
    return path


def _m4a(tmp_path: Path, original: dict[str, str], release: str | None) -> Path:
    path = tmp_path / "song.m4a"
    shutil.copy2(_FIXTURE_DIR / "cooltrack.m4a", path)
    mp4 = MP4(str(path))
    if mp4.tags is None:
        mp4.add_tags()
    assert mp4.tags is not None
    mp4.tags.clear()
    for name, value in original.items():
        mp4.tags[f"----:com.apple.iTunes:{name}"] = [MP4FreeForm(value.encode())]
    if release is not None:
        mp4.tags["\xa9day"] = [release]
    mp4.save()
    return path


# Each file type with the names a tagger writes the original year and date under.
_ORIGINAL_NAMES = {
    "opus": ["ORIGINALYEAR", "ORIGINALDATE", "ORIGINAL YEAR", "ORIGINAL DATE", "originaldate"],
    "flac": ["ORIGINALYEAR", "ORIGINALDATE", "ORIGINAL YEAR", "ORIGINAL DATE"],
    "mp3": ["TDOR", "ORIGINALYEAR", "ORIGINALDATE", "Original Year", "Original Date"],
    "m4a": ["originalyear", "originaldate", "Original Year", "Original Date"],
}
_MAKERS = {"opus": _opus, "flac": _flac, "mp3": _mp3, "m4a": _m4a}
_CASES = [(kind, name) for kind, names in _ORIGINAL_NAMES.items() for name in names]


@pytest.mark.parametrize(("kind", "name"), _CASES)
@pytest.mark.spec(_SPEC)
@pytest.mark.proves(_ORIGINAL_QUOTE)
def test_the_original_year_beats_a_later_release_date(tmp_path: Path, kind: str, name: str) -> None:
    value = "1971-06-01" if name.upper().endswith(("DATE", "TDOR")) else "1971"
    path = _MAKERS[kind](tmp_path, {name: value}, "2005-03-04")

    assert _read_year(path) == 1971


@pytest.mark.parametrize("kind", list(_MAKERS))
@pytest.mark.spec(_SPEC)
@pytest.mark.proves(_RELEASE_QUOTE)
def test_the_release_date_is_used_when_there_is_no_original(tmp_path: Path, kind: str) -> None:
    assert _read_year(_MAKERS[kind](tmp_path, {}, "2005-03-04")) == 2005


_PLACEHOLDER_ORIGINALS = {
    "opus": "ORIGINALDATE",
    "flac": "ORIGINAL DATE",
    "mp3": "Original Date",
    "m4a": "Original Date",
}


@pytest.mark.parametrize("kind", list(_MAKERS))
@pytest.mark.spec(_SPEC)
@pytest.mark.proves(_PLACEHOLDER_QUOTE)
def test_a_placeholder_original_falls_through_to_the_release_date(tmp_path: Path, kind: str) -> None:
    path = _MAKERS[kind](tmp_path, {_PLACEHOLDER_ORIGINALS[kind]: _PLACEHOLDER}, "2005-03-04")

    assert _read_year(path) == 2005


@pytest.mark.parametrize("kind", list(_MAKERS))
@pytest.mark.spec(_SPEC)
@pytest.mark.proves(_NO_YEAR_QUOTE)
def test_a_song_with_only_placeholders_has_no_year(tmp_path: Path, kind: str) -> None:
    path = _MAKERS[kind](tmp_path, {_PLACEHOLDER_ORIGINALS[kind]: _PLACEHOLDER}, _PLACEHOLDER)

    assert _read_year(path) is None


@pytest.mark.spec(_SPEC)
@pytest.mark.proves(_NO_YEAR_QUOTE)
def test_a_song_with_no_year_source_has_no_year() -> None:
    assert resolve_year({}) is None
    assert resolve_year({"original_year": '["not a year"]'}) is None


@pytest.mark.spec(_SPEC)
@pytest.mark.proves(_PLACEHOLDER_QUOTE)
def test_the_year_decision_skips_a_placeholder_original_year_for_the_original_date() -> None:
    tags = {"original_year": '["0001"]', "original_date": '["1980-02-03"]', "date": '["2010"]'}

    assert resolve_year(tags) == 1980
