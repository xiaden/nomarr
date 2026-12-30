"""File tag writing workflow - writes DB tags to audio files.

This workflow writes tags from the database to audio files based on
the library's file_write_mode setting. It handles mode filtering
and atomic safe writes.

ARCHITECTURE:
- DB is the source of truth for all tags
- Files are projections controlled per-library
- Uses existing TagWriter with atomic safe writes

MODES:
- "none": Remove all nom-style namespaced tags (call TagWriter.write_safe(None))
- "minimal": Only mood-tier tags (mood-strict, mood-regular, mood-loose)
- "full": All available tags from DB

Tags are written under their file names: a head's score as ``nom:{label}``, not its
versioned database key. The writer clears the whole ``nom`` namespace first, so a tag
an earlier write left under another name is gone after the next write.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

from nomarr.components.conversion.conversion_record_comp import note_for_file
from nomarr.components.infrastructure.path_comp import build_library_path_from_db
from nomarr.components.library.library_records_comp import find_library_containing_path
from nomarr.components.library.library_song_state_comp import mark_song_unreadable
from nomarr.components.library.reconciliation_comp import release_claim, set_file_written
from nomarr.components.processing.file_write_comp import resolve_library_root
from nomarr.components.tagging.external_change_comp import EXTERNAL_CHANGES
from nomarr.components.tagging.file_tag_names_comp import load_file_tag_names
from nomarr.components.tagging.tag_write_plan_comp import (
    filter_tags_for_mode,
    nom_tags,
    standard_changes,
    with_conversion_note,
)
from nomarr.components.tagging.tagging_writer_comp import TagWriter
from nomarr.helpers.exceptions import LibraryOperationConflict
from nomarr.helpers.fs_contract import FsFact

if TYPE_CHECKING:
    from nomarr.helpers.dataclasses.library_dataclass import Library
    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity, SongReplacementInput
    from nomarr.helpers.dataclasses.song_dataclass import Song
    from nomarr.helpers.dataclasses.song_tag_dataclass import SongTagAssignment
    from nomarr.helpers.dto.library_dto import RecoveryEvidence, RecoveryMode, RecoveryTerminalOutcome, WriteOutcome
    from nomarr.helpers.dto.path_dto import LibraryPath
    from nomarr.helpers.tag_key_mapping import FileTagNames
    from nomarr.persistence.db import Database

logger = logging.getLogger(__name__)


@dataclass
class WriteResult:
    """Result from write_file_tags_workflow."""

    file_key: SongIdentity  # Semantic locator of the file
    tags_written: int  # Number of tags written to file
    tags_filtered: int  # Number of tags filtered out by mode
    success: bool  # Whether write succeeded
    fs_fact: FsFact | None = None  # Structured filesystem fact for a filesystem failure
    outcome: WriteOutcome | None = None  # Structured failure reason (DD §8.7)
    requested_mode: RecoveryMode = "files"
    evidence_class: RecoveryEvidence | None = None
    terminal_outcome: RecoveryTerminalOutcome | None = None
    resumable: bool = True
    replacement_input: tuple[SongIdentity, SongReplacementInput] | None = None

    @property
    def error(self) -> str | None:
        """Derived, read-only ``str | None`` view over ``outcome``/``fs_fact`` (DD §8.7).

        ``error`` is not an independently settable field — it is a pure function of the
        structured fields, so it cannot drift from them. Every outcome maps to its own name.
        """
        if self.success:
            return None
        if self.outcome is not None:
            return self.outcome
        if self.fs_fact is not None:
            return self.fs_fact.kind
        return None


def _resolve_library_path(
    song: Song,
    db: Database,
) -> tuple[LibraryPath | None, Library | None]:
    """Resolve ``song`` to a validated ``LibraryPath`` and its domain ``Library``.

    Both the library path and the owning library root are derived from the
    file's physical ``path`` using ``find_library_containing_path`` (path-based
    natural identity), never from the integer storage ``library_id``. Returns
    ``(None, None)`` when no library contains the path, and ``(None, library)``
    when the library is known but the path is otherwise invalid for config or
    semantic reasons (e.g. the stored path is no longer relative to the library
    root).
    """
    stored_path = song.path
    if not stored_path:
        return None, None

    library = find_library_containing_path(db, stored_path)
    if not library:
        return None, None

    library_path = build_library_path_from_db(
        stored_path=stored_path,
        db=db,
        library_id=library.name,
    )

    if not library_path.is_valid():
        return None, library
    return library_path, library


def _replacement_input(song: Song, library_path: LibraryPath) -> SongReplacementInput:
    """Build a replacement snapshot from current filesystem facts and metadata."""
    import os

    from nomarr.components.library.metadata_extraction_comp import extract_metadata
    from nomarr.helpers.dataclasses.song_command_dataclass import SongReplacementInput, SongScanUpdate

    # Stat before reading: a file replaced while its metadata is read must not be recorded
    # with the new file's time and size next to the old file's tags.
    stat_result = os.stat(library_path.absolute)
    metadata = extract_metadata(library_path)
    after = os.stat(library_path.absolute)
    if (after.st_mtime_ns, after.st_size) != (stat_result.st_mtime_ns, stat_result.st_size):
        msg = "file changed while it was read"
        raise OSError(msg)
    duration = metadata.get("duration")
    return SongReplacementInput(
        path=song.path,
        scan=SongScanUpdate(
            normalized_path=song.normalized_path,
            file_size=stat_result.st_size,
            modified_time=int(stat_result.st_mtime * 1000),
            duration_seconds=float(duration) if duration is not None else None,
        ),
    )


def _refresh_input(library_path: LibraryPath):
    from nomarr.components.library.metadata_extraction_comp import extract_metadata
    from nomarr.components.metadata.entity_seeding_comp import extract_entity_tag_mapping
    from nomarr.components.metadata.metadata_cache_comp import compute_metadata_cache_fields
    from nomarr.helpers.dto.hydration_dto import HydrateSongInput

    metadata = extract_metadata(library_path)
    return HydrateSongInput(
        entity_tags=extract_entity_tag_mapping(metadata),
        metadata_cache=compute_metadata_cache_fields(metadata),
        duration_seconds=float(metadata["duration"]) if metadata.get("duration") is not None else None,
    )


def _release_failed_write(db: Database, file_key: SongIdentity, worker_id: str) -> None:
    """Release a failed write while leaving it in the reconciliation queue.

    A failed projection write must not be marked current: the database
    projection is still stale and must be retried.  Only the claim is released;
    cleanup is best effort because it runs while handling another failure.
    """
    release_claim(db, file_key, worker_id)


def _file_state(path: LibraryPath) -> tuple[int, int] | None:
    """The file's (modified time in ms, size) now, or ``None`` when it cannot be read."""
    import os

    try:
        stat = os.stat(path.absolute)
    except OSError, TypeError, ValueError:
        return None
    return int(stat.st_mtime * 1000), stat.st_size


