"""Library song operations.

This module handles:
- Cleaning up orphaned tags in DB
- Path reconciliation and validation
- Song tag queries from DB
"""

from __future__ import annotations

import logging
import mimetypes
from pathlib import Path
from typing import TYPE_CHECKING

from nomarr.components.library.library_records_comp import get_library_record
from nomarr.components.library.library_root_comp import resolve_path_within_library
from nomarr.components.library.library_song_state_comp import get_errored_song_ids, transition_song_state
from nomarr.components.library.playback_audio_comp import TRANSCODED_MEDIA_TYPE, playable_file
from nomarr.components.library.song_tags_comp import get_song_tags_with_path
from nomarr.helpers.constants.file_states import (
    STATE_ERRORED,
    STATE_NOT_ERRORED,
    STATE_NOT_PROCESSED,
    STATE_PROCESSED,
)
from nomarr.helpers.constants.user_errors import PLAYBACK_FAILED
from nomarr.helpers.dto.library_dto import FileTagsResult, RetryErroredResult, TagCleanupResult
from nomarr.helpers.song_locator_codec import encode_song_locator
from nomarr.workflows.library.cleanup_orphaned_tags_wf import cleanup_orphaned_tags_workflow
from nomarr.workflows.library.reconcile_paths_wf import reconcile_library_paths_workflow

logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from nomarr.components.library.reconcile_paths_comp import ReconcilePolicy, ReconcileResult
    from nomarr.helpers.dataclasses.library_dataclass import Library
    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.persistence.db import Database

    from .config import LibraryFacadeConfig


_AUDIO_TYPES = {
    ".flac": "audio/flac",
    ".m4a": "audio/mp4",
    ".mp4": "audio/mp4",
    ".mp3": "audio/mpeg",
    ".ogg": "audio/ogg",
    ".opus": "audio/ogg",
}


