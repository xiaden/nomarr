"""Folder analysis components for library scanning.

Provides filesystem discovery and scan planning as separate concerns:

- ``discover_library_folders`` — pure filesystem walk
- ``plan_incremental_scan`` — cache-aware planning (skip unchanged folders)
- ``plan_full_scan`` — plan that scans every folder
"""

import logging
import os
import stat
import threading
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from nomarr.helpers.constants.concurrency_limits import DISCOVERY_CONCURRENCY
from nomarr.helpers.constants.library_layout import SHARED_IGNORE_DIR_NAME
from nomarr.helpers.constants.worker_limits import DISCOVERY_PROGRESS_INTERVAL_MS
from nomarr.helpers.files_helper import is_audio_file
from nomarr.helpers.fs_contract import classify_os_error
from nomarr.helpers.time_helper import internal_ms

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping

    from nomarr.helpers.dataclasses.library_domain_dataclasses import LibraryFolder

logger = logging.getLogger(__name__)

# Per-entry measurement failure kinds that indicate the folder's whole
# medium/storage is unavailable. They propagate so discovery records the folder
# as uninspected rather than as an authoritative empty folder.
_MOUNT_LEVEL_KINDS = frozenset({"storage_unavailable", "unconfirmed_missing", "transient_io"})


# Component-local DTOs (not promoted to helpers/dto)
@dataclass
class FolderMetadata:
    """Metadata for a single folder in the library."""

    abs_path: str
    rel_path: str  # POSIX relative to library root
    mtime: int  # Modification time in milliseconds
    file_count: int  # Number of audio files
    failed_count: int = 0  # Audio entries that could not be individually stat'd
    # Audio file name -> (modified time in ms, size in bytes), as ``scan_folder_files``
    # computes them, so a quick scan can tell a file rewritten in place from an unchanged one.
    files: dict[str, tuple[int, int]] = field(default_factory=dict)


@dataclass(frozen=True)
class FolderMeasurement:
    """Audio-file measurement for one folder: count, per-entry failures, per-file facts."""

    file_count: int
    failed_count: int
    files: dict[str, tuple[int, int]] = field(default_factory=dict)


@dataclass
class FolderDiscovery:
    """Result of walking the filesystem for audio-bearing folders.

    ``uninspected_rel_paths`` holds library-relative POSIX folder paths that
    could not be authoritatively inspected — either the walk itself failed
    (``os.walk`` ``onerror``) or per-directory measurement raised ``OSError``.
    Callers must treat these paths as un-inspected scope: their absence may not
    be inferred. The set is bounded by the number of failed directories and
    contains paths only (no song/path materialization).

    ``enumerated_entries`` maps every walked folder's library-relative path to
    its raw ``os.walk`` listing names (directories and files), so callers can
    corroborate a folder's absence without a further filesystem probe.
    """

    folders: list[FolderMetadata]
    uninspected_rel_paths: set[str]
    enumerated_entries: dict[str, frozenset[str]] = field(default_factory=dict)


