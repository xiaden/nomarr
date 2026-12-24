"""Removing other containers' fields from a file's tags.

Proves, on files ffmpeg encodes here: an Opus file carrying an M4A's brand fields, iTunes gapless and
Sound Check data and ``language=und`` loses exactly those, keeping its real tags; a dry run reports
them without touching the file; an MP3 loses ffmpeg's ``TXXX`` copies but keeps iTunes' own ``COMM``
gapless frame; an M4A keeps its own fields; and a clean file is not rewritten.

Files converted from M4A originals can carry their major_brand and iTunSMPB tags.
"""

from __future__ import annotations

import shutil
import subprocess
from typing import TYPE_CHECKING, Any

import pytest
from mutagen.id3 import COMM, ID3, TIT2, TXXX
from mutagen.mp4 import MP4, MP4FreeForm
from mutagen.oggopus import OggOpus

from nomarr.components.conversion.container_tags_comp import clean_file, is_container_tag

if TYPE_CHECKING:
    from pathlib import Path

pytestmark = [
    pytest.mark.unit,
    pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs the ffmpeg CLI"),
]

_NOISE = "anoisesrc=color=pink:amplitude=0.3:duration=3:sample_rate=48000"


def _ffmpeg(*args: str) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


def _opus_with_m4a_leftovers(tmp_path: Path) -> Path:
    path = tmp_path / "song.opus"
    _ffmpeg("-f", "lavfi", "-i", _NOISE, "-c:a", "libopus", "-b:a", "64k", str(path))
    opus = OggOpus(str(path))
    tags: Any = opus.tags
    tags["title"] = ["Crazy Cat"]
    tags["major_brand"] = ["mp42"]
    tags["compatible_brands"] = ["mp42isom"]
    tags["iTunSMPB"] = [" 00000000 00000640 000003C0"]
    tags["iTunNORM"] = [" 00000000 00000000"]
    tags["language"] = ["und"]
    opus.save()
    return path


@pytest.mark.spec("20261221-061019-container-metadata-cleanup-removes-only-known-foreign-container-fields")
@pytest.mark.proves("known MP4/iTunes fields copied into non-MP4 formats and an undetermined language marker")
def test_the_container_fields_and_only_those_count() -> None:
    assert is_container_tag("major_brand")
    assert is_container_tag("iTunSMPB")
    assert is_container_tag("LANGUAGE", ["und"])
    assert not is_container_tag("language", ["eng"])
    assert not is_container_tag("title")
    assert not is_container_tag("encoder")


@pytest.mark.spec("20261221-061019-container-metadata-cleanup-removes-only-known-foreign-container-fields")
@pytest.mark.proves("known MP4/iTunes fields copied into non-MP4 formats and an undetermined language marker")
def test_an_opus_files_m4a_leftovers_are_removed_and_its_tags_kept(tmp_path: Path) -> None:
    path = _opus_with_m4a_leftovers(tmp_path)

    result = clean_file(path)

    assert result.saved
    assert {name.lower() for name in result.removed} == {
        "major_brand",
        "compatible_brands",
        "itunsmpb",
        "itunnorm",
        "language",
    }
    tags: Any = OggOpus(str(path)).tags
    assert tags["title"] == ["Crazy Cat"]
    assert {key.lower() for key, _ in tags} & {
        "major_brand",
        "compatible_brands",
        "itunsmpb",
        "itunnorm",
        "language",
    } == set()