def write_file_tags_workflow(
    db: Database,
    file_key: SongIdentity,
    worker_id: str,
    target_mode: str,
    namespace: str = "nom",
    requested_mode: RecoveryMode = "files",
    replacement_stage: list[tuple[SongIdentity, SongReplacementInput]] | None = None,
    file_names: FileTagNames | None = None,
) -> WriteResult:
    """Write tags from database to an audio file based on mode.

    This workflow reads tags from the database and writes them to the audio
    file using the appropriate mode filtering. It uses atomic safe writes
    via TagWriter to prevent file corruption.

    Args:
        db: Database instance
        file_key: Semantic locator of the file to write
        worker_id: Reconciliation worker identity holding the write claim; used to
            release the exact claim on every terminal failure path and to advance
            the file's projection state on success.
        target_mode: Desired write mode ("none", "minimal", "full")
        namespace: Tag namespace (default: "nom").
         requested_mode: Recovery policy for an externally modified file:
             ``"files"`` rebaselines and retries when the fingerprint is the
             same; ``"database"`` refreshes the database-side baseline instead.
         replacement_stage: Optional run-local list shared by the enclosing
             reconciliation pass. When a modified file has a different
             fingerprint, its replacement snapshot is appended here instead of
             being applied immediately. The reconciliation service applies
             staged replacements after the ordinary candidate set is exhausted;
             the reinserted song starts with fresh hydration and tag-write debt,
             so this workflow reports the replacement as successful recovery but
             not as a physical tag-write success.
        file_names: The database-name to file-name mapping; a caller writing many
            files loads it once (``load_file_tag_names``), otherwise it is loaded here.

    Returns:
        WriteResult with success status, counts, recovery evidence, terminal
        outcome, and whether the file remains resumable. An externally modified
        file is classified by fingerprint as ``same``, ``different``, or
        ``indeterminate``; same-file recovery can end as ``rebaselined`` or
        ``raced``, while a different fingerprint is ``replaced`` when the
        replacement intent is available. Unresolved failures remain resumable.

    Raises:
        LibraryOperationConflict: If lifecycle admission changes while the
            physical write is being prepared or performed.

    Notes:
        - "none" mode clears the namespace entirely
        - "minimal" writes only mood-tier tags
        - "full" writes all DB tags

    """
    try:
        # Resolve the semantic locator through the public facade.  The facade
        # keeps generated row identity private; a stale locator is a clean miss.
        song = db.library.get_song(file_key)

        if song is None:
            _release_failed_write(db, file_key, worker_id)
            return WriteResult(
                file_key=file_key,
                tags_written=0,
                tags_filtered=0,
                success=False,
                outcome="song_record_missing",
            )

        # Resolve library path + owning domain Library from the file's path.
        library_path, library = _resolve_library_path(song, db)
        if not library_path:
            _release_failed_write(db, file_key, worker_id)
            if library is None:
                # No containing library: a config/domain miss, not a filesystem fact.
                return WriteResult(
                    file_key=file_key,
                    tags_written=0,
                    tags_filtered=0,
                    success=False,
                    outcome="library_unresolved",
                )
            # A known library with a structurally invalid path carries the invalid_path fact.
            return WriteResult(
                file_key=file_key,
                tags_written=0,
                tags_filtered=0,
                success=False,
                fs_fact=FsFact(presence="unknown", kind="invalid_path", errno=None),
            )

        # A valid ``library_path`` always carries its owning domain ``Library``
        # (``_resolve_library_path`` returns ``(None, library)`` on invalid paths),
        # so reaching here guarantees ``library`` is present. Assert rather than
        # branch: the state is impossible, not a recoverable failure.
        assert library is not None

        # Get library root for safe write (domain Library, path-derived).
        library_root = resolve_library_root(db, library)
        if not library_root:
            _release_failed_write(db, file_key, worker_id)
            return WriteResult(
                file_key=file_key,
                tags_written=0,
                tags_filtered=0,
                success=False,
                outcome="library_unresolved",
            )

        permission_guard = getattr(db.library.regions, "assert_physical_write_allowed", None)
        if permission_guard is not None:
            permission_guard(library)

        # Require known mtime to prevent writing to externally-modified files.
        # ``Song.modified_time`` is a non-optional int, so it is always present.
        expected_mtime_ms = song.modified_time
        expected_size = song.file_size

        # Get tags from the locator-addressed facade and project only semantic
        # name/value pairs into the file-writer DTO.
        assignments: tuple[SongTagAssignment, ...] = db.library.list_tags_for_song(file_key)
        file_names = file_names if file_names is not None else load_file_tag_names(db)
        db_tags = nom_tags(assignments, file_names)

        # Curated standard fields (genre, artist, album, title) whose values the
        # file no longer matches; written in every mode, in the same atomic write.
        standard = standard_changes(assignments, library_path)

        # Filter tags for target mode. ``None`` means "clear/remove all tags"
        # and is passed to the writer so it still clears the namespace.
        tags_to_write = filter_tags_for_mode(assignments, file_names, target_mode)
        tags_filtered = (len(db_tags) if db_tags is not None else 0) - (
            len(tags_to_write) if tags_to_write is not None else 0
        )

        # Create tag writer with overwrite=True to clear namespace first
        tag_writer = TagWriter(overwrite=True, namespace=namespace)

        # The note of a converted or dismissed song goes back in whatever the mode: the clearing above
        # removes it with the rest of the namespace. A note the database has no record of stays as it is.
        note, recorded = note_for_file(
            db,
            file_key,
            file_size=song.file_size,
            duration_seconds=song.duration_seconds,
            path=library_path.absolute,
        )
        file_tags = with_conversion_note(tags_to_write, note)

        # Write tags using atomic safe write
        result = tag_writer.write_safe(
            library_path,
            file_tags,
            library_root,
            expected_mtime_ms,
            expected_size,
            standard,
            keep_conversion_note=not recorded,
        )
        evidence_class: RecoveryEvidence | None = None
        terminal_outcome: RecoveryTerminalOutcome | None = None
        if not result.success and result.outcome == "modified_externally":
            import os

            from nomarr.components.library.metadata_extraction_comp import compute_chromaprint_for_file

            # There is exactly one bounded comparison attempt for every mtime
            # mismatch, including when the persisted evidence is absent. A file
            # already checked and unchanged since reuses its verdict (no decode).
            file_state = _file_state(library_path)
            known = EXTERNAL_CHANGES.verdict(file_key, *file_state) if file_state is not None else None
            if known is not None:
                evidence_class = known
            else:
                persisted = song.chromaprint
                try:
                    computed = compute_chromaprint_for_file(library_path)
                    if not persisted or not computed:
                        evidence_class = cast("RecoveryEvidence", "fingerprint_indeterminate")
                    else:
                        evidence_class = cast(
                            "RecoveryEvidence",
                            "fingerprint_same" if computed == persisted else "fingerprint_different",
                        )
                except ImportError, OSError, RuntimeError, ValueError, TypeError:
                    evidence_class = cast("RecoveryEvidence", "fingerprint_indeterminate")
                if file_state is not None and evidence_class != "fingerprint_different":
                    EXTERNAL_CHANGES.remember(file_key, *file_state, evidence_class)
            terminal_outcome = cast("RecoveryTerminalOutcome", "pending")
            staged: tuple[SongIdentity, SongReplacementInput] | None = None
            if evidence_class == "fingerprint_same" and requested_mode == "none":
                pass
            elif evidence_class == "fingerprint_same" and requested_mode == "files":
                try:
                    # The guard state is the one the fingerprint was judged against: a file
                    # replaced during the decode must not be accepted by a fresh stat.
                    if file_state is None:
                        raise OSError("file state unreadable")
                    # The file may differ from the one ``standard`` was read from: read it again,
                    # after the state was taken, so the guard covers what is read.
                    standard = standard_changes(assignments, library_path)
                    result = tag_writer.write_safe(
                        library_path,
                        file_tags,
                        library_root,
                        file_state[0],
                        file_state[1],
                        standard,
                        keep_conversion_note=not recorded,
                    )
                    terminal_outcome = cast("RecoveryTerminalOutcome", "rebaselined" if result.success else "raced")
                except OSError, ValueError:
                    terminal_outcome = cast("RecoveryTerminalOutcome", "raced")
            elif evidence_class == "fingerprint_same" and requested_mode == "database":
                try:
                    fresh = os.stat(library_path.absolute)
                    if file_state is None or (int(fresh.st_mtime * 1000), fresh.st_size) != file_state:
                        raise OSError("file changed after it was fingerprinted")
                    refresh_input = _refresh_input(library_path)
                    after = os.stat(library_path.absolute)
                    if (after.st_mtime_ns, after.st_size) != (fresh.st_mtime_ns, fresh.st_size):
                        raise OSError("file changed while it was read")
                    db.library.refresh_hydrated_song(file_key, refresh_input, int(fresh.st_mtime * 1000), fresh.st_size)
                    terminal_outcome = cast("RecoveryTerminalOutcome", "refreshed")
                    _release_failed_write(db, file_key, worker_id)
                    return WriteResult(
                        file_key=file_key,
                        tags_written=0,
                        tags_filtered=tags_filtered,
                        success=True,
                        requested_mode=requested_mode,
                        evidence_class=evidence_class,
                        terminal_outcome=terminal_outcome,
                        resumable=False,
                    )
                except LibraryOperationConflict:
                    raise
                except OSError, RuntimeError, ValueError, TypeError:
                    terminal_outcome = cast("RecoveryTerminalOutcome", "failed")
            elif evidence_class == "fingerprint_different":
                # Different content is staged for the enclosing reconciliation run.
                # It must not be re-added while tag-write authority is active: the
                # initialized replacement is intentionally left for later hydration.
                if replacement_stage is not None:
                    try:
                        staged = (file_key, _replacement_input(song, library_path))
                        replacement_stage.append(staged)
                        terminal_outcome = cast("RecoveryTerminalOutcome", "replaced")
                    except LibraryOperationConflict:
                        raise
                    except LookupError, OSError, RuntimeError, ValueError, TypeError:
                        terminal_outcome = cast("RecoveryTerminalOutcome", "failed")
                else:
                    replacement = getattr(db.library, "replace_song_for_reimport", None)
                    if replacement is not None:
                        try:
                            replacement(file_key, _replacement_input(song, library_path))
                            terminal_outcome = cast("RecoveryTerminalOutcome", "replaced")
                        except LibraryOperationConflict:
                            raise
                        except LookupError, OSError, RuntimeError, ValueError, TypeError:
                            terminal_outcome = cast("RecoveryTerminalOutcome", "failed")
                    else:
                        terminal_outcome = cast("RecoveryTerminalOutcome", "failed")
            if terminal_outcome in {"refreshed", "replaced"}:
                EXTERNAL_CHANGES.forget(file_key)
                _release_failed_write(db, file_key, worker_id)
                return WriteResult(
                    file_key=file_key,
                    tags_written=0,
                    tags_filtered=tags_filtered,
                    success=True,
                    requested_mode=requested_mode,
                    evidence_class=evidence_class,
                    terminal_outcome=terminal_outcome,
                    resumable=False,
                    # This write's own staged entry: with parallel writes the list's
                    # last entry may belong to another file.
                    replacement_input=staged if terminal_outcome == "replaced" and staged is not None else None,
                )
        if not result.success:
            if result.outcome == "probe_unsupported":
                mark_song_unreadable(db, file_key)
            _release_failed_write(db, file_key, worker_id)
            return WriteResult(
                file_key=file_key,
                tags_written=0,
                tags_filtered=tags_filtered,
                success=False,
                fs_fact=result.fs_fact,
                outcome=result.outcome,
                requested_mode=requested_mode,
                evidence_class=evidence_class,
                terminal_outcome=terminal_outcome,
                resumable=True,
            )

        # Sync mtime and size in DB so the scanner skips this file on the next scan (it compares both)
        if result.new_mtime_ms is not None:
            db.library.set_modified_time(file_key, result.new_mtime_ms, file_size=result.new_size)

        # Update file projection state in database
        set_file_written(db, file_key, worker_id, written=assignments)
        EXTERNAL_CHANGES.forget(file_key)

        logger.debug(
            f"[write_file_tags] Wrote {len(tags_to_write) if tags_to_write is not None else 0} tags to {library_path.relative} "
            f"(mode={target_mode}, filtered={tags_filtered})",
        )

        return WriteResult(
            file_key=file_key,
            tags_written=len(tags_to_write) if tags_to_write is not None else 0,
            tags_filtered=tags_filtered,
            success=True,
            requested_mode=requested_mode,
            evidence_class=evidence_class,
            terminal_outcome=terminal_outcome or "written",
            resumable=False,
        )

    except LibraryOperationConflict:
        _release_failed_write(db, file_key, worker_id)
        raise
    except Exception:
        logger.exception("[write_file_tags] Failed to write tags for locator")
        _release_failed_write(db, file_key, worker_id)
        return WriteResult(
            file_key=file_key,
            tags_written=0,
            tags_filtered=0,
            success=False,
            outcome="write_failed",
        )