def discover_library_folders(
    library_root: Path,
    scan_paths: list[Path],
    on_found: Callable[[int], None] | None = None,
    recorded_folders: Mapping[str, LibraryFolder] | None = None,
) -> FolderDiscovery:
    """Walk the filesystem and discover all folders containing audio files.

    Discovery makes no scan policy decisions. Each folder is
    measured from the names ``os.walk`` already listed (one listing per directory,
    one stat per audio entry).

    Discovery failures are explicit rather than silent: a directory that cannot
    be walked (``os.walk`` ``onerror``) or measured (``OSError`` from either
    ``_get_folder_mtime`` or ``_measure_audio_names``) is recorded in
    ``uninspected_rel_paths`` so callers never infer its absence, and so is a
    directory that lists with no entry at all, unless ``recorded_folders`` proves
    that it was emptied (see ``_was_emptied``).

    Args:
        library_root: Absolute path to library root
        scan_paths: Paths to walk (typically ``[library_root]``)
        on_found: Called on the calling thread, at most once per
            ``DISCOVERY_PROGRESS_INTERVAL_MS``, with the number of audio files
            counted so far, so a long walk can show a growing count, and
            once more with the final count when the walk is done.
        recorded_folders: Folder records of earlier scans by library-relative path.
            Without them, no empty folder counts as emptied.

    Returns:
        :class:`FolderDiscovery` with :class:`FolderMetadata` for every folder
        with at least one audio file, plus the bounded set of library-relative
        paths that could not be authoritatively inspected.

    """
    folders: list[FolderMetadata] = []
    uninspected: set[str] = set()
    enumerated: dict[str, frozenset[str]] = {}
    last_recorded = _last_recorded_ms(recorded_folders or {})

    def _record_uninspected(raw_path: str) -> None:
        """Record a failed path as uninspected; never raise from error handling."""
        try:
            uninspected.add(_compute_folder_path(Path(raw_path), library_root))
        except ValueError:
            logger.warning("Uninspected path outside library root, cannot encode: %s", raw_path)

    def _on_walk_error(error: OSError) -> None:
        if error.filename:
            _record_uninspected(error.filename)
        logger.warning("Cannot walk folder %s: %s", error.filename, error)

    def _measure(dirpath: str, names: tuple[str, ...]) -> tuple[int, FolderMeasurement]:
        return _get_folder_mtime(dirpath), _measure_audio_names(dirpath, names)

    found = 0
    found_lock = threading.Lock()
    last_report = internal_ms().value

    def _count_found(measured: Future[tuple[int, FolderMeasurement]]) -> None:
        nonlocal found
        if measured.exception() is None:
            with found_lock:
                found += measured.result()[1].file_count

    def _report() -> None:
        nonlocal last_report
        if on_found is None or internal_ms().value - last_report < DISCOVERY_PROGRESS_INTERVAL_MS:
            return
        last_report = internal_ms().value
        with found_lock:
            so_far = found
        on_found(so_far)

    # Walk in order, measure folders in parallel, then collect in walk order so
    # the result is the same as measuring one folder at a time.
    with ThreadPoolExecutor(max_workers=DISCOVERY_CONCURRENCY, thread_name_prefix="discover") as pool:
        walked: list[tuple[str, frozenset[str], Future[tuple[int, FolderMeasurement]]]] = []
        for scan_path in scan_paths:
            for dirpath, dirnames, filenames in os.walk(str(scan_path), onerror=_on_walk_error):
                if Path(dirpath) == library_root and SHARED_IGNORE_DIR_NAME in dirnames:
                    dirnames.remove(
                        SHARED_IGNORE_DIR_NAME
                    )  # other programs' files and Nomarr's work folder, never songs
                # ``os.walk`` already listed this directory: measure from its names
                # (folders too, since a folder named like audio is a failed entry).
                measured = pool.submit(_measure, dirpath, (*dirnames, *filenames))
                measured.add_done_callback(_count_found)
                walked.append((dirpath, frozenset(dirnames) | frozenset(filenames), measured))
                _report()
        for dirpath, entries, measured in walked:
            _report()
            try:
                folder_mtime, measurement = measured.result()
            except OSError as e:
                logger.warning("Cannot access folder %s: %s", dirpath, e)
                _record_uninspected(dirpath)
                continue

            folder_rel_path = _compute_folder_path(Path(dirpath), library_root)
            enumerated[folder_rel_path] = entries
            if not entries and not _was_emptied(dirpath, folder_mtime, last_recorded.get(folder_rel_path)):
                # An unmounted sub-mount, a share that came back empty and a flaky listing
                # all look like this, so it is not proof that the songs below it are gone.
                uninspected.add(folder_rel_path)

            # A folder measured zero solely from isolated per-entry failures must
            # still be emitted (file_count == 0, failed_count > 0) so it can never
            # be classified vanished.
            if measurement.file_count == 0 and measurement.failed_count == 0:
                continue

            folders.append(
                FolderMetadata(
                    abs_path=dirpath,
                    rel_path=folder_rel_path,
                    mtime=folder_mtime,
                    file_count=measurement.file_count,
                    failed_count=measurement.failed_count,
                    files=measurement.files,
                ),
            )

    if on_found is not None:
        on_found(found)

    return FolderDiscovery(
        folders=folders,
        uninspected_rel_paths=uninspected,
        enumerated_entries=enumerated,
    )