@pytest.mark.spec("20261221-061019-container-metadata-cleanup-removes-only-known-foreign-container-fields")
@pytest.mark.proves(
    "A tag whose right name already holds a different value keeps its old name, so that no value is lost."
)
def test_musicbrainz_tags_with_mp4_names_get_their_vorbis_names_and_no_value_is_lost(tmp_path: Path) -> None:
    path = tmp_path / "song.opus"
    _ffmpeg("-f", "lavfi", "-i", _NOISE, "-c:a", "libopus", "-b:a", "64k", str(path))
    opus = OggOpus(str(path))
    tags: Any = opus.tags
    tags["MusicBrainz Album Id"] = ["album-1"]
    tags["musicbrainz artist id"] = ["artist-1", "artist-2"]
    tags["MusicBrainz Album Type"] = ["album"]
    tags["original year"] = ["2012"]
    tags["ORIGINALYEAR"] = ["2012"]  # the same value under both names: one is enough
    tags["original date"] = ["2012-10-09"]
    tags["ORIGINALDATE"] = ["2013"]  # another value: both stay
    opus.save()

    result = clean_file(path)

    assert result.saved
    assert result.removed == ()
    after: Any = OggOpus(str(path)).tags
    kept = {key.lower(): after[key] for key in after.keys() if key.lower() != "encoder"}  # noqa: SIM118
    assert kept == {
        "musicbrainz_albumid": ["album-1"],
        "musicbrainz_artistid": ["artist-1", "artist-2"],
        "releasetype": ["album"],
        "originalyear": ["2012"],
        "original date": ["2012-10-09"],
        "originaldate": ["2013"],
    }
    assert not clean_file(path).dirty  # nothing left to do, so a second run does not write


@pytest.mark.spec("20261221-061019-container-metadata-cleanup-removes-only-known-foreign-container-fields")
@pytest.mark.proves("A dry run reports the fields that would be removed or renamed without writing")
def test_a_dry_run_reports_without_writing(tmp_path: Path) -> None:
    path = _opus_with_m4a_leftovers(tmp_path)
    before = path.read_bytes()

    result = clean_file(path, dry_run=True)

    assert not result.saved
    assert "major_brand" in result.removed
    assert path.read_bytes() == before


@pytest.mark.spec("20261221-061019-container-metadata-cleanup-removes-only-known-foreign-container-fields")
@pytest.mark.proves(
    "remove only recognized container or encoding metadata that is inappropriate for the file's current container"
)
def test_an_mp3_keeps_itunes_own_gapless_frame_but_loses_ffmpegs_copies(tmp_path: Path) -> None:
    path = tmp_path / "song.mp3"
    _ffmpeg("-f", "lavfi", "-i", _NOISE, "-c:a", "libmp3lame", "-b:a", "128k", str(path))
    id3 = ID3()
    id3.add(TIT2(encoding=3, text=["Song"]))
    id3.add(TXXX(encoding=3, desc="major_brand", text=["M4A "]))
    id3.add(TXXX(encoding=3, desc="iTunSMPB", text=[" 00000000"]))
    id3.add(COMM(encoding=3, lang="eng", desc="iTunSMPB", text=[" 00000000 00000210"]))
    id3.save(str(path))

    result = clean_file(path)

    assert result.saved
    assert set(result.removed) == {"major_brand", "iTunSMPB"}
    after = ID3(str(path))
    assert [str(frame) for frame in after.getall("TIT2")] == ["Song"]
    assert after.getall("TXXX") == []
    assert [frame.desc for frame in after.getall("COMM")] == ["iTunSMPB"]


@pytest.mark.spec("20261221-061019-container-metadata-cleanup-removes-only-known-foreign-container-fields")
@pytest.mark.proves("native MP4 container metadata untouched")
def test_an_m4a_keeps_its_own_fields(tmp_path: Path) -> None:
    path = tmp_path / "song.m4a"
    _ffmpeg("-f", "lavfi", "-i", _NOISE, "-c:a", "aac", "-b:a", "128k", str(path))
    mp4 = MP4(str(path))
    if mp4.tags is None:
        mp4.add_tags()
    mp4_tags: Any = mp4.tags
    mp4_tags["----:com.apple.iTunes:iTunSMPB"] = [MP4FreeForm(b" 00000000")]
    mp4.save()
    before = path.read_bytes()

    result = clean_file(path)

    assert result.removed == ()
    assert not result.saved
    assert path.read_bytes() == before


@pytest.mark.spec("20261221-061019-container-metadata-cleanup-removes-only-known-foreign-container-fields")
@pytest.mark.proves("It must leave unrelated tags and native MP4 container metadata untouched")
def test_a_clean_file_is_not_rewritten(tmp_path: Path) -> None:
    path = tmp_path / "clean.opus"
    _ffmpeg("-f", "lavfi", "-i", _NOISE, "-c:a", "libopus", "-b:a", "64k", "-metadata", "title=Fine", str(path))
    before = path.read_bytes()

    result = clean_file(path)

    assert result.removed == ()
    assert path.read_bytes() == before
