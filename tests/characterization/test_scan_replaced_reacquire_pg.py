"""A scan notices that a song flagged for re-acquiring got a new file.

Real filesystem plus real PostgreSQL: a flagged song's file is rewritten in place, with other audio
or with the same audio and other tags, and both kinds of scan must tell the two apart. Only the
fingerprint is stubbed (the files are not decodable audio): the first letter of a file stands for
its audio, the rest for its tags.
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

import pytest

from nomarr.components.library.library_scan_state_comp import transition_pipeline_axis
from nomarr.components.library.library_song_state_comp import transition_song_state
from nomarr.helpers.constants.file_states import (
    STATE_HYDRATED,
    STATE_NOT_HYDRATED,
    STATE_NOT_PROCESSED,
    STATE_PROCESSED,
    STATE_SCANNED,
)
from nomarr.helpers.constants.pipeline_states import SCAN_IN_PROGRESS, SCAN_STATE_FIELD
from nomarr.helpers.constants.seasons import MARK_CONFIRMED
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.time_helper import now_ms
from nomarr.workflows.library.scan_library_full_wf import scan_library_full_workflow
from nomarr.workflows.library.scan_library_quick_wf import scan_library_quick_workflow

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from pathlib import Path

    from nomarr.persistence.db import Database

pytestmark = [pytest.mark.characterization, pytest.mark.requires_database]

_ALBUM = "Artist/Album"
_FLAG = ("mp3 128k 44.1kHz", "mp3 under 224k")


@pytest.fixture(autouse=True)
def fingerprinted(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The names of the files that were fingerprinted, in order."""
    seen: list[str] = []

    def compute(library_path) -> tuple[str, float | None]:
        seen.append(library_path.absolute.name)
        return f"audio-{library_path.absolute.read_bytes()[:1].decode()}", 180.0

    monkeypatch.setattr(
        "nomarr.components.library.move_detection_comp.compute_chromaprint_and_duration_for_file", compute
    )
    return seen


@pytest.fixture
def library(db: Database, tmp_path: Path) -> Iterator[Library]:
    album = tmp_path / "music" / _ALBUM
    album.mkdir(parents=True)
    for name in ("replaced.opus", "retagged.opus", "plain.opus"):
        (album / name).write_bytes(b"A tags")
    created = db.library.create_library(Library(name="ReacquireReplaced", root_path=str(tmp_path / "music")))
    yield created
    db.library.remove_library(created)


@pytest.fixture(params=[scan_library_quick_workflow, scan_library_full_workflow], ids=["quick", "full"])
def scan(request: pytest.FixtureRequest, db: Database, library: Library) -> Callable[[], dict]:
    def run() -> dict:
        db.library.start_scan(library, scan_type="quick", started_at=now_ms().value)
        transition_pipeline_axis(db, library, SCAN_STATE_FIELD, SCAN_IN_PROGRESS)
        return request.param(db, library)

    return run


def _song(library: Library, name: str) -> SongIdentity:
    assert library.library_uuid is not None
    return SongIdentity(
        library=LibraryIdentity(library_uuid=library.library_uuid, name=library.name, root_path=library.root_path),
        normalized_path=f"{_ALBUM}/{name}",
    )


def _rewrite(library: Library, name: str, content: bytes) -> None:
    path = f"{library.root_path}/{_ALBUM}/{name}"
    before = os.stat(path).st_mtime_ns
    with open(path, "wb") as file:
        file.write(content)
    os.utime(path, ns=(before + 60_000_000_000, before + 60_000_000_000))


def _with(db: Database, state: str) -> set[str]:
    return {c.identity.normalized_path for c in db.library.list_songs_with_state(state)}


