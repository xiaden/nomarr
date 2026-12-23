"""Move detection component for library scanning.

Detects file moves by matching a newly discovered file's chromaprint against
bounded, library-scoped persisted candidates. Matching is persistence-backed and
per-file (never a whole-library candidate set), so a library-root/mount remap
does not materialize O(library-size) Python objects or run O(N²) comparisons.
"""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from nomarr.components.infrastructure.path_comp import build_library_path_in_library
from nomarr.components.library.library_song_mutation_comp import set_chromaprint, update_song_path
from nomarr.components.library.library_song_query_comp import find_move_candidates_by_chromaprint
from nomarr.components.library.metadata_extraction_comp import compute_chromaprint_and_duration_for_file
from nomarr.helpers.constants.move_detection import FINGERPRINT_WORKERS, MOVE_DURATION_TOLERANCE_SECONDS
from nomarr.helpers.dataclasses.song_command_dataclass import (
    LibraryIdentity,
    SongIdentity,
    SongPathUpdate,
    SongScanUpdate,
)
from nomarr.helpers.fs_contract import canonicalize

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence
    from pathlib import Path
    from types import EllipsisType

    from nomarr.helpers.dataclasses.library_dataclass import Library
    from nomarr.helpers.dataclasses.song_dataclass import Song
    from nomarr.helpers.dto.path_dto import LibraryPath
    from nomarr.persistence import Database

logger = logging.getLogger(__name__)


def _library_identity(library: Library) -> LibraryIdentity:
    """Resolve a domain ``Library`` value to its immutable ``LibraryIdentity`` locator."""
    if library.library_uuid is None:
        raise ValueError(f"Library {library.name!r} has no library_uuid")
    return LibraryIdentity(
        library_uuid=library.library_uuid,
        name=library.name,
        root_path=library.root_path,
    )


def song_identity_for(library: Library, normalized_path: str) -> SongIdentity:
    """Build the ``SongIdentity`` source locator for a library-relative path (ADR-048)."""
    return SongIdentity(library=_library_identity(library), normalized_path=normalized_path)


# Component-local DTOs (not promoted to helpers/dto)
@dataclass
class FileMove:
    """Represents a detected file move.

    ``song_identity`` is the **source locator** of the moved row
    (``SongIdentity(library, normalized_path)``; ADR-048) — the mutable,
    request-scoped identity the move is addressed by. It is *not* a stable
    application id and names no generated row id; detection builds it from the
    owning library's natural key and the source row's canonical normalized path.
    """

    old_path: str
    new_path: str
    song_identity: SongIdentity
    chromaprint: str
    old_duration: float | None
    new_duration: float | None
    new_file_size: int
    new_modified_time: int


def relocate_song(
    db: Database,
    song_identity: SongIdentity,
    *,
    new_path: str,
    normalized_path: str,
    file_size: int,
    modified_time: int,
    duration_seconds: float | None,
) -> bool:
    """Build one complete ``SongPathUpdate`` and apply it in place; True when it commits.

    The command carries the destination physical path plus the complete
    destination scan snapshot (normalized path, size, mtime, duration); the
    default ``is_valid``/``scanned_at`` semantics are unchanged from the prior
    move-application path. Persistence owns the single atomic in-place update, so
    the existing row and its tags/states/vectors/ML associations are preserved.
    A stale/missing source locator is a safe no-op miss (``False``).
    """
    command = SongPathUpdate(
        song_identity=song_identity,
        new_path=new_path,
        scan=SongScanUpdate(
            normalized_path=normalized_path,
            file_size=file_size,
            modified_time=modified_time,
            duration_seconds=duration_seconds,
        ),
    )
    return update_song_path(db, command) is not None


def _library_path_to_fingerprint(
    new_path: str, library: Library, canonical_root: Path | None = None
) -> LibraryPath | None:
    try:
        library_path = build_library_path_in_library(
            new_path, library.name, library.root_path, canonical_root=canonical_root
        )
    except (OSError, RuntimeError) as e:
        logger.warning("Failed to compute chromaprint for %s: %s", new_path, e)
        return None
    if not library_path.is_valid():
        logger.warning("Cannot compute chromaprint for %s: %s", new_path, library_path.reason)
        return None
    return library_path


def _checked_fingerprint(
    new_path: str, compute: Callable[[], tuple[str, float | None]]
) -> tuple[str | None, float | None]:
    try:
        chromaprint, duration = compute()
    except (OSError, RuntimeError) as e:
        logger.warning("Failed to compute chromaprint for %s: %s", new_path, e)
        return None, None
    if not chromaprint:
        logger.warning("Empty chromaprint for %s; skipping move detection", new_path)
        return None, None
    return chromaprint, duration


