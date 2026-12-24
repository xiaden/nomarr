"""Tests for nomarr.components.library.file_batch_scanner_comp module."""

from __future__ import annotations

import errno
import os
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from nomarr.components.library.file_batch_scanner_comp import (
    scan_folder_files,
)
from nomarr.components.library.song_query_types import StateTaggedSong
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.song_dataclass import Song
from nomarr.helpers.dataclasses.song_state_candidate_dataclass import SongStateCandidate
from nomarr.helpers.time_helper import Milliseconds

MODULE = "nomarr.components.library.file_batch_scanner_comp"


def _stat_raising_for(target: Path, error: OSError) -> object:
    """Wrap the real ``os.stat`` so it raises ``error`` for ``target`` only."""
    real_stat = os.stat

    def _stat(path: object, *args: object, **kwargs: object) -> object:
        if os.fspath(path) == str(target):  # type: ignore[arg-type]
            raise error
        return real_stat(path, *args, **kwargs)  # type: ignore[arg-type]

    return _stat


def _make_audio_file(path: Path) -> Path:
    """Create a minimal audio file placeholder on disk."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"fake-audio")
    return path


def _make_valid_library_path(absolute_path: Path) -> MagicMock:
    """Build a valid library-path-like mock for scanner tests."""
    library_path = MagicMock()
    library_path.is_valid.return_value = True
    library_path.absolute = absolute_path
    library_path.reason = None
    return library_path


def _make_invalid_library_path(reason: str = "invalid path") -> MagicMock:
    """Build an invalid library-path-like mock for scanner tests."""
    library_path = MagicMock()
    library_path.is_valid.return_value = False
    library_path.absolute = None
    library_path.reason = reason
    return library_path


def _state_tagged(
    *, modified_time: int, file_size: int = 100, tagged: bool = False, normalized_path: str = "Rock/song.mp3"
) -> StateTaggedSong:
    """Build a typed folder carrier as the scan workflows now provide it."""
    library = LibraryIdentity(library_uuid="uuid-lib", name="lib", root_path="/music")
    return StateTaggedSong(
        candidate=SongStateCandidate(
            identity=SongIdentity(library=library, normalized_path=normalized_path),
            song=Song(
                path=f"/music/{normalized_path}",
                normalized_path=normalized_path,
                file_size=file_size,
                modified_time=modified_time,
                duration_seconds=None,
                chromaprint=None,
                needs_tagging=False,
                tagged=tagged,
                calibration_hash=None,
                write_claimed_by=None,
                last_tagged_at=None,
                scanned_at=None,
                created_at=modified_time,
            ),
            states=("processed",) if tagged else (),
        ),
        has_tagged_state=tagged,
    )


class TestScanFolderFiles:
    """Tests for scan_folder_files."""

    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    @pytest.mark.spec("20261222-034800-filesystem-outcomes-use-one-typed-vocabulary")
    @pytest.mark.unit
    @pytest.mark.mocked
    @pytest.mark.proves("never treats a folder it could not inspect as vanished")
    def test_raises_when_folder_cannot_be_read(self, tmp_path: Path) -> None:
        library = Library(name="lib", root_path="/music")
        folder_path = tmp_path / "missing"
        library_root = tmp_path / "music"

        with (
            patch(f"{MODULE}.os.listdir", side_effect=OSError("denied")),
            pytest.raises(OSError, match="denied"),
        ):
            scan_folder_files(
                folder_path=folder_path,
                library_root=library_root,
                existing_files={},
                library=library,
            )

    @pytest.mark.spec("20261221-061018-keep-library-scans-fast-and-decouple-metadata-extraction-from-ml-work")
    @pytest.mark.unit
    @pytest.mark.mocked
    @pytest.mark.proves("an unchanged file is not reprocessed")
    def test_skips_unchanged_existing_file_without_extracting_metadata(self, tmp_path: Path) -> None:
        library = Library(name="lib", root_path="/music")
        library_root = tmp_path / "music"
        folder_path = library_root / "Rock"
        track_path = _make_audio_file(folder_path / "song.mp3")
        modified_time = int(track_path.stat().st_mtime * 1000)

        with patch(
            f"{MODULE}.build_library_path_in_library",
            return_value=_make_valid_library_path(track_path),
        ):
            result = scan_folder_files(
                folder_path=folder_path,
                library_root=library_root,
                existing_files={
                    str(track_path): _state_tagged(
                        modified_time=modified_time,
                        file_size=track_path.stat().st_size,
                    )
                },
                library=library,
            )

        assert result.file_entries == []
        assert result.discovered_paths == {str(track_path)}
        assert result.new_file_paths == set()
        assert result.stats == {"files_updated": 0, "files_failed": 0, "files_skipped": 1}

    @pytest.mark.spec("20261221-073410-a-folder-scan-refreshes-an-existing-song-when-its-modification-time-or-f")
    @pytest.mark.unit
    @pytest.mark.mocked
    @pytest.mark.proves("a size change with an unchanged modification time counts")
    def test_size_only_change_with_same_mtime_is_updated(self, tmp_path: Path) -> None:
        """A file whose content changed but whose mtime is unchanged must not be
        skipped: a differing on-disk size is a content change that follows
        modified-file invalidation (metadata update + hydration reset)."""
        library = Library(name="lib", root_path="/music")
        library_root = tmp_path / "music"
        folder_path = library_root / "Rock"
        track_path = _make_audio_file(folder_path / "song.mp3")
        modified_time = int(track_path.stat().st_mtime * 1000)
        on_disk_size = track_path.stat().st_size

        with (
            patch(
                f"{MODULE}.build_library_path_in_library",
                return_value=_make_valid_library_path(track_path),
            ),
            patch(f"{MODULE}.now_ms", return_value=Milliseconds(555)),
        ):
            result = scan_folder_files(
                folder_path=folder_path,
                library_root=library_root,
                existing_files={
                    str(track_path): _state_tagged(
                        modified_time=modified_time,
                        file_size=on_disk_size - 1,
                    )
                },
                library=library,
            )

        assert len(result.file_entries) == 1
        entry = result.file_entries[0]
        assert entry["path"] == str(track_path)
        assert entry["modified_time"] == modified_time
        assert entry["file_size"] == on_disk_size
        assert result.new_file_paths == set()
        assert result.stats == {"files_updated": 1, "files_failed": 0, "files_skipped": 0}

    @pytest.mark.spec("20261222-231257-every-library-file-access-stays-inside-a-configured-library-root-checked")
    @pytest.mark.unit
    @pytest.mark.mocked
    @pytest.mark.proves("must lie inside a configured library root, or the operation is refused and nothing is touched")
    def test_marks_invalid_path_as_failed(self, tmp_path: Path) -> None:
        library = Library(name="lib", root_path="/music")
        library_root = tmp_path / "music"
        folder_path = library_root / "Rock"
        track_path = _make_audio_file(folder_path / "song.mp3")

        with patch(
            f"{MODULE}.build_library_path_in_library",
            return_value=_make_invalid_library_path("path not allowed"),
        ):
            result = scan_folder_files(
                folder_path=folder_path,
                library_root=library_root,
                existing_files={},
                library=library,
            )

        assert result.file_entries == []
        assert result.discovered_paths == set()
        assert result.new_file_paths == set()
        assert result.stats == {"files_updated": 0, "files_failed": 1, "files_skipped": 0}
        assert result.warnings == [f"Invalid path: {track_path} - path not allowed"]

    @pytest.mark.spec("20261222-231257-every-library-file-access-stays-inside-a-configured-library-root-checked")
    @pytest.mark.unit
    @pytest.mark.mocked
    @pytest.mark.proves("must lie inside a configured library root, or the operation is refused and nothing is touched")
    def test_marks_file_outside_library_root_as_failed(self, tmp_path: Path) -> None:
        library = Library(name="lib", root_path="/music")
        library_root = tmp_path / "music"
        folder_path = library_root / "Rock"
        _make_audio_file(folder_path / "song.mp3")
        outside_path = tmp_path / "elsewhere" / "song.mp3"

        with patch(
            f"{MODULE}.build_library_path_in_library",
            return_value=_make_valid_library_path(outside_path),
        ):
            result = scan_folder_files(
                folder_path=folder_path,
                library_root=library_root,
                existing_files={},
                library=library,
            )

        assert result.file_entries == []
        assert result.discovered_paths == set()
        assert result.new_file_paths == set()
        assert result.stats == {"files_updated": 0, "files_failed": 1, "files_skipped": 0}
        assert result.warnings == [f"File outside library root: {outside_path}"]

    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    @pytest.mark.unit
    @pytest.mark.mocked
    @pytest.mark.proves("reading audio tags and ML inference are separate background work")
    def test_adds_new_file_entry_with_file_stats(self, tmp_path: Path) -> None:
        library = Library(name="lib", root_path="/music")
        library_root = tmp_path / "music"
        folder_path = library_root / "Rock"
        track_path = _make_audio_file(folder_path / "song.mp3")

        with (
            patch(
                f"{MODULE}.build_library_path_in_library",
                return_value=_make_valid_library_path(track_path),
            ),
            patch(f"{MODULE}.now_ms", return_value=Milliseconds(1234567890)),
        ):
            result = scan_folder_files(
                folder_path=folder_path,
                library_root=library_root,
                existing_files={},
                library=library,
            )

        assert len(result.file_entries) == 1
        entry = result.file_entries[0]
        assert entry["path"] == str(track_path)
        assert entry["normalized_path"] == "Rock/song.mp3"
        assert "library_id" not in entry
        assert entry["scanned_at"] == 1234567890
        assert "duration_seconds" not in entry
        assert "title" not in entry
        assert result.discovered_paths == {str(track_path)}
        assert result.new_file_paths == {str(track_path)}
        assert result.stats == {"files_updated": 0, "files_failed": 0, "files_skipped": 0}
        assert result.warnings == []

    @pytest.mark.spec("20261221-073410-a-folder-scan-refreshes-an-existing-song-when-its-modification-time-or-f")
    @pytest.mark.unit
    @pytest.mark.mocked
    @pytest.mark.proves("its modification time or its file size differs from the stored values")
    def test_marks_changed_tagged_carrier_as_updated_without_bootstrap_edges(self, tmp_path: Path) -> None:
        """A changed, already-tagged typed carrier is updated; the retired version
        bootstrap emits no edge.
        """
        library = Library(name="lib", root_path="/music")
        library_root = tmp_path / "music"
        folder_path = library_root / "Rock"
        track_path = _make_audio_file(folder_path / "song.mp3")

        with (
            patch(
                f"{MODULE}.build_library_path_in_library",
                return_value=_make_valid_library_path(track_path),
            ),
            patch(f"{MODULE}.now_ms", return_value=Milliseconds(987654321)),
        ):
            result = scan_folder_files(
                folder_path=folder_path,
                library_root=library_root,
                existing_files={str(track_path): _state_tagged(modified_time=0, tagged=True)},
                library=library,
            )

        assert len(result.file_entries) == 1
        assert result.new_file_paths == set()
        assert result.stats == {"files_updated": 1, "files_failed": 0, "files_skipped": 0}


@pytest.mark.unit
@pytest.mark.mocked
class TestEnumeratedEntriesAndPerFileClassification:
    """Scanner corroboration inputs and the DD §15 Q5 escalation split (RED)."""

    @pytest.mark.spec("20261222-034800-filesystem-outcomes-use-one-typed-vocabulary")
    @pytest.mark.proves("absence counts as proven only with the scanner's same-pass enumeration")
    def test_enumerated_entries_are_raw_listing_names(self, tmp_path: Path) -> None:
        """``enumerated_entries`` carries every raw ``os.listdir`` name — audio,
        non-audio and failed names alike — because corroboration is set membership.
        """
        library = Library(name="lib", root_path="/music")
        library_root = tmp_path / "music"
        folder_path = library_root / "Rock"
        _make_audio_file(folder_path / "song.mp3")
        _make_audio_file(folder_path / "other.flac")
        (folder_path / "notes.txt").write_bytes(b"notes")
        failing = _make_audio_file(folder_path / "broken.mp3")

        with (
            patch(
                f"{MODULE}.build_library_path_in_library",
                side_effect=lambda path, *_args, **_kwargs: _make_valid_library_path(Path(path)),
            ),
            patch(f"{MODULE}.os.stat", _stat_raising_for(failing, OSError(errno.EACCES, "denied"))),
            patch(f"{MODULE}.now_ms", return_value=Milliseconds(1)),
        ):
            result = scan_folder_files(
                folder_path=folder_path,
                library_root=library_root,
                existing_files={},
                library=library,
            )

        assert result.enumerated_entries == {"song.mp3", "other.flac", "broken.mp3", "notes.txt"}
        assert result.stats["files_failed"] == 1
        assert result.warnings
        # The two healthy audio entries are still discovered and upserted.
        assert {Path(entry["path"]).name for entry in result.file_entries} == {"song.mp3", "other.flac"}

    @pytest.mark.spec("20261221-073410-a-per-file-stat-failure-that-is-not-mount-level-is-isolated-to-that-file")
    @pytest.mark.parametrize("error_number", [errno.EACCES, errno.ENOTDIR, errno.ELOOP])
    @pytest.mark.proves(
        "counts one failed file, adds a warning, keeps the folder reconciled and its other files discovered"
    )
    def test_isolated_per_file_stat_failure_is_counted_warned_and_witnessed(
        self, tmp_path: Path, error_number: int
    ) -> None:
        """An isolated per-file stat failure counts ``files_failed``, warns, keeps
        the folder successful, and leaves the failed entry's name witnessed."""
        library = Library(name="lib", root_path="/music")
        library_root = tmp_path / "music"
        folder_path = library_root / "Rock"
        failing = _make_audio_file(folder_path / "broken.mp3")

        with patch(f"{MODULE}.os.stat", _stat_raising_for(failing, OSError(error_number, "per-file"))):
            result = scan_folder_files(
                folder_path=folder_path,
                library_root=library_root,
                existing_files={},
                library=library,
            )

        assert result.enumerated_entries == {"broken.mp3"}
        assert result.stats["files_failed"] == 1
        assert result.stats["files_updated"] == 0
        assert result.file_entries == []
        assert any("broken.mp3" in warning for warning in result.warnings)

    @pytest.mark.spec("20261221-073410-a-per-file-stat-failure-that-is-not-mount-level-is-isolated-to-that-file")
    @pytest.mark.parametrize(
        "error",
        [
            pytest.param(OSError(errno.ENOSPC, "full"), id="storage_full"),
            pytest.param(OSError(errno.EROFS, "read-only"), id="read_only_fs"),
            pytest.param(OSError(), id="unknown"),
        ],
    )
    @pytest.mark.proves("permission denied, not-a-directory, symlink loop, disk full, read-only, unknown")
    def test_non_escalating_kinds_are_isolated_per_file_failures(self, tmp_path: Path, error: OSError) -> None:
        """The non-mount-level kinds stay isolated per-file failures.

        ``storage_full`` (ENOSPC), ``read_only_fs`` (EROFS) and ``unknown`` (no
        errno) are absent from ``_MOUNT_LEVEL_KINDS``: they increment
        ``files_failed``, append a warning, keep the folder reconciled and leave
        the raw name witnessed. Were any of them promoted to a mount-level kind
        the call would raise instead of returning, failing these assertions.
        """
        library = Library(name="lib", root_path="/music")
        library_root = tmp_path / "music"
        folder_path = library_root / "Rock"
        failing = _make_audio_file(folder_path / "broken.mp3")

        with patch(f"{MODULE}.os.stat", _stat_raising_for(failing, error)):
            result = scan_folder_files(
                folder_path=folder_path,
                library_root=library_root,
                existing_files={},
                library=library,
            )

        assert result.enumerated_entries == {"broken.mp3"}
        assert result.stats["files_failed"] == 1
        assert result.stats["files_updated"] == 0
        assert result.file_entries == []
        assert any("broken.mp3" in warning for warning in result.warnings)

    @pytest.mark.spec("20261221-061056-library-scanning-supports-cached-quick-and-full-scans-per-library-and-pr")
    @pytest.mark.spec("20261222-034800-filesystem-outcomes-use-one-typed-vocabulary")
    @pytest.mark.parametrize("error_number", [errno.EIO, errno.ESTALE, errno.ENOENT])
    @pytest.mark.proves("never treats a folder it could not inspect as vanished")
    def test_mount_level_stat_failure_propagates_as_oserror(self, tmp_path: Path, error_number: int) -> None:
        """Every mount/storage-level kind (transient_io, storage_unavailable,
        unconfirmed_missing) re-raises so the caller treats the folder as
        unreconciled (#164 contract), never as an authoritative empty folder."""
        library = Library(name="lib", root_path="/music")
        library_root = tmp_path / "music"
        folder_path = library_root / "Rock"
        failing = _make_audio_file(folder_path / "broken.mp3")

        with (
            patch(f"{MODULE}.os.stat", _stat_raising_for(failing, OSError(error_number, "mount gone"))),
            pytest.raises(OSError),
        ):
            scan_folder_files(
                folder_path=folder_path,
                library_root=library_root,
                existing_files={},
                library=library,
            )

    @pytest.mark.spec("20261221-073410-a-scan-skips-a-directory-named-like-audio-and-counts-any-other-non-regul")
    @pytest.mark.proves("is skipped quietly and left to the folder walk")
    def test_a_folder_named_like_audio_is_skipped_quietly_and_witnessed(self, tmp_path: Path) -> None:
        """A directory whose name looks like audio is a folder, not a failed file.

        A folder whose name ends like audio (an artist called "something.mp3") is not a failed file.
        The folder walk scans it on its own. It stays in ``enumerated_entries`` as raw listing
        material and out of the discovered/upserted set, so classification cannot silently change.
        """
        library = Library(name="lib", root_path="/music")
        library_root = tmp_path / "music"
        folder_path = library_root / "Rock"
        folder_path.mkdir(parents=True)
        pseudo_track = folder_path / "x.mp3"
        pseudo_track.mkdir()
        real_track = _make_audio_file(folder_path / "song.mp3")

        with (
            patch(
                f"{MODULE}.build_library_path_in_library",
                side_effect=lambda path, *_args, **_kwargs: _make_valid_library_path(Path(path)),
            ),
            patch(f"{MODULE}.now_ms", return_value=Milliseconds(1)),
        ):
            result = scan_folder_files(
                folder_path=folder_path,
                library_root=library_root,
                existing_files={},
                library=library,
            )

        assert result.stats["files_failed"] == 0
        assert result.warnings == []
        assert result.enumerated_entries == {"x.mp3", "song.mp3"}
        assert str(pseudo_track) not in result.discovered_paths
        assert result.discovered_paths == {str(real_track)}
        assert {Path(entry["path"]).name for entry in result.file_entries} == {"song.mp3"}

    @pytest.mark.spec("20261221-073410-a-scan-skips-a-directory-named-like-audio-and-counts-any-other-non-regul")
    @pytest.mark.proves("is a failed file with a warning")
    def test_other_non_regular_audio_entries_are_isolated_failures(self, tmp_path: Path) -> None:
        """Anything else that is not a regular file (a named pipe here) is still a per-file
        failure, warned about and witnessed, never discovered."""
        library = Library(name="lib", root_path="/music")
        library_root = tmp_path / "music"
        folder_path = library_root / "Rock"
        folder_path.mkdir(parents=True)
        os.mkfifo(folder_path / "pipe.mp3")
        real_track = _make_audio_file(folder_path / "song.mp3")

        with (
            patch(
                f"{MODULE}.build_library_path_in_library",
                side_effect=lambda path, *_args, **_kwargs: _make_valid_library_path(Path(path)),
            ),
            patch(f"{MODULE}.now_ms", return_value=Milliseconds(1)),
        ):
            result = scan_folder_files(
                folder_path=folder_path, library_root=library_root, existing_files={}, library=library
            )

        assert result.stats["files_failed"] == 1
        assert any("not a regular file" in warning for warning in result.warnings)
        assert result.enumerated_entries == {"pipe.mp3", "song.mp3"}
        assert result.discovered_paths == {str(real_track)}
