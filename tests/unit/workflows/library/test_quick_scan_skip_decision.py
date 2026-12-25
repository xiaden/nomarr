"""Which folders a quick scan may skip: unchanged folder cache AND no known file differing on disk."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from nomarr.components.library.folder_analysis_comp import FolderMetadata
from nomarr.workflows.library.scan_library_quick_wf import _unchanged_folder_paths

pytestmark = pytest.mark.unit


def _folder(rel_path: str, files: dict[str, tuple[int, int]]) -> FolderMetadata:
    return FolderMetadata(abs_path=f"/m/{rel_path}", rel_path=rel_path, mtime=100, file_count=len(files), files=files)


def _cached(rel_path: str, count: int) -> dict[str, SimpleNamespace]:
    return {rel_path: SimpleNamespace(mtime=100, file_count=count)}


@pytest.mark.spec("20261224-131634-a-quick-scan-skips-a-folder-only-when-nothing-in-it-can-have-changed")
@pytest.mark.proves("in which no known song's file differs on disk")
def test_a_known_file_with_a_new_mtime_or_size_makes_the_folder_changed() -> None:
    known = {"A/a.flac": (1, 10), "A/b.flac": (1, 10)}
    same = _folder("A", {"a.flac": (1, 10), "b.flac": (1, 10)})
    later = _folder("A", {"a.flac": (2, 10), "b.flac": (1, 10)})
    bigger = _folder("A", {"a.flac": (1, 10), "b.flac": (1, 11)})

    assert _unchanged_folder_paths([same], _cached("A", 2), known) == {"A"}
    assert _unchanged_folder_paths([later], _cached("A", 2), known) == set()
    assert _unchanged_folder_paths([bigger], _cached("A", 2), known) == set()


@pytest.mark.spec("20261224-131634-a-quick-scan-skips-a-folder-only-when-nothing-in-it-can-have-changed")
@pytest.mark.proves("in which no known song's file differs on disk")
def test_a_file_without_a_song_row_does_not_make_the_folder_changed() -> None:
    folder = _folder("A", {"a.flac": (1, 10), "unreadable.flac": (5, 5)})

    assert _unchanged_folder_paths([folder], _cached("A", 2), {"A/a.flac": (1, 10)}) == {"A"}


@pytest.mark.spec("20261224-131634-a-quick-scan-skips-a-folder-only-when-nothing-in-it-can-have-changed")
@pytest.mark.proves("A quick scan may skip a folder whose modified time and audio file count are unchanged")
def test_a_changed_folder_cache_is_changed_whatever_the_files_say() -> None:
    folder = _folder("A", {"a.flac": (1, 10)})

    assert _unchanged_folder_paths([folder], _cached("A", 2), {"A/a.flac": (1, 10)}) == set()
    assert _unchanged_folder_paths([folder], {}, {"A/a.flac": (1, 10)}) == set()


@pytest.mark.spec("20261224-131634-a-quick-scan-skips-a-folder-only-when-nothing-in-it-can-have-changed")
@pytest.mark.proves("no known song's file differs on disk or is no longer there")
def test_a_known_file_renamed_away_makes_the_folder_changed() -> None:
    known = {"A/a.flac": (1, 10), "A/b.flac": (1, 10)}
    renamed = _folder("A", {"a.flac": (1, 10), "c.flac": (1, 10)})

    assert _unchanged_folder_paths([renamed], _cached("A", 2), known) == set()


@pytest.mark.spec("20261224-131634-a-quick-scan-skips-a-folder-only-when-nothing-in-it-can-have-changed")
@pytest.mark.proves("no known song's file differs on disk or is no longer there")
def test_a_song_known_only_in_a_subfolder_does_not_count_for_its_parent() -> None:
    known = {"A/a.flac": (1, 10), "A/B/deep.flac": (1, 10), "top.flac": (1, 10)}
    parent = _folder("A", {"a.flac": (1, 10)})
    child = _folder("A/B", {})
    root = _folder("", {"top.flac": (1, 10)})
    cached = {**_cached("A", 1), **_cached("A/B", 0), **_cached("", 1)}

    assert _unchanged_folder_paths([parent, root], cached, known) == {"A", ""}
    assert _unchanged_folder_paths([child], cached, known) == set()
