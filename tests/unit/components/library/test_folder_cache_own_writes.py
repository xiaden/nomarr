"""A folder only our own tag writes changed keeps its quick-scan cache.

The writer's rename-replace moves a folder's mtime, so without this a quick scan right after a large
tag write checks every file again.
"""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import MagicMock

import pytest

from nomarr.components.library.folder_analysis_comp import measure_folder
from nomarr.components.library.library_scan_file_ops_comp import keep_folder_cache_after_own_writes

if TYPE_CHECKING:
    from pathlib import Path

pytestmark = pytest.mark.unit


@pytest.mark.spec("20261222-071505-a-folder-that-only-nomarr-s-own-tag-writes-changed-keeps-its-quick-scan-")
@pytest.mark.proves(
    "the cached time moves from the before value to the after value in one step, only when the cache still holds the before values and the file count is unchanged"
)
def test_the_cache_moves_from_before_to_after_when_the_file_count_holds() -> None:
    db = MagicMock()
    library = MagicMock()
    keep_folder_cache_after_own_writes(db, library, "Artist/Album", (100, 12), (250, 12))
    db.library.advance_folder_mtime.assert_called_once_with(
        library, "Artist/Album", expected_mtime=100, file_count=12, new_mtime=250
    )


@pytest.mark.parametrize(
    ("rel_path", "before", "after"),
    [
        ("Artist/Album", (100, 12), (250, 13)),  # a file appeared: the scan must read the folder
        ("Artist/Album", None, (250, 12)),  # unreadable before the writes
        ("Artist/Album", (100, 12), None),  # unreadable after the writes
        ("", (100, 12), (250, 12)),  # the library root has no cache record
    ],
)
@pytest.mark.spec("20261222-071505-a-folder-that-only-nomarr-s-own-tag-writes-changed-keeps-its-quick-scan-")
@pytest.mark.proves("only when the cache still holds the before values and the file count is unchanged")
def test_the_cache_is_left_alone_otherwise(
    rel_path: str, before: tuple[int, int] | None, after: tuple[int, int] | None
) -> None:
    db = MagicMock()
    assert keep_folder_cache_after_own_writes(db, MagicMock(), rel_path, before, after) is False
    db.library.advance_folder_mtime.assert_not_called()


@pytest.mark.spec("20261222-071505-a-folder-that-only-nomarr-s-own-tag-writes-changed-keeps-its-quick-scan-")
@pytest.mark.proves("the time and audio file count of a folder are read before the first write and after the last one")
def test_a_folder_reading_counts_audio_files_and_admits_unreadable(tmp_path: Path) -> None:
    folder = tmp_path / "Album"
    folder.mkdir()
    (folder / "1.opus").write_bytes(b"a")
    (folder / "2.flac").write_bytes(b"b")
    (folder / "cover.jpg").write_bytes(b"c")
    reading = measure_folder(folder)
    assert reading is not None
    assert reading == (int(folder.stat().st_mtime * 1000), 2)
    assert measure_folder(tmp_path / "missing") is None
