"""Which folders a quick scan may skip: unchanged folder cache AND no known file differing on disk."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from nomarr.components.library.folder_analysis_comp import FolderMetadata
from nomarr.workflows.library.scan_library_quick_wf import _unchanged_folder_paths

pytestmark = [
    pytest.mark.unit,
    pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr"),
]


def _folder(rel_path: str, files: dict[str, tuple[int, int]]) -> FolderMetadata:
    return FolderMetadata(abs_path=f"/m/{rel_path}", rel_path=rel_path, mtime=100, file_count=len(files), files=files)


def _cached(rel_path: str, count: int) -> dict[str, SimpleNamespace]:
    return {rel_path: SimpleNamespace(mtime=100, file_count=count)}


@pytest.mark.proves(
    "A quick scan may skip a folder whose filesystem modification time and supported-audio file count are unchanged and in which no known song's file differs on disk in modified time or size, while a full scan revisits every folder."
)
def test_a_known_file_with_a_new_mtime_or_size_makes_the_folder_changed() -> None:
    known = {"A/a.flac": (1, 10), "A/b.flac": (1, 10)}
    same = _folder("A", {"a.flac": (1, 10), "b.flac": (1, 10)})
    later = _folder("A", {"a.flac": (2, 10), "b.flac": (1, 10)})
    bigger = _folder("A", {"a.flac": (1, 10), "b.flac": (1, 11)})

    assert _unchanged_folder_paths([same], _cached("A", 2), known) == {"A"}
    assert _unchanged_folder_paths([later], _cached("A", 2), known) == set()
    assert _unchanged_folder_paths([bigger], _cached("A", 2), known) == set()


@pytest.mark.proves(
    "A quick scan may skip a folder whose filesystem modification time and supported-audio file count are unchanged and in which no known song's file differs on disk in modified time or size, while a full scan revisits every folder."
)
def test_a_file_without_a_song_row_does_not_make_the_folder_changed() -> None:
    folder = _folder("A", {"a.flac": (1, 10), "unreadable.flac": (5, 5)})

    assert _unchanged_folder_paths([folder], _cached("A", 2), {"A/a.flac": (1, 10)}) == {"A"}


@pytest.mark.proves(
    "A quick scan may skip a folder whose filesystem modification time and supported-audio file count are unchanged and in which no known song's file differs on disk in modified time or size, while a full scan revisits every folder."
)
def test_a_changed_folder_cache_is_changed_whatever_the_files_say() -> None:
    folder = _folder("A", {"a.flac": (1, 10)})

    assert _unchanged_folder_paths([folder], _cached("A", 2), {"A/a.flac": (1, 10)}) == set()
    assert _unchanged_folder_paths([folder], {}, {"A/a.flac": (1, 10)}) == set()
