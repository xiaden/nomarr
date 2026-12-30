"""A quick scan notices a file rewritten in place, and still skips folders it did not change.

Real filesystem plus real PostgreSQL: the library is scanned, a file is rewritten in place
with the folder's mtime put back (an editor that writes through the existing entry leaves the
folder alone), and the next quick scan must reread that file. A scan that finds nothing new
skips the folder, and so does one after Nomarr's own tag write, which stores the file's new
mtime and size together.
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

import pytest

from nomarr.components.library.folder_analysis_comp import measure_folder
from nomarr.components.library.library_scan_file_ops_comp import keep_folder_cache_after_own_writes
from nomarr.components.library.library_scan_state_comp import transition_pipeline_axis
from nomarr.components.library.library_song_state_comp import transition_song_state
from nomarr.helpers.constants.file_states import STATE_HYDRATED, STATE_NOT_HYDRATED
from nomarr.helpers.constants.pipeline_states import SCAN_IN_PROGRESS, SCAN_STATE_FIELD
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.time_helper import now_ms
from nomarr.workflows.library.scan_library_quick_wf import scan_library_quick_workflow

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from nomarr.persistence.db import Database

pytestmark = [pytest.mark.characterization, pytest.mark.requires_database]

_ALBUM = "Artist/Album"
_BASE_NS = 1_700_000_000 * 1_000_000_000


def _stamp(path: Path, seconds: int) -> None:
    os.utime(path, ns=(_BASE_NS + seconds * 1_000_000_000, _BASE_NS + seconds * 1_000_000_000))


def _write(path: Path, content: bytes, seconds: int) -> None:
    path.write_bytes(content)
    _stamp(path, seconds)


@pytest.fixture(autouse=True)
def _no_audio_decoding(monkeypatch: pytest.MonkeyPatch) -> None:
    """The files here are not decodable audio; the scan's move-detection fingerprints find none."""
    monkeypatch.setattr(
        "nomarr.workflows.library.scan_library_quick_wf.fingerprint_new_files",
        lambda entries, _db: {entry["path"]: None for entry in entries},
    )


@pytest.fixture
def library(db: Database, tmp_path: Path) -> Iterator[Library]:
    root = tmp_path / "music"
    album = root / _ALBUM
    album.mkdir(parents=True)
    _write(album / "a.flac", b"aaaa", 10)
    _write(album / "b.flac", b"bbbb", 10)
    _stamp(album, 20)
    created = db.library.create_library(Library(name="QuickScanInPlace", root_path=str(root)))
    yield created
    db.library.remove_library(created)


def _scan(db: Database, library: Library) -> dict:
    db.library.start_scan(library, scan_type="quick", started_at=now_ms().value)
    transition_pipeline_axis(db, library, SCAN_STATE_FIELD, SCAN_IN_PROGRESS)
    return scan_library_quick_workflow(db, library)


def _identity(library: Library, name: str) -> SongIdentity:
    assert library.library_uuid is not None
    return SongIdentity(
        library=LibraryIdentity(library_uuid=library.library_uuid, name=library.name, root_path=library.root_path),
        normalized_path=f"{_ALBUM}/{name}",
    )


def _hydrated(db: Database, library: Library) -> set[str]:
    identity = _identity(library, "a.flac").library
    return {c.song.normalized_path for c in db.library.list_songs_with_state(STATE_HYDRATED, library=identity)}