@pytest.mark.spec("20261221-061020-rescanning-a-library-never-resets-the-processing-state-of-songs-it-alrea")
@pytest.mark.proves(
    "A changed file whose song is flagged for re-acquiring is fingerprinted, and when the audio is another one the song is imported and analysed again."
)
def test_a_flagged_song_with_new_audio_is_reimported_and_a_retagged_one_keeps_its_flag(
    db: Database, library: Library, scan: Callable[[], dict], fingerprinted: list[str]
) -> None:
    scan()
    replaced, retagged, plain = (_song(library, f"{n}.opus") for n in ("replaced", "retagged", "plain"))
    for song in (replaced, retagged):
        db.library.set_conversion(song, source=_FLAG[0], reacquire=_FLAG[1])
        db.seasonal.set_marks([song], season="christmas", status=MARK_CONFIRMED, source="user")
    transition_song_state(db, [replaced, retagged], STATE_NOT_PROCESSED, STATE_PROCESSED)
    fingerprinted.clear()

    _rewrite(library, "replaced.opus", b"B tags of the new file")
    _rewrite(library, "retagged.opus", b"A other tags")
    _rewrite(library, "plain.opus", b"C a song that was never flagged")
    result = scan()

    # Spec: new audio ends the flag and the old source record; the same audio keeps both.
    assert db.library.get_conversion(replaced) == (None, None)
    assert db.library.get_conversion(retagged) == _FLAG
    # Spec: the replaced song is analysed again like a new one, and its row describes the new file.
    assert _with(db, STATE_PROCESSED) == {retagged.normalized_path}
    assert replaced.normalized_path in _with(db, STATE_NOT_HYDRATED)
    assert replaced.normalized_path in _with(db, STATE_SCANNED)
    row = db.library.get_song(replaced)
    assert row is not None
    assert (row.chromaprint, row.file_size) == ("audio-B", 22)
    # Spec: what the user decided about the song's season stays with it.
    assert db.seasonal.list_confirmed() == {replaced: "christmas", retagged: "christmas"}
    # Spec: only flagged songs cost a decode; any other changed file is only re-read for tags.
    assert sorted(fingerprinted) == ["replaced.opus", "retagged.opus"]
    unflagged = db.library.get_song(plain)
    assert unflagged is not None and unflagged.chromaprint == "audio-A"
    assert result["files_updated"] == 3

    # Spec: the next scan finds nothing left to do.
    fingerprinted.clear()
    assert scan()["files_updated"] == 0
    assert fingerprinted == []


@pytest.mark.spec("20261221-061020-rescanning-a-library-never-resets-the-processing-state-of-songs-it-alrea")
@pytest.mark.proves("When that fingerprint cannot be made, the song and its flag stay as they are.")
def test_a_file_that_cannot_be_fingerprinted_keeps_its_flag(
    db: Database, library: Library, scan: Callable[[], dict], monkeypatch: pytest.MonkeyPatch
) -> None:
    scan()
    song = _song(library, "replaced.opus")
    db.library.set_conversion(song, source=_FLAG[0], reacquire=_FLAG[1])

    def unreadable(_path) -> tuple[str, float | None]:
        raise RuntimeError("cannot decode")

    monkeypatch.setattr(
        "nomarr.components.library.move_detection_comp.compute_chromaprint_and_duration_for_file", unreadable
    )
    _rewrite(library, "replaced.opus", b"B half written")
    scan()
    assert db.library.get_conversion(song) == _FLAG
    # The size and time stay as they were, so the next scan looks at the file again, whatever it finds.
    row = db.library.get_song(song)
    assert row is not None and (row.chromaprint, row.file_size) == ("audio-A", 6)
    assert scan()["files_updated"] == 1

    monkeypatch.setattr(
        "nomarr.components.library.move_detection_comp.compute_chromaprint_and_duration_for_file",
        lambda path: (f"audio-{path.absolute.read_bytes()[:1].decode()}", 180.0),
    )
    scan()
    assert db.library.get_conversion(song) == (None, None)
    row = db.library.get_song(song)
    assert row is not None and (row.chromaprint, row.file_size) == ("audio-B", 14)


@pytest.mark.spec("20261221-061056-library-move-detection-uses-stored-audio-fingerprints-and-never-deletes-")
@pytest.mark.proves("the record moves to the new path and keeps everything Nomarr knows")
def test_a_moved_file_keeps_its_record_whole(db: Database, library: Library, scan: Callable[[], dict]) -> None:
    scan()
    old, new = _song(library, "retagged.opus"), _song(library, "renamed.opus")
    transition_song_state(db, [old], STATE_NOT_HYDRATED, STATE_HYDRATED)
    transition_song_state(db, [old], STATE_NOT_PROCESSED, STATE_PROCESSED)
    db.library.set_conversion(old, source=_FLAG[0], reacquire=_FLAG[1])
    db.seasonal.set_marks([old], season="christmas", status=MARK_CONFIRMED, source="user")
    before = db.library.get_song(old)
    assert before is not None

    folder = f"{library.root_path}/{_ALBUM}"
    os.rename(f"{folder}/retagged.opus", f"{folder}/renamed.opus")
    assert scan()["files_moved"] == 1

    after = db.library.get_song(new)
    assert after is not None and db.library.get_song(old) is None
    assert (after.chromaprint, after.created_at, after.duration_seconds) == (
        before.chromaprint,
        before.created_at,
        before.duration_seconds,
    )
    assert _with(db, STATE_HYDRATED) == _with(db, STATE_PROCESSED) == {new.normalized_path}
    assert db.library.get_conversion(new) == _FLAG
    assert db.seasonal.list_confirmed() == {new: "christmas"}
