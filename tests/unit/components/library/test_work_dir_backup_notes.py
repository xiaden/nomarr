"""A tag write makes and removes no folders; its backup link lies flat in bak/ beside a note.

Lidarr watches the library's folders recursively and stops watching the whole library when a
folder disappears while it is being added to its watch, so the work folder's folders must not
come and go with each write.
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

import pytest

from nomarr.components.library.work_dir_comp import (
    clear_work_dir,
    discard_backup,
    ensure_work_dir,
    link_backup,
    work_dir,
)
from nomarr.components.tagging.safe_write_comp import SafeWriteResult, safe_write_tags
from nomarr.helpers.dto.path_dto import LibraryPath

if TYPE_CHECKING:
    from pathlib import Path

pytestmark = pytest.mark.unit

_SPEC = "20261222-220807-a-tag-write-removes-its-backup-link-and-every-work-folder-folder-it-empt"


def _song(root: Path, relative: str) -> Path:
    song = root / relative
    song.parent.mkdir(parents=True, exist_ok=True)
    song.write_bytes(b"old")
    return song


def _bak(root: Path) -> Path:
    return work_dir(root) / "bak"


def _note_of(link: Path) -> Path:
    return link.with_name(link.name.removesuffix(".nomarr-bak") + ".nomarr-bak-note")


def _write(root: Path, song: Path, relative: str) -> SafeWriteResult:
    library_path = LibraryPath(relative=relative, absolute=song, library_id="lib", status="valid")
    return safe_write_tags(
        library_path, root, lambda p: p.write_bytes(b"new"), int(song.stat().st_mtime * 1000), song.stat().st_size
    )


@pytest.fixture
def audio_checks_off(monkeypatch: pytest.MonkeyPatch) -> None:
    from nomarr.components.tagging import safe_write_comp

    monkeypatch.setattr(safe_write_comp, "_probe_audio_properties", lambda _p: object())
    monkeypatch.setattr(safe_write_comp, "_check_audio_properties", lambda *_a: False)


@pytest.mark.spec(_SPEC)
@pytest.mark.proves("so a tag write makes and removes no folders")
@pytest.mark.usefixtures("audio_checks_off")
def test_a_write_makes_and_removes_no_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    song = _song(tmp_path, "Artist/Album/1.mp3")
    ensure_work_dir(tmp_path)
    _bak(tmp_path).mkdir()
    made: list[str] = []
    removed: list[str] = []
    real_mkdir, real_rmdir = os.mkdir, os.rmdir
    monkeypatch.setattr(os, "mkdir", lambda path, *a, **k: (made.append(str(path)), real_mkdir(path, *a, **k))[1])
    monkeypatch.setattr(os, "rmdir", lambda path, *a, **k: (removed.append(str(path)), real_rmdir(path, *a, **k))[1])

    result = _write(tmp_path, song, "Artist/Album/1.mp3")

    assert result.success is True
    assert made == []
    assert removed == []
    assert list(_bak(tmp_path).iterdir()) == []


@pytest.mark.spec("20261225-230750-backup-links-of-tag-writes-lie-flat-in-one-folder-each-with-a-note-of-it")
@pytest.mark.proves("Backup links lie side by side in one folder that stays")
def test_backup_links_lie_flat_in_one_folder_that_stays(tmp_path: Path) -> None:
    first = link_backup(tmp_path, _song(tmp_path, "Artist/Album/1.mp3"))
    second = link_backup(tmp_path, _song(tmp_path, "Artist/Other/2.mp3"))

    discard_backup(first)

    assert first.parent == second.parent == _bak(tmp_path)
    assert first.name.endswith(".nomarr-bak") and first.name != second.name
    assert second.read_bytes() == b"old"
    assert _bak(tmp_path).is_dir()


@pytest.mark.spec("20261225-230750-backup-links-of-tag-writes-lie-flat-in-one-folder-each-with-a-note-of-it")
@pytest.mark.proves("with the library path of its original, written before the link and removed after it")
def test_the_note_is_there_as_long_as_the_link_is(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    song = _song(tmp_path, "Artist/Album/1.mp3")
    at_link: list[bytes] = []
    note_at_unlink: list[bool] = []
    real_link, real_unlink = os.link, type(tmp_path).unlink

    def link_and_look(src: Path, dst: Path) -> None:
        at_link.append(_note_of(dst).read_bytes())
        real_link(src, dst)

    def unlink_and_look(path: Path, missing_ok: bool = False) -> None:
        if path.name.endswith(".nomarr-bak"):
            note_at_unlink.append(_note_of(path).exists())
        real_unlink(path, missing_ok=missing_ok)

    monkeypatch.setattr(os, "link", link_and_look)
    monkeypatch.setattr(type(tmp_path), "unlink", unlink_and_look)

    backup = link_backup(tmp_path, song)
    assert at_link == [b"Artist/Album/1.mp3"]
    assert _note_of(backup).exists()

    discard_backup(backup)
    assert note_at_unlink == [True]
    assert list(_bak(tmp_path).iterdir()) == []


@pytest.mark.spec("20261225-230750-backup-links-of-tag-writes-lie-flat-in-one-folder-each-with-a-note-of-it")
@pytest.mark.proves("with the library path of its original, written before the link and removed after it")
def test_a_failed_link_removes_its_note(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        link_backup(tmp_path, tmp_path / "Artist" / "gone.mp3")

    assert list(_bak(tmp_path).iterdir()) == []


@pytest.mark.spec("20261225-230750-backup-links-of-tag-writes-lie-flat-in-one-folder-each-with-a-note-of-it")
@pytest.mark.proves("so that startup can tell whether the original still exists")
def test_startup_removes_a_link_and_its_note_when_the_original_exists(tmp_path: Path) -> None:
    link = link_backup(tmp_path, _song(tmp_path, "Artist/Album/1.mp3"))

    result = clear_work_dir(tmp_path)

    assert result.kept_backups == []
    assert not link.exists() and not _note_of(link).exists()
    assert _bak(tmp_path).is_dir()


@pytest.mark.spec("20261225-230750-backup-links-of-tag-writes-lie-flat-in-one-folder-each-with-a-note-of-it")
@pytest.mark.proves("so that startup can tell whether the original still exists")
def test_startup_keeps_a_link_whose_note_is_empty(tmp_path: Path) -> None:
    # A power cut can leave the note's file without its content: that says nothing about the original.
    link = link_backup(tmp_path, _song(tmp_path, "A/1.mp3"))
    _note_of(link).write_bytes(b"")

    assert clear_work_dir(tmp_path).kept_backups == [str(link)]
    assert link.exists()


@pytest.mark.spec("20261225-230750-backup-links-of-tag-writes-lie-flat-in-one-folder-each-with-a-note-of-it")
@pytest.mark.proves("so that startup can tell whether the original still exists")
def test_startup_keeps_both_when_the_original_is_missing_and_names_it(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    song = _song(tmp_path, "Artist/Album/1.mp3")
    link = link_backup(tmp_path, song)
    song.unlink()

    result = clear_work_dir(tmp_path)

    assert result.kept_backups == [str(link)]
    assert link.read_bytes() == b"old" and _note_of(link).exists()
    assert str(song) in caplog.text


@pytest.mark.spec("20261225-230750-backup-links-of-tag-writes-lie-flat-in-one-folder-each-with-a-note-of-it")
@pytest.mark.proves("so that startup can tell whether the original still exists")
def test_a_path_that_is_not_valid_utf8_round_trips_through_the_note(tmp_path: Path) -> None:
    song = _song(tmp_path, os.fsdecode(b"Art\xffist") + "/1.mp3")
    link = link_backup(tmp_path, song)
    assert _note_of(link).read_bytes() == b"Art\xffist/1.mp3"

    assert clear_work_dir(tmp_path).kept_backups == []
    assert not link.exists()


@pytest.mark.spec("20261225-230750-backup-links-of-tag-writes-lie-flat-in-one-folder-each-with-a-note-of-it")
@pytest.mark.proves("written before the link and removed after it")
def test_startup_removes_a_note_without_a_link(tmp_path: Path) -> None:
    link = link_backup(tmp_path, _song(tmp_path, "A/1.mp3"))
    link.unlink()

    result = clear_work_dir(tmp_path)

    assert result.kept_backups == []
    assert list(_bak(tmp_path).iterdir()) == []


@pytest.mark.spec("20261225-230750-backup-links-of-tag-writes-lie-flat-in-one-folder-each-with-a-note-of-it")
@pytest.mark.proves("A link without a note is kept.")
def test_startup_keeps_a_link_without_a_note_and_reports_it(tmp_path: Path) -> None:
    old_layout = _bak(tmp_path) / "Artist" / "Album" / "1.mp3.cafe.nomarr-bak"
    old_layout.parent.mkdir(parents=True)
    old_layout.write_bytes(b"old")
    flat = _bak(tmp_path) / "abc.nomarr-bak"
    flat.write_bytes(b"old")

    result = clear_work_dir(tmp_path)

    assert sorted(result.kept_backups) == sorted([str(old_layout), str(flat)])
    assert old_layout.exists() and flat.exists()