@pytest.mark.spec("20261224-131634-a-quick-scan-skips-a-folder-only-when-nothing-in-it-can-have-changed")
@pytest.mark.proves(
    "A quick scan may skip a folder whose modified time and audio file count are unchanged and in which no known song's file differs on disk."
)
def test_quick_scan_rereads_a_file_rewritten_in_place_then_skips_the_folder_again(
    db: Database, library: Library, tmp_path: Path
) -> None:
    album = tmp_path / "music" / _ALBUM
    first = _scan(db, library)
    assert first["files_added"] == 2
    transition_song_state(
        db, [_identity(library, "a.flac"), _identity(library, "b.flac")], STATE_NOT_HYDRATED, STATE_HYDRATED
    )
    assert _hydrated(db, library) == {f"{_ALBUM}/a.flac", f"{_ALBUM}/b.flac"}

    # Rewritten in place: new size and mtime for a.flac, the folder's own mtime put back.
    _write(album / "a.flac", b"aaaaaaaa", 30)
    _stamp(album, 20)
    second = _scan(db, library)

    assert second["folders_scanned"] == 1
    assert second["folders_skipped"] == 0
    assert second["files_updated"] == 1
    assert _hydrated(db, library) == {f"{_ALBUM}/b.flac"}, "the rewritten song is not_hydrated again"
    stored = db.library.get_song(_identity(library, "a.flac"))
    assert stored is not None
    assert (stored.modified_time, stored.file_size) == ((_BASE_NS // 1_000_000) + 30_000, 8)

    third = _scan(db, library)
    assert third["folders_scanned"] == 0
    assert third["folders_skipped"] == 1

    # Only the folder's own modified time moved, as when a file Nomarr does not know was swapped.
    _stamp(album, 60)
    fourth = _scan(db, library)
    assert fourth["folders_scanned"] == 1


@pytest.mark.spec("20261222-071505-a-folder-that-only-nomarr-s-own-tag-writes-changed-keeps-its-quick-scan-")
@pytest.mark.proves("A folder that only Nomarr's own tag writes changed keeps its quick-scan cache")
def test_quick_scan_skips_a_folder_only_nomarrs_own_tag_write_changed(
    db: Database, library: Library, tmp_path: Path
) -> None:
    album = tmp_path / "music" / _ALBUM
    _scan(db, library)

    before = measure_folder(album)
    # The writer replaces the file by rename (the folder mtime moves) and stores its new
    # mtime and size together.
    replacement = album / ".b.flac.tmp"
    _write(replacement, b"bbbbbbbbbbbb", 40)
    os.replace(replacement, album / "b.flac")
    _stamp(album, 50)
    after = measure_folder(album)
    assert db.library.set_modified_time(
        _identity(library, "b.flac"), (_BASE_NS // 1_000_000) + 40_000, file_size=12
    ).status in {"UPDATED", "UNCHANGED"}
    assert keep_folder_cache_after_own_writes(db, library, _ALBUM, before, after)

    result = _scan(db, library)

    assert result["folders_scanned"] == 0
    assert result["folders_skipped"] == 1


@pytest.mark.spec("20261230-005335-a-file-another-program-is-still-converting-is-not-a-song")
@pytest.mark.proves("a song already stored for one is removed by the next scan of its folder")
def test_a_scan_removes_a_song_stored_for_an_unfinished_conversion(
    db: Database, library: Library, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    album = tmp_path / "music" / _ALBUM
    _write(album / "a.converted.opus", b"", 10)
    _stamp(album, 20)
    with monkeypatch.context() as before_the_rule:
        for module in ("nomarr.helpers.files_helper", "nomarr.components.library.file_batch_scanner_comp"):
            before_the_rule.setattr(f"{module}.is_unfinished_conversion", lambda _name: False)
        assert _scan(db, library)["files_added"] == 3
    assert db.library.get_song(_identity(library, "a.converted.opus")) is not None

    # Nothing changed on disk: the folder is scanned again because one file less counts as music.
    result = _scan(db, library)

    assert result["files_removed"] == 1
    assert (album / "a.converted.opus").exists()
    assert db.library.get_song(_identity(library, "a.converted.opus")) is None
    assert db.library.get_song(_identity(library, "a.flac")) is not None


@pytest.mark.spec("20261230-005335-an-empty-audio-file-is-on-the-re-acquire-list-from-the-moment-a-scan-see")
@pytest.mark.proves(
    "It is on the re-acquire list as soon as a scan has stored it, without waiting for reading or analysis"
)
def test_an_empty_file_is_on_the_re_acquire_list_after_the_scan_until_it_is_replaced(
    db: Database, library: Library, tmp_path: Path
) -> None:
    album = tmp_path / "music" / _ALBUM
    _write(album / "b.flac", b"", 10)
    empty = _identity(library, "b.flac")

    _scan(db, library)

    def listed(**kwargs: str) -> list[tuple[str, str]]:
        rows = db.library.list_reacquire(limit_albums=10, **kwargs)
        return [(row.song.normalized_path, row.reason) for row in rows]

    assert listed() == listed(reason="empty file") == [(empty.normalized_path, "empty file")]
    # Sending its album to be fetched again takes it along.
    assert db.lidarr.line_up_albums([(empty.library.library_uuid, empty.normalized_path)]).songs == 1
    assert db.library.dismiss_reacquire(empty) == [], "there is nothing to keep, so it cannot be dismissed"
    assert listed() == [(empty.normalized_path, "empty file")]

    _write(album / "b.flac", b"music", 30)
    _scan(db, library)
    assert listed() == []
