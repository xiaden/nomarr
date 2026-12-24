"""A finished tag write leaves the work folder as it found it, folders included.

If every write leaves its backup's artist and album folders in .ignore/nomarr/bak, startup has to
remove them one network call at a time (5.5 minutes for about 10,000 folders).
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

import pytest

from nomarr.components.library import work_dir_comp
from nomarr.components.library.work_dir_comp import discard_backup, link_backup, work_dir
from nomarr.components.tagging.safe_write_comp import safe_write_tags
from nomarr.helpers.constants.library_layout import BACKUP_LINK_ATTEMPTS
from nomarr.helpers.dto.path_dto import LibraryPath

if TYPE_CHECKING:
    from pathlib import Path

pytestmark = pytest.mark.unit


def _song(root: Path, relative: str) -> Path:
    song = root / relative
    song.parent.mkdir(parents=True, exist_ok=True)
    song.write_bytes(b"old")
    return song


@pytest.mark.spec("20261222-220807-a-tag-write-removes-its-backup-link-and-every-work-folder-folder-it-empt")
@pytest.mark.proves("Folders that held only the write's backup link are removed with it.")
def test_a_finished_write_leaves_no_backup_folders(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from nomarr.components.tagging import safe_write_comp

    song = _song(tmp_path, "Artist/Album/1.mp3")
    monkeypatch.setattr(safe_write_comp, "_probe_audio_properties", lambda _p: object())
    monkeypatch.setattr(safe_write_comp, "_check_audio_properties", lambda *_a: False)
    library_path = LibraryPath(relative="Artist/Album/1.mp3", absolute=song, library_id="lib", status="valid")

    result = safe_write_tags(library_path, tmp_path, lambda p: p.write_bytes(b"new"), int(song.stat().st_mtime * 1000))

    assert result.success is True
    assert list(work_dir(tmp_path).iterdir()) == []


@pytest.mark.spec("20261222-220807-a-tag-write-removes-its-backup-link-and-every-work-folder-folder-it-empt")
@pytest.mark.proves("Folders that held only the write's backup link are removed with it.")
def test_pruning_stops_at_a_folder_holding_another_writes_backup(tmp_path: Path) -> None:
    first = link_backup(tmp_path, _song(tmp_path, "Artist/Album/1.mp3"))
    second = link_backup(tmp_path, _song(tmp_path, "Artist/Other/2.mp3"))

    discard_backup(tmp_path, first)

    assert not first.parent.exists()
    assert second.exists()
    assert (work_dir(tmp_path) / "bak" / "Artist").is_dir()


@pytest.mark.spec("20261222-220807-a-tag-write-removes-its-backup-link-and-every-work-folder-folder-it-empt")
@pytest.mark.proves("linking is retried a fixed number of times while the original still exists")
def test_a_link_retries_when_a_parallel_write_removes_its_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    song = _song(tmp_path, "Artist/Album/1.mp3")
    real_link = os.link
    calls: list[str] = []

    def link_after_a_parallel_prune(src: Path, dst: Path) -> None:
        calls.append(str(dst))
        if len(calls) == 1:
            dst.parent.rmdir()
        real_link(src, dst)

    monkeypatch.setattr(work_dir_comp.os, "link", link_after_a_parallel_prune)

    backup = link_backup(tmp_path, song)

    assert len(calls) == 2
    assert backup.read_bytes() == b"old"


@pytest.mark.spec("20261222-220807-a-tag-write-removes-its-backup-link-and-every-work-folder-folder-it-empt")
@pytest.mark.proves("linking is retried a fixed number of times while the original still exists")
def test_a_folder_that_keeps_vanishing_fails_after_the_set_attempts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    song = _song(tmp_path, "Artist/Album/1.mp3")
    calls: list[str] = []

    def always_pruned(_src: Path, dst: Path) -> None:
        calls.append(str(dst))
        raise FileNotFoundError(dst)

    monkeypatch.setattr(work_dir_comp.os, "link", always_pruned)

    with pytest.raises(FileNotFoundError):
        link_backup(tmp_path, song)
    assert len(calls) == BACKUP_LINK_ATTEMPTS


@pytest.mark.spec("20261222-220807-a-tag-write-removes-its-backup-link-and-every-work-folder-folder-it-empt")
@pytest.mark.proves("linking is retried a fixed number of times while the original still exists")
def test_a_missing_original_still_fails(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        link_backup(tmp_path, tmp_path / "Artist" / "Album" / "gone.mp3")
