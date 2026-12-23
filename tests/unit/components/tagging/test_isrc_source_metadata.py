"""A file's ISRC is source metadata: read into the default namespace, never written as a ``nom:`` tag.

ISRC is the file's own field, not a Nomarr tag.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import mutagen
import pytest
from mutagen.flac import FLAC
from mutagen.id3 import ID3, TSRC, TXXX
from mutagen.mp4 import MP4, MP4FreeForm
from mutagen.oggopus import OggOpus

from nomarr.components.library.metadata_extraction_comp import extract_metadata
from nomarr.components.metadata.entity_seeding_comp import extract_entity_tag_mapping
from nomarr.components.tagging.tagging_writer_comp import TagWriter
from nomarr.helpers.dto.path_dto import LibraryPath

pytestmark = [pytest.mark.unit]

_FIXTURE_DIR = Path(__file__).resolve().parents[4] / "tests/fixtures/library/good/AllFormats/SameTrack"
_ISRC = "GBAAA0000001"


def _lib_path(path: Path) -> LibraryPath:
    return LibraryPath(relative=path.name, absolute=path, library_id=1, status="valid")


def _mp3(tmp_path: Path) -> Path:
    path = tmp_path / "song.mp3"
    path.write_bytes((b"\xff\xfb\x90\x64" + b"\x00" * 413) * 20)
    id3 = ID3()
    id3.add(TSRC(encoding=3, text=[_ISRC]))
    id3.add(TXXX(encoding=3, desc="nom:isrc", text=["OLD-NOM-ISRC"]))
    id3.add(TXXX(encoding=3, desc="nom:mood-strict", text=["happy"]))
    id3.save(str(path))
    return path


def _m4a(tmp_path: Path) -> Path:
    path = tmp_path / "song.m4a"
    shutil.copy2(_FIXTURE_DIR / "cooltrack.m4a", path)
    mp4 = MP4(str(path))
    if mp4.tags is None:
        mp4.add_tags()
    assert mp4.tags is not None
    mp4.tags["----:com.apple.iTunes:ISRC"] = [MP4FreeForm(_ISRC.encode())]
    mp4.tags["----:com.apple.iTunes:nom:isrc"] = [MP4FreeForm(b"OLD-NOM-ISRC")]
    mp4.tags["----:com.apple.iTunes:nom:mood-strict"] = [MP4FreeForm(b"happy")]
    mp4.save()
    return path


def _flac(tmp_path: Path) -> Path:
    path = tmp_path / "song.flac"
    shutil.copy2(_FIXTURE_DIR / "cooltrack.flac", path)
    flac = FLAC(str(path))
    if flac.tags is None:
        flac.add_tags()
    assert flac.tags is not None
    flac.tags["ISRC"] = [_ISRC]
    flac.tags["NOM_ISRC"] = ["OLD-NOM-ISRC"]
    flac.tags["NOM_MOOD-STRICT"] = ["happy"]
    flac.save()
    return path


def _opus(tmp_path: Path) -> Path:
    path = tmp_path / "song.opus"
    shutil.copy2(_FIXTURE_DIR / "cooltrack.opus", path)
    opus = OggOpus(str(path))
    assert opus.tags is not None
    opus.tags["ISRC"] = [_ISRC]
    opus.tags["NOM_ISRC"] = ["OLD-NOM-ISRC"]
    opus.tags["NOM_MOOD-STRICT"] = ["happy"]
    opus.save()
    return path


_MAKERS = [
    pytest.param(_mp3, id="mp3"),
    pytest.param(_m4a, id="m4a"),
    pytest.param(_flac, id="flac"),
    pytest.param(_opus, id="opus"),
]


def _keys(path: Path) -> set[str]:
    audio = mutagen.File(str(path))
    assert audio is not None
    assert audio.tags is not None
    return {str(k) for k in audio.tags}


@pytest.mark.spec("20261221-073412-a-song-s-isrc-is-read-from-every-container-into-one-canonical-isrc-tag")
@pytest.mark.parametrize("make", _MAKERS)
def test_a_files_isrc_hydrates_as_the_isrc_tag_and_its_nom_tags_are_not_read(make, tmp_path: Path) -> None:
    metadata = extract_metadata(_lib_path(make(tmp_path)))

    assert metadata["isrc"] == _ISRC
    assert "nom_tags" not in metadata
    assert extract_entity_tag_mapping(metadata)["isrc"] == [_ISRC]


@pytest.mark.spec("20261221-073412-a-song-s-isrc-is-read-from-every-container-into-one-canonical-isrc-tag")
@pytest.mark.spec("20261222-044505-hydration-takes-only-source-metadata-from-a-file-s-nomarr-namespace-and-")
@pytest.mark.parametrize("make", _MAKERS)
def test_a_nom_write_clears_old_nom_isrc_and_never_touches_the_standard_isrc_field(make, tmp_path: Path) -> None:
    path = make(tmp_path)

    TagWriter().write(_lib_path(path), None)

    assert not any("nom" in key.lower() and "isrc" in key.lower() for key in _keys(path))
    assert not any("mood-strict" in key.lower() for key in _keys(path))
    assert extract_metadata(_lib_path(path))["isrc"] == _ISRC


@pytest.mark.spec("20261221-061057-canonical-hydrated-tags-provide-deterministic-metadata-inputs")
def test_a_files_record_label_reaches_the_entity_tags(tmp_path: Path) -> None:
    """The label a file carries must come out of extraction, so the song is stored with it."""
    path = tmp_path / "labelled.flac"
    shutil.copy2(_FIXTURE_DIR / "cooltrack.flac", path)
    flac = FLAC(str(path))
    if flac.tags is None:
        flac.add_tags()
    assert flac.tags is not None
    flac.tags["LABEL"] = ["Warp"]
    flac.save()

    assert extract_entity_tag_mapping(extract_metadata(_lib_path(path)))["label"] == ["Warp"]