def measure_folder(folder_path: Path) -> tuple[int, int] | None:
    """Return one folder's ``(mtime_ms, audio_file_count)``, or ``None`` if it cannot be read."""
    try:
        return _get_folder_mtime(str(folder_path)), _count_audio_files_in_folder(str(folder_path)).file_count
    except OSError:
        return None


# Component-private helpers
def _last_recorded_ms(recorded_folders: Mapping[str, LibraryFolder]) -> dict[str, int]:
    """Return, per folder and per ancestor folder, the newest time recorded at or below it.

    The library root is left out on purpose: an empty root never proves anything.
    """
    newest: dict[str, int] = {}
    for path, folder in recorded_folders.items():
        recorded = max(folder.mtime or 0, folder.last_scanned_at or 0)
        if not recorded:
            continue
        current = path
        while current:
            newest[current] = max(newest.get(current, 0), recorded)
            current = current.rpartition("/")[0]
    return newest


def _was_emptied(folder_path: str, folder_mtime: int, last_recorded: int | None) -> bool:
    """True when an empty folder is proven to have had its entries removed.

    Removing an entry updates the folder's modified time, so a folder that changed after
    it was last recorded with songs was emptied. The bare directory under an unmounted
    share keeps its old time, and a mount point is never proof.
    """
    return last_recorded is not None and folder_mtime > last_recorded and not os.path.ismount(folder_path)


def _get_folder_mtime(folder_path: str) -> int:
    """Get folder modification time in milliseconds."""
    return int(os.stat(folder_path).st_mtime * 1000)


def _count_audio_files_in_folder(folder_path: str) -> FolderMeasurement:
    """List one folder and measure its audio entries (for callers outside a walk)."""
    return _measure_audio_names(folder_path, os.listdir(folder_path))


def _measure_audio_names(folder_path: str, names: Iterable[str]) -> FolderMeasurement:
    """Measure the audio entries among *names* of one folder, one stat per entry.

    Each regular file's modified time (ms) and size are taken from that stat exactly
    as ``scan_folder_files`` takes them, and returned per file name.

    A mount/storage-level per-entry ``os.stat`` failure (``storage_unavailable``,
    ``unconfirmed_missing``, ``transient_io``) deliberately propagates so discovery
    can record the folder as uninspected rather than treating an inaccessible
    directory as empty. An isolated
    per-entry failure increments ``failed_count`` while the folder stays
    reconciled; a non-regular entry is likewise a per-entry failure.
    """
    file_count = 0
    failed_count = 0
    files: dict[str, tuple[int, int]] = {}
    for name in names:
        if not is_audio_file(name):
            continue
        try:
            entry_stat = os.stat(os.path.join(folder_path, name))
        except OSError as e:
            if classify_os_error(e) in _MOUNT_LEVEL_KINDS:
                raise
            failed_count += 1
            continue
        if stat.S_ISREG(entry_stat.st_mode):
            file_count += 1
            files[name] = (int(entry_stat.st_mtime * 1000), entry_stat.st_size)
        else:
            failed_count += 1
    return FolderMeasurement(file_count=file_count, failed_count=failed_count, files=files)


def _compute_folder_path(absolute_folder: Path, library_root: Path) -> str:
    """Compute POSIX-style relative folder path from library root.

    Args:
        absolute_folder: Absolute folder path
        library_root: Library root path

    Returns:
        POSIX-style relative path (e.g., ``"Rock/Beatles"``), or ``""`` for root

    """
    if absolute_folder == library_root:
        return ""
    relative = absolute_folder.relative_to(library_root)
    return relative.as_posix()