class LibrarySongsMixin:
    """Mixin providing library song operations."""

    db: Database
    cfg: LibraryFacadeConfig

    def song_seconds(self, song: SongIdentity) -> float:
        """How long the song plays; 0 when it is unknown."""
        known = self.db.library.get_song(song)
        return (known.duration_seconds or 0.0) if known is not None else 0.0

    def audio_file(self, song: SongIdentity) -> tuple[Path, str]:
        """The song's file on disk and its media type, for playback.

        Only songs Nomarr knows are served, and the path is resolved inside the
        song's library root (no traversal out of it).

        Raises:
            LookupError: the song is unknown or its file is missing.

        """
        library = self.db.library.get_library_by_uuid(song.library.library_uuid)
        if library is None or self.db.library.get_song(song) is None:
            msg = "Song not found"
            raise LookupError(msg)
        try:
            path = resolve_path_within_library(library.root_path, song.normalized_path, must_be_file=True)
        except (ValueError, OSError) as error:
            msg = "Song file not found"
            raise LookupError(msg) from error
        # Apple Lossless: browsers cannot play it, so a converted AAC copy is served instead.
        cache = Path(self.cfg.playback_cache_dir) if self.cfg.playback_cache_dir else None
        try:
            served, converted = playable_file(path, cache)
        except OSError as error:
            logger.exception("Could not prepare %s for playback", song.normalized_path)
            raise LookupError(PLAYBACK_FAILED) from error
        if converted:
            return served, TRANSCODED_MEDIA_TYPE
        suffix = path.suffix.lower()
        return path, _AUDIO_TYPES.get(suffix) or mimetypes.guess_type(path.name)[0] or "application/octet-stream"

    def _get_library_or_error(self, library: Library) -> Library:
        """Re-fetch a library by its natural identity or raise an error.

        Args:
            library: Domain ``Library`` (natural identity).

        Returns:
            The persisted domain ``Library`` value.

        Raises:
            ValueError: If the library does not exist.

        """
        result = get_library_record(self.db, library)
        if result is None:
            msg = f"Library not found: {library.name}"
            raise ValueError(msg)
        return result

    def cleanup_orphaned_tags(self) -> TagCleanupResult:
        """Delete tag definitions no song uses; returns removed_tags."""
        result = cleanup_orphaned_tags_workflow(self.db)
        return TagCleanupResult(removed_tags=result["removed_tags"])

    def get_song_tags(self, song: SongIdentity, nomarr_only: bool = False) -> FileTagsResult:
        """Get all tags for a specific song.

        Args:
            song: Semantic ``SongIdentity`` locator addressing the song.
            nomarr_only: If True, only return Nomarr-generated tags

        Returns:
            FileTagsResult DTO carrying the opaque locator, path, and tags

        Raises:
            ValueError: If song not found

        """
        # Resolve through the locator-addressed component; no integer handle or
        # path-to-ID heuristic is used.
        result = get_song_tags_with_path(self.db, song, nomarr_only=nomarr_only)
        if not result:
            msg = "Song not found"
            raise ValueError(msg)

        # Component already returns library-owned FileTag objects via the shared
        # row-to-FileTag mapper; pass them through unchanged and encode only the
        # opaque outward locator token.
        return FileTagsResult(
            file_id=encode_song_locator(song),
            path=result["path"],
            tags=result["tags"],
        )

    def reconcile_library_paths(
        self,
        library: Library,
        policy: ReconcilePolicy = "mark_invalid",
        batch_size: int = 1000,
    ) -> ReconcileResult:
        """Re-validate all library paths against current configuration.

        This checks all files in the songs table to detect paths that have
        become invalid due to config changes (library root moves, deletions, etc.).
        Useful after modifying library configurations or recovering from filesystem changes.

        Args:
            library: Domain ``Library`` (natural identity) to scope reconciliation to.
            policy: What to do with invalid paths:
                - "mark_invalid": Keep files but log warnings (default)
                - "delete_invalid": Remove only genuine config/semantic invalidity
                  (``status == "invalid_config"`` with no filesystem fact); filesystem
                  absence is reported and preserved because
                  scanner reconciliation owns absence-based deletion
            batch_size: Number of files to process per batch (default: 1000)

        Returns:
            Dict with reconciliation statistics:
                - total_files: Total files checked
                - valid_files: Files that passed validation
                - invalid_config: Files outside current library roots
                - unknown_status: Config mapping looks okay but a filesystem fact was observed
                - deleted_files: Config/semantic-invalid files removed when
                  ``policy="delete_invalid"``; filesystem-absence rows are preserved
                - errors: Validation errors

        Raises:
            ValueError: If library_root not configured or invalid policy

        Example:
            # After changing library root configuration
            result = library_service.reconcile_library_paths(
                library=library,
                policy="delete_invalid",
                batch_size=500
            )
            print(f"Cleaned up {result['deleted_files']} config-invalid files")

        """
        return reconcile_library_paths_workflow(
            db=self.db,
            library=library,
            library_root=self.cfg.library_root,
            policy=policy,
            batch_size=batch_size,
        )

    def resolve_path_within_library(
        self,
        library_root: str,
        user_path: str,
        *,
        must_exist: bool = True,
        must_be_file: bool | None = None,
    ) -> Path:
        """Resolve and validate a user path within library boundaries.

        Args:
            library_root: Library root path
            user_path: User-provided path (absolute or relative)
            must_exist: Whether path must exist on filesystem
            must_be_file: If set, whether path must be a file (True) or directory (False)

        Returns:
            Resolved absolute path

        Raises:
            ValueError: If path is outside library_root or validation fails

        """
        return resolve_path_within_library(library_root, user_path, must_exist=must_exist, must_be_file=must_be_file)

    def retry_errored_songs(
        self,
        library: Library,
        songs: list[SongIdentity] | None = None,
    ) -> RetryErroredResult:
        """Clear errored state for songs and re-queue them for discovery.

        Args:
            library: Domain ``Library`` (natural identity) to scope the operation.
            songs: Optional subset of semantic ``SongIdentity`` locators to retry.
                If None, retries all errored songs; an empty list retries none.

        Returns:
            RetryErroredResult: ``changed_songs`` (errored songs reset for retry),
            ``unchanged_songs`` (requested songs that are not errored, so left alone)
            and ``missing_songs`` (requested songs not in the library).

        Raises:
            ValueError: If library does not exist

        """
        self._get_library_or_error(library)
        errored = get_errored_song_ids(self.db, library, limit=None)
        missing = 0
        unchanged = 0
        if songs is not None:
            requested = list(dict.fromkeys(songs))
            allowed = set(requested)
            errored = [locator for locator in errored if locator in allowed]
            found = (
                {song.normalized_path for song in self.db.library.list_songs_by_identity(requested)}
                if requested
                else set()
            )
            missing = sum(1 for locator in requested if locator.normalized_path not in found)
            unchanged = len(requested) - missing - len(errored)
        if errored:
            transition_song_state(self.db, errored, STATE_ERRORED, STATE_NOT_ERRORED)
            transition_song_state(self.db, errored, STATE_PROCESSED, STATE_NOT_PROCESSED)
        return RetryErroredResult(changed_songs=len(errored), unchanged_songs=unchanged, missing_songs=missing)
