"""Nomarr keeps its temp files in one spot, <root>/.ignore/nomarr, and empties it at startup.

Nomarr writes its work files to one place, .ignore/nomarr/, and cleans its old waste at startup.
Other programs also use .ignore, and not all of them as a temp folder.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from nomarr.components.library.work_dir_comp import (
    backup_path_for,
    clear_work_dir,
    link_backup,
    temp_path_for,
    work_dir,
)
from nomarr.components.tagging.safe_write_comp import safe_write_tags
from nomarr.helpers.dto.path_dto import LibraryPath

if TYPE_CHECKING:
    from pathlib import Path

pytestmark = pytest.mark.unit


@pytest.mark.spec("20261222-073438-every-temp-file-nomarr-makes-in-a-library-goes-in-root-ignore-nomarr-whi")
@pytest.mark.proves("Temporary copies, backups and conversion files are made in <root>/.ignore/nomarr")
def test_temp_files_and_backups_are_made_in_the_work_folder(tmp_path: Path) -> None:
    song = tmp_path / "Artist" / "Album" / "1 - Song.m4a"
    song.parent.mkdir(parents=True)
    song.write_bytes(b"x")

    temp = temp_path_for(tmp_path, song, ".nomarr-tmp")
    backup = backup_path_for(tmp_path)

    assert temp.parent == work_dir(tmp_path) == tmp_path / ".ignore" / "nomarr"
    assert backup.parent == work_dir(tmp_path) / "bak"
    assert backup.name.endswith(".nomarr-bak")


@pytest.mark.spec("20261222-073438-every-temp-file-nomarr-makes-in-a-library-goes-in-root-ignore-nomarr-whi")
@pytest.mark.proves("Nomarr empties the folder except a backup whose original file is missing, which is the only copy")
def test_startup_empties_the_work_folder_but_keeps_an_only_copy(tmp_path: Path) -> None:
    kept_song = tmp_path / "A" / "kept.m4a"
    kept_song.parent.mkdir()
    kept_song.write_bytes(b"x")
    gone_song = tmp_path / "A" / "gone.m4a"
    gone_song.write_bytes(b"the song")
    stale_backup = link_backup(tmp_path, kept_song)
    only_copy = link_backup(tmp_path, gone_song)
    for link, original in ((stale_backup, b"A/kept.m4a"), (only_copy, b"A/gone.m4a")):
        link.with_suffix(".nomarr-bak-note").write_bytes(original)  # as left by a write that never finished
    gone_song.unlink()
    (work_dir(tmp_path) / "abc_Song.opus").write_bytes(b"temp copy")
    (work_dir(tmp_path) / ".hardlink_test_1").write_bytes(b"")
    other_program = tmp_path / ".ignore" / "someone-else" / "notes.txt"
    other_program.parent.mkdir()
    other_program.write_text("not ours")

    result = clear_work_dir(tmp_path)

    assert result.kept_backups == [str(only_copy)]
    left = sorted(p for p in work_dir(tmp_path).rglob("*") if p.is_file())
    assert left == sorted([only_copy, only_copy.with_suffix(".nomarr-bak-note")])
    assert not stale_backup.exists()
    assert not gone_song.exists() and only_copy.read_bytes() == b"the song"
    assert other_program.read_text() == "not ours"
    assert kept_song.read_bytes() == b"x"


@pytest.mark.parametrize("hardlinks", [True, False], ids=["hardlink", "fallback"])
@pytest.mark.spec("20261222-073438-every-temp-file-nomarr-makes-in-a-library-goes-in-root-ignore-nomarr-whi")
@pytest.mark.proves("Temporary copies, backups and conversion files are made in <root>/.ignore/nomarr")
def test_a_tag_write_leaves_nothing_in_the_song_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, hardlinks: bool
) -> None:
    from nomarr.components.tagging import safe_write_comp

    album = tmp_path / "Artist" / "Album"
    album.mkdir(parents=True)
    song = album / "1.mp3"
    song.write_bytes(b"old")
    monkeypatch.setattr(safe_write_comp, "_probe_audio_properties", lambda _p: object())
    monkeypatch.setattr(safe_write_comp, "_check_audio_properties", lambda *_a: False)
    if not hardlinks:
        monkeypatch.setattr(safe_write_comp, "_supports_hardlinks", lambda *_a, **_k: False)
    library_path = LibraryPath(relative="Artist/Album/1.mp3", absolute=song, library_id="lib", status="valid")

    result = safe_write_tags(
        library_path, tmp_path, lambda p: p.write_bytes(b"new"), int(song.stat().st_mtime * 1000), song.stat().st_size
    )

    assert result.success is True
    assert song.read_bytes() == b"new"
    assert sorted(p.name for p in album.iterdir()) == ["1.mp3"]
    assert [p for p in work_dir(tmp_path).rglob("*") if p.is_file()] == []
