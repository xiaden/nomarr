"""Discovery lists each directory once and reports what each audio file looks like on disk."""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

import pytest

from nomarr.components.library import folder_analysis_comp as comp
from nomarr.components.library.folder_analysis_comp import discover_library_folders

if TYPE_CHECKING:
    from pathlib import Path

pytestmark = [
    pytest.mark.unit,
    pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr"),
]


def test_discovery_makes_no_listing_beyond_the_walk_and_reports_per_file_facts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "music"
    album = root / "Artist" / "Album"
    album.mkdir(parents=True)
    track = album / "a.flac"
    track.write_bytes(b"12345")
    os.utime(track, ns=(1_700_000_000_123_456_789, 1_700_000_000_123_456_789))
    (album / "cover.jpg").write_bytes(b"x")
    (album / "cafe.wav").mkdir()  # a folder named like audio is a failed entry, as before

    listed: list[str] = []
    real_listdir = os.listdir

    def counting_listdir(path: str = ".") -> list[str]:
        listed.append(str(path))
        return real_listdir(path)

    monkeypatch.setattr(comp.os, "listdir", counting_listdir)
    scanned: list[str] = []
    real_scandir = os.scandir

    def counting_scandir(path: str = ".") -> object:
        scanned.append(str(path))
        return real_scandir(path)

    monkeypatch.setattr(os, "scandir", counting_scandir)

    result = discover_library_folders(root, [root])

    assert listed == []
    assert sorted(scanned) == sorted([str(root), str(root / "Artist"), str(album), str(album / "cafe.wav")])
    (folder,) = result.folders
    assert (folder.file_count, folder.failed_count) == (1, 1)
    assert folder.files == {"a.flac": (1_700_000_000_123, 5)}
