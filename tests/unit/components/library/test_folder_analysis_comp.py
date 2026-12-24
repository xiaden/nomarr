"""Tests for folder discovery failure recording.

``discover_library_folders`` must make discovery/measurement failures explicit:
a directory the walk cannot enter (``os.walk`` ``onerror``) or measure
(``OSError``) is recorded as an uninspected library-relative path while
successful discovery is unchanged.
"""

from __future__ import annotations

import errno
import os
import threading
from typing import TYPE_CHECKING, Any

import pytest

import nomarr.components.library.folder_analysis_comp as comp
from nomarr.components.library.folder_analysis_comp import FolderDiscovery, discover_library_folders
from nomarr.helpers.dataclasses.library_domain_dataclasses import LibraryFolder

if TYPE_CHECKING:
    from pathlib import Path


def _make_library(tmp_path: Path) -> Path:
    root = tmp_path / "music"
    root.mkdir()
    return root


@pytest.mark.unit
@pytest.mark.mocked
class TestDiscoverLibraryFoldersUninspected:
    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    @pytest.mark.spec("20261222-034800-filesystem-outcomes-use-one-typed-vocabulary")
    @pytest.mark.proves("never treats a folder it could not inspect as vanished")
    def test_walk_error_is_recorded_as_uninspected_while_folders_returned(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        root = _make_library(tmp_path)
        for rel in ("ok", "other"):
            folder = root / rel
            folder.mkdir()
            (folder / "a.flac").write_bytes(b"x")

        def fake_walk(top: str, onerror: Any = None, **kwargs: Any) -> Any:
            yield (str(root), ["ok", "other"], [])
            yield (str(root / "ok"), [], ["a.flac"])
            yield (str(root / "other"), [], ["a.flac"])
            assert onerror is not None
            onerror(OSError(13, "Permission denied", str(root / "bad")))

        monkeypatch.setattr(comp.os, "walk", fake_walk)

        result = discover_library_folders(root, [root])

        assert isinstance(result, FolderDiscovery)
        assert {f.rel_path for f in result.folders} == {"ok", "other"}
        assert result.uninspected_rel_paths == {"bad"}

    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    @pytest.mark.spec("20261222-034800-filesystem-outcomes-use-one-typed-vocabulary")
    @pytest.mark.proves("never treats a folder it could not inspect as vanished")
    def test_measurement_oserror_is_recorded_and_folder_excluded(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        root = _make_library(tmp_path)
        bad = root / "bad"
        bad.mkdir()
        (bad / "a.flac").write_bytes(b"x")

        def fake_walk(top: str, onerror: Any = None, **kwargs: Any) -> Any:
            yield (str(root), ["bad"], [])
            yield (str(bad), [], ["a.flac"])

        def fake_mtime(folder_path: str) -> int:
            if folder_path == str(bad):
                raise OSError("cannot stat")
            return 1000

        monkeypatch.setattr(comp.os, "walk", fake_walk)
        monkeypatch.setattr(comp, "_get_folder_mtime", fake_mtime)

        result = discover_library_folders(root, [root])

        assert result.folders == []
        assert result.uninspected_rel_paths == {"bad"}

    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    @pytest.mark.spec("20261222-034800-filesystem-outcomes-use-one-typed-vocabulary")
    @pytest.mark.proves("never treats a folder it could not inspect as vanished")
    def test_enumeration_oserror_is_recorded_when_mtime_succeeds(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        root = _make_library(tmp_path)
        bad = root / "bad"
        bad.mkdir()

        def fake_walk(top: str, onerror: Any = None, **kwargs: Any) -> Any:
            yield (str(root), ["bad"], [])
            yield (str(bad), [], ["a.flac"])

        monkeypatch.setattr(comp.os, "walk", fake_walk)
        monkeypatch.setattr(comp, "_get_folder_mtime", lambda _path: 1000)

        def fake_listdir(folder_path: str) -> list[str]:
            if folder_path == str(bad):
                raise OSError("cannot enumerate")
            return []

        monkeypatch.setattr(comp.os, "listdir", fake_listdir)

        result = discover_library_folders(root, [root])

        assert result.folders == []
        assert result.uninspected_rel_paths == {"bad"}


def _stat_raising_for(target: Any, error: OSError) -> Any:
    """Wrap the real ``os.stat`` so it raises ``error`` for ``target`` only."""
    real_stat = os.stat

    def _stat(path: Any, *args: Any, **kwargs: Any) -> Any:
        if os.fspath(path) == str(target):
            raise error
        return real_stat(path, *args, **kwargs)

    return _stat


@pytest.mark.unit
@pytest.mark.mocked
class TestEnumeratedEntriesAndMeasurement:
    """Discovery records raw listings and surfaces per-file measurement failures (RED)."""

    @pytest.mark.spec("20261222-034800-filesystem-outcomes-use-one-typed-vocabulary")
    @pytest.mark.proves("absence counts as proven only with the scanner's same-pass enumeration")
    def test_enumerated_entries_records_raw_names_for_every_walked_directory(self, tmp_path: Path) -> None:
        root = _make_library(tmp_path)
        (root / "a.mp3").write_bytes(b"x")
        (root / "notes.txt").write_bytes(b"x")
        sub = root / "sub"
        sub.mkdir()
        (sub / "b.flac").write_bytes(b"x")
        (sub / "cover.jpg").write_bytes(b"x")
        empty = root / "empty"
        empty.mkdir()
        (empty / "readme.txt").write_bytes(b"x")

        result = discover_library_folders(root, [root])

        assert result.enumerated_entries[""] == {"a.mp3", "notes.txt", "sub", "empty"}
        assert result.enumerated_entries["sub"] == {"b.flac", "cover.jpg"}
        assert result.enumerated_entries["empty"] == {"readme.txt"}

    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    @pytest.mark.spec("20261222-034800-filesystem-outcomes-use-one-typed-vocabulary")
    @pytest.mark.proves("never treats a folder it could not inspect as vanished")
    def test_folder_whose_audio_entries_all_fail_is_still_emitted(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A folder measured zero *solely* because per-file stat calls failed must
        still be emitted (file_count == 0, failed_count > 0) so it can never be
        classified vanished."""
        root = _make_library(tmp_path)
        folder = root / "failed"
        folder.mkdir()
        audio = folder / "a.flac"
        audio.write_bytes(b"x")

        monkeypatch.setattr(comp.os, "stat", _stat_raising_for(audio, OSError(errno.EACCES, "denied")))

        result = discover_library_folders(root, [root])

        emitted = {f.rel_path: f for f in result.folders}
        assert "failed" in emitted
        assert emitted["failed"].file_count == 0
        assert emitted["failed"].failed_count > 0
        assert result.uninspected_rel_paths == set()

    @pytest.mark.spec("20261221-073410-a-per-file-stat-failure-that-is-not-mount-level-is-isolated-to-that-file")
    @pytest.mark.parametrize(
        "error",
        [
            pytest.param(OSError(errno.ENOSPC, "full"), id="storage_full"),
            pytest.param(OSError(errno.EROFS, "read-only"), id="read_only_fs"),
            pytest.param(OSError(), id="unknown"),
        ],
    )
    @pytest.mark.proves(
        "a folder whose only audio entries failed is still reported (zero files, nonzero failed) so it can never be classed as vanished"
    )
    def test_non_escalating_per_entry_kinds_emit_folder_rather_than_uninspected(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, error: OSError
    ) -> None:
        """The non-mount-level per-entry kinds stay isolated, never uninspected.

        ``storage_full`` (ENOSPC), ``read_only_fs`` (EROFS) and ``unknown`` (no
        errno) are absent from ``_MOUNT_LEVEL_KINDS``: the folder is emitted with
        ``file_count == 0`` and ``failed_count > 0`` and is NOT recorded in
        ``uninspected_rel_paths``. Were any promoted to a mount-level kind the
        folder would be excluded and recorded uninspected, failing this test.
        """
        root = _make_library(tmp_path)
        folder = root / "failed"
        folder.mkdir()
        audio = folder / "a.flac"
        audio.write_bytes(b"x")

        monkeypatch.setattr(comp.os, "stat", _stat_raising_for(audio, error))

        result = discover_library_folders(root, [root])

        emitted = {f.rel_path: f for f in result.folders}
        assert "failed" in emitted
        assert emitted["failed"].file_count == 0
        assert emitted["failed"].failed_count > 0
        assert result.uninspected_rel_paths == set()

    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    @pytest.mark.spec("20261222-034800-filesystem-outcomes-use-one-typed-vocabulary")
    @pytest.mark.parametrize("error_number", [errno.EIO, errno.ESTALE, errno.ENOENT])
    @pytest.mark.proves("never treats a folder it could not inspect as vanished")
    def test_mount_level_per_file_failure_marks_folder_uninspected(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, error_number: int
    ) -> None:
        """Every mount/storage-level kind (transient_io, storage_unavailable,
        unconfirmed_missing) propagates so the folder is recorded in
        ``uninspected_rel_paths`` and excluded from ``folders``."""
        root = _make_library(tmp_path)
        folder = root / "storage"
        folder.mkdir()
        audio = folder / "a.flac"
        audio.write_bytes(b"x")

        monkeypatch.setattr(comp.os, "stat", _stat_raising_for(audio, OSError(error_number, "mount gone")))

        result = discover_library_folders(root, [root])

        assert "storage" not in {f.rel_path for f in result.folders}
        assert "storage" in result.uninspected_rel_paths

    @pytest.mark.spec("20261221-073410-a-scan-skips-a-directory-named-like-audio-and-counts-any-other-non-regul")
    @pytest.mark.proves("its folder is still reported rather than dropped")
    def test_non_regular_audio_entry_emits_folder_rather_than_dropping(self, tmp_path: Path) -> None:
        """A folder whose only audio-named entry is a non-regular file must be
        emitted (``file_count == 0``, ``failed_count > 0``) rather than dropped, so
        it can never be classified vanished; the raw name is still enumerated."""
        root = _make_library(tmp_path)
        album = root / "album"
        album.mkdir()
        (album / "x.mp3").mkdir()

        result = discover_library_folders(root, [root])

        emitted = {f.rel_path: f for f in result.folders}
        assert "album" in emitted
        assert emitted["album"].file_count == 0
        assert emitted["album"].failed_count >= 1
        assert "album" not in result.uninspected_rel_paths
        assert result.enumerated_entries["album"] == {"x.mp3"}


@pytest.mark.unit
@pytest.mark.mocked
class TestDiscoverLibraryFoldersParallel:
    # Spec: folder measurement (one stat per audio file) runs DISCOVERY_CONCURRENCY
    # folders at once, so a network mount is not walked one round trip at a time.
    @pytest.mark.spec("20261221-102010-folder-discovery-measures-up-to-8-folders-at-once-and-returns-them-in-wa")
    @pytest.mark.proves("measures folders on a fixed number of worker threads at once")
    def test_folders_are_measured_concurrently(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        root = _make_library(tmp_path)
        names = ["a", "b", "c"]
        barrier = threading.Barrier(len(names), timeout=5)

        def fake_walk(top: str, onerror: Any = None, **kwargs: Any) -> Any:
            yield (str(root), names, [])
            for name in names:
                yield (str(root / name), [], ["x.flac"])

        def fake_count(folder_path: str, _names: Any) -> comp.FolderMeasurement:
            if folder_path != str(root):
                barrier.wait()  # raises BrokenBarrierError unless all three run together
            return comp.FolderMeasurement(file_count=0 if folder_path == str(root) else 1, failed_count=0)

        monkeypatch.setattr(comp.os, "walk", fake_walk)
        monkeypatch.setattr(comp, "_get_folder_mtime", lambda _path: 1000)
        monkeypatch.setattr(comp, "_measure_audio_names", fake_count)

        result = discover_library_folders(root, [root])

        assert [f.rel_path for f in result.folders] == names

    # Spec: parallel measurement returns folders in walk order, whichever finishes first.
    @pytest.mark.spec("20261221-102010-folder-discovery-measures-up-to-8-folders-at-once-and-returns-them-in-wa")
    @pytest.mark.proves("returns them in walk order whichever measurement finishes first")
    def test_result_keeps_walk_order_when_later_folder_finishes_first(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        root = _make_library(tmp_path)
        last_done = threading.Event()

        def fake_walk(top: str, onerror: Any = None, **kwargs: Any) -> Any:
            yield (str(root / "first"), [], ["x.flac"])
            yield (str(root / "last"), [], ["x.flac"])

        def fake_count(folder_path: str, _names: Any) -> comp.FolderMeasurement:
            if folder_path.endswith("first"):
                assert last_done.wait(timeout=5)
            else:
                last_done.set()
            return comp.FolderMeasurement(file_count=1, failed_count=0)

        monkeypatch.setattr(comp.os, "walk", fake_walk)
        monkeypatch.setattr(comp, "_get_folder_mtime", lambda _path: 1000)
        monkeypatch.setattr(comp, "_measure_audio_names", fake_count)

        result = discover_library_folders(root, [root])

        assert [f.rel_path for f in result.folders] == ["first", "last"]


@pytest.mark.unit
@pytest.mark.mocked
@pytest.mark.spec("20261222-070920-while-a-scan-is-still-finding-files-its-count-of-audio-files-found-so-fa")
@pytest.mark.proves(
    "Folder discovery reports the running count of audio files it has measured to its caller at most once per DISCOVERY_PROGRESS_INTERVAL_MS, on the calling thread."
)
def test_discovery_reports_a_growing_found_count(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = _make_library(tmp_path)
    for index in range(4):
        folder = root / f"album{index}"
        folder.mkdir()
        for track in range(3):
            (folder / f"{track}.flac").write_bytes(b"x")
    monkeypatch.setattr(comp, "DISCOVERY_PROGRESS_INTERVAL_MS", 0)
    reports: list[tuple[int, str]] = []

    discover_library_folders(
        root, [root], on_found=lambda found: reports.append((found, threading.current_thread().name))
    )

    counts = [found for found, _ in reports]
    assert counts == sorted(counts)
    assert counts[-1] == 12
    assert {name for _, name in reports} == {threading.current_thread().name}


# Other programs keep temp copies in /music/.ignore; a quick scan must not turn them into songs.
@pytest.mark.unit
@pytest.mark.spec("20261222-072230-scans-never-walk-the-tag-writer-s-temp-folder-at-the-library-root")
@pytest.mark.proves("Folder discovery skips .ignore directly under the library root as a whole")
def test_discovery_skips_the_writer_temp_folder_but_not_other_dot_folders(tmp_path: Path) -> None:
    root = _make_library(tmp_path)
    for rel in (".ignore", ".Uzu/My Gamecube Broke. (2019)", "Album/.ignore"):
        folder = root / rel
        folder.mkdir(parents=True)
        (folder / "1.opus").write_bytes(b"x")

    result = discover_library_folders(root, [root])

    assert {f.rel_path for f in result.folders} == {".Uzu/My Gamecube Broke. (2019)", "Album/.ignore"}


@pytest.mark.spec("20261222-034755-only-a-scan-that-proves-a-file-absent-removes-its-library-record")
@pytest.mark.proves("Only a scan that proves a file absent removes its library record")
def test_folder_that_lists_nothing_is_not_proof_its_songs_are_gone(tmp_path: Path) -> None:
    """An unmounted sub-mount or an emptied share folder lists empty; its songs must stay."""
    from nomarr.components.library.scan_absence_comp import authorize_absent

    root = _make_library(tmp_path)
    (root / "Artist" / "Album").mkdir(parents=True)  # a mount point with nothing mounted
    kept = root / "Other"
    kept.mkdir()
    (kept / "cover.jpg").write_bytes(b"x")  # other entries: the listing is real

    result = discover_library_folders(root, [root])

    assert "Artist/Album" in result.uninspected_rel_paths
    assert "Other" not in result.uninspected_rel_paths
    witness = {
        "reconciled_folders": result.enumerated_entries,
        "unreconciled_folders": set(),
        "vanished_folders": {"Artist/Album"},
        "uninspected_scope": result.uninspected_rel_paths,
    }
    under_empty = authorize_absent(rel_path="Artist/Album/1.flac", absolute_path="/m/Artist/Album/1.flac", **witness)
    beside_cover = authorize_absent(rel_path="Other/1.flac", absolute_path="/m/Other/1.flac", **witness)
    assert under_empty.presence == "unknown"
    assert beside_cover.presence == "absent"


@pytest.mark.spec("20261222-034755-only-a-scan-that-proves-a-file-absent-removes-its-library-record")
@pytest.mark.proves("Only a scan that proves a file absent removes its library record")
def test_root_holding_only_the_work_folder_is_not_proof_everything_is_gone(tmp_path: Path) -> None:
    """A mount that came back empty except for Nomarr's own work folder must not wipe the library."""
    root = _make_library(tmp_path)
    (root / ".ignore" / ".nomarr").mkdir(parents=True)

    result = discover_library_folders(root, [root])

    assert "" in result.uninspected_rel_paths


@pytest.mark.unit
@pytest.mark.spec("20261223-194624-a-folder-that-lists-empty-is-not-proof-that-its-songs-are-gone")
@pytest.mark.proves(
    "A scan that finds no entry in a folder, or finds only Nomarr's own work folder at the library root, leaves the folder's songs recorded, unless the folder's modified time is newer than anything Nomarr recorded at or below it."
)
def test_a_folder_that_lists_empty_is_uninspected_not_gone(tmp_path: Path) -> None:
    root = _make_library(tmp_path)
    (root / "album").mkdir()
    (root / "album" / "a.flac").write_bytes(b"x")
    (root / "unmounted share").mkdir()

    result = discover_library_folders(root, [root])

    assert {f.rel_path for f in result.folders} == {"album"}
    assert result.uninspected_rel_paths == {"unmounted share"}


EMPTIED_SPEC = "20261223-194624-a-folder-that-lists-empty-is-not-proof-that-its-songs-are-gone"
RECORDED_MS = 1_700_000_000_000


def _empty_folder(root: Path, rel_path: str, mtime_ms: int) -> None:
    folder = root / rel_path
    folder.mkdir(parents=True, exist_ok=True)
    os.utime(folder, (mtime_ms / 1000, mtime_ms / 1000))


@pytest.mark.unit
@pytest.mark.spec(EMPTIED_SPEC)
@pytest.mark.parametrize(
    ("folder_mtime", "uninspected"),
    [
        pytest.param(RECORDED_MS + 60_000, set(), id="changed-after-its-last-record"),
        pytest.param(RECORDED_MS, {"Artist/Album"}, id="unchanged-since-its-last-record"),
        pytest.param(RECORDED_MS - 60_000, {"Artist/Album"}, id="bare-directory-under-an-unmounted-share"),
    ],
)
@pytest.mark.proves("unless the folder's modified time is newer than anything Nomarr recorded at or below it")
def test_an_empty_folder_was_emptied_only_when_it_changed_after_its_last_record(
    tmp_path: Path, folder_mtime: int, uninspected: set[str]
) -> None:
    root = _make_library(tmp_path)
    _empty_folder(root, "Artist/Album", folder_mtime)
    recorded = {"Artist/Album": LibraryFolder(path="Artist/Album", mtime=RECORDED_MS, file_count=12)}

    result = discover_library_folders(root, [root], recorded_folders=recorded)

    assert result.uninspected_rel_paths == uninspected


@pytest.mark.unit
@pytest.mark.spec(EMPTIED_SPEC)
@pytest.mark.proves("unless the folder's modified time is newer than anything Nomarr recorded at or below it")
def test_an_artist_folder_whose_albums_were_all_removed_was_emptied(tmp_path: Path) -> None:
    root = _make_library(tmp_path)
    _empty_folder(root, "Moved", RECORDED_MS + 60_000)
    _empty_folder(root, "Unmounted", RECORDED_MS - 60_000)
    recorded = {
        path: LibraryFolder(path=path, mtime=RECORDED_MS - 90_000, last_scanned_at=RECORDED_MS)
        for path in ("Moved/Album", "Unmounted/Album")
    }

    result = discover_library_folders(root, [root], recorded_folders=recorded)

    assert result.uninspected_rel_paths == {"Unmounted"}


@pytest.mark.unit
@pytest.mark.spec(EMPTIED_SPEC)
@pytest.mark.proves("A mount point and the library root never count as emptied.")
def test_an_empty_mount_point_and_an_empty_root_never_count_as_emptied(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _make_library(tmp_path)
    recorded = {"share": LibraryFolder(path="share", mtime=RECORDED_MS, file_count=3)}
    assert discover_library_folders(root, [root], recorded_folders=recorded).uninspected_rel_paths == {""}

    _empty_folder(root, "share", RECORDED_MS + 60_000)
    monkeypatch.setattr(os.path, "ismount", lambda path: str(path) == str(root / "share"))
    assert discover_library_folders(root, [root], recorded_folders=recorded).uninspected_rel_paths == {"share"}