def fingerprint_new_files(new_file_entries: Sequence[dict[str, Any]], library: Library) -> dict[str, str | None]:
    """Chromaprint each new file, several at once; ``None`` where it cannot be computed.

    A fingerprint depends only on the file's content, so computing a folder's
    fingerprints up front gives :func:`detect_move_for_new_file` exactly what it
    would compute itself; the lookups and relocations that follow stay in order.
    Paths are validated here against ``library`` (no database read; its root is
    canonicalised once); only decoding runs in the pool. The decode also measures
    the file's duration, which is stored on each entry as ``duration_seconds``: a scan
    reads no tags, and the move check needs it to refuse a different edit that shares
    the fingerprinted opening.
    """
    results: dict[str, str | None] = {}
    to_decode: dict[str, LibraryPath] = {}
    canonical_root: Path | None
    try:
        canonical_root = canonicalize(library.root_path, strict=False) if new_file_entries else None
    except OSError:
        canonical_root = None  # each path then reports the root failure itself
    for entry in new_file_entries:
        library_path = _library_path_to_fingerprint(entry["path"], library, canonical_root)
        if library_path is None:
            results[entry["path"]] = None
        else:
            to_decode[entry["path"]] = library_path
    if not to_decode:
        return results
    with ThreadPoolExecutor(
        max_workers=min(FINGERPRINT_WORKERS, len(to_decode)), thread_name_prefix="fingerprint"
    ) as pool:
        futures = {
            path: pool.submit(compute_chromaprint_and_duration_for_file, library_path)
            for path, library_path in to_decode.items()
        }
    entries_by_path = {entry["path"]: entry for entry in new_file_entries}
    for path, future in futures.items():
        chromaprint, duration = _checked_fingerprint(path, future.result)
        results[path] = chromaprint
        if chromaprint is not None and duration is not None:
            entries_by_path[path]["duration_seconds"] = duration
    return results


def detect_move_for_new_file(
    new_file_entry: dict[str, Any],
    library: Library,
    db: Database,
    *,
    source_present: Callable[[Song], bool],
    chromaprint: str | EllipsisType | None = ...,
) -> FileMove | None:
    """Detect whether a newly discovered file is a relocation of an absent row.

    Computes the new file's chromaprint and looks up a bounded, library-scoped
    set of persisted candidates sharing that (non-unique) fingerprint. A
    candidate is a valid source only when it is not the new file itself, is not
    the new entry's own locator, is within the 1 s duration tolerance when both
    durations are known, and its source is genuinely absent per
    ``source_present``. Exactly one surviving candidate yields a :class:`FileMove`
    addressed by that candidate's source ``SongIdentity``; zero yields ``None``,
    and more than one logs an ambiguous-relocation warning and yields ``None``
    (never an arbitrary pick). A live duplicate/copy is never turned into a move.

    ``chromaprint`` is the file's fingerprint from :func:`fingerprint_new_files`
    (``None``: it could not be computed); left out, it is computed here.
    """
    new_path = new_file_entry["path"]
    if chromaprint is ...:
        library_path = _library_path_to_fingerprint(new_path, library)
        if library_path is None:
            chromaprint = None
        else:
            chromaprint, decoded_duration = _checked_fingerprint(
                new_path, lambda: compute_chromaprint_and_duration_for_file(library_path)
            )
            if decoded_duration is not None:
                new_file_entry.setdefault("duration_seconds", decoded_duration)
    if chromaprint is None:
        return None

    candidate_matches = find_move_candidates_by_chromaprint(db, library, chromaprint)
    if not candidate_matches.complete:
        logger.warning("Refusing move detection for truncated chromaprint candidates: %s", new_path)
        return None
    candidates = candidate_matches.songs
    new_duration = new_file_entry.get("duration_seconds")
    new_normalized_path = new_file_entry.get("normalized_path")

    survivors: list[Song] = []
    for candidate in candidates:
        if candidate.path == new_path:
            continue
        if new_normalized_path is not None and candidate.normalized_path == new_normalized_path:
            continue

        candidate_duration = candidate.duration_seconds
        if (
            candidate_duration is not None
            and new_duration is not None
            and abs(candidate_duration - new_duration) > MOVE_DURATION_TOLERANCE_SECONDS
        ):
            logger.warning(
                "Chromaprint collision: %s vs %s (duration %ss vs %ss)",
                candidate.path,
                new_path,
                candidate_duration,
                new_duration,
            )
            continue

        if source_present(candidate):
            continue
        survivors.append(candidate)

    if not survivors:
        return None
    if len(survivors) > 1:
        logger.warning(
            "Ambiguous relocation for %s: %d absent chromaprint candidates (%s)",
            new_path,
            len(survivors),
            ", ".join(sorted(candidate.path for candidate in survivors)),
        )
        return None

    candidate = survivors[0]
    logger.info("File moved: %s → %s", candidate.path, new_path)
    return FileMove(
        old_path=candidate.path,
        new_path=new_path,
        song_identity=song_identity_for(library, candidate.normalized_path),
        chromaprint=chromaprint,
        old_duration=candidate.duration_seconds,
        new_duration=new_duration if new_duration is not None else candidate.duration_seconds,
        new_file_size=new_file_entry["file_size"],
        new_modified_time=new_file_entry["modified_time"],
    )


def store_new_file_fingerprints(
    db: Database,
    songs: Sequence[SongIdentity],
    entries: Sequence[dict[str, Any]],
    fingerprints: Mapping[str, str | None],
) -> int:
    """Keep the fingerprints the scan computed for move detection on the songs it just added.

    The ML workers do not make fingerprints: the scan already fingerprints every new file to look for moves,
    and fingerprinting it again in a worker costs a second decode (18 ms per song). ``songs`` and ``entries``
    are in the same order (``upsert_scanned_files`` returns one locator per entry, in input order). Returns
    how many were stored.
    """
    stored = 0
    for song, entry in zip(songs, entries, strict=True):
        fingerprint = fingerprints.get(entry["path"])
        if fingerprint:
            set_chromaprint(db, song, fingerprint)
            stored += 1
    return stored
