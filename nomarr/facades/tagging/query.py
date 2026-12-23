"""Tag query and lookup operations for TaggingFacade."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any, Literal, cast

from nomarr.components.library.library_records_comp import list_all_libraries
from nomarr.components.library.library_song_query_comp import (
    count_songs_by_tag,
    locators_for_carriers,
    search_songs_by_tag,
)
from nomarr.components.library.reconciliation_comp import count_files_needing_reconciliation
from nomarr.components.library.search_files_comp import get_unique_tag_values
from nomarr.components.library.song_query_types import TaggedSong, TagMatchedSong
from nomarr.components.tagging.external_change_comp import EXTERNAL_CHANGES
from nomarr.components.tagging.tag_query_comp import (
    count_songs_for_tag,
    count_tags_by_name,
    get_tag_songs_with_metadata,
    get_unique_mood_values,
    list_tags_by_name,
)
from nomarr.components.tagging.tag_stats_comp import get_unique_names
from nomarr.helpers.dto.library_dto import (
    LibrarySongWithTags,
    SearchFilesResult,
    TagCleanupResult,
    UniqueTagKeysResult,
)
from nomarr.helpers.dto.tag_curation_dto import CommitResult, TagListResult, TagSongItem, TagValueItem
from nomarr.helpers.exceptions import LibraryOperationConflict, TagNotFoundError
from nomarr.helpers.song_locator_codec import encode_song_locator
from nomarr.workflows.library.cleanup_orphaned_tags_wf import cleanup_orphaned_tags_workflow

logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from collections.abc import Sequence

    from nomarr.helpers.dataclasses.library_dataclass import Library
    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.helpers.dataclasses.song_dataclass import Song
    from nomarr.helpers.dataclasses.song_tag_dataclass import TagRef
    from nomarr.persistence.db import Database
    from nomarr.services.pipeline_svc import LibraryPipelineService


class TaggingQueryMixin:
    """Mixin providing tag query methods."""

    db: Database
    _pipeline: LibraryPipelineService

    def list_tag_values(
        self,
        name: str | None = None,
        prefix: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> TagListResult:
        """List tag values most used first, with pagination, optionally filtered by name and prefix.

        Args:
            name: Tag name to filter by (e.g., "genre"). None = all names.
            prefix: Substring search on tag value.
            limit: Max results per page.
            offset: Pagination offset.

        Returns:
            TagListResult with tags list and total count.

        """
        raw_tags = list_tags_by_name(self.db, name=name, limit=limit, offset=offset, search=prefix, sort_by_count=True)
        total = count_tags_by_name(self.db, name=name, search=prefix)

        tags: list[TagValueItem] = [
            TagValueItem(
                id=t["id"],
                name=t["name"],
                value=str(t["value"]),
                raw_value=t["value"],
                namespace=t.get("namespace", "default"),
                song_count=t.get("song_count", 0),
            )
            for t in raw_tags
        ]
        return TagListResult(tags=tags, total=total)

    def get_tag_songs(
        self,
        identity: TagRef,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        """Get songs linked to a tag with metadata.

        Args:
            identity: Complete natural tag identity (``TagRef``). The interface
                decodes an opaque handle to ``TagRef`` before calling.
            limit: Max results
            offset: Pagination offset

        Returns:
            Dict with songs list and total count.

        """
        if self.db.library.get_tag(identity) is None:
            msg = "Tag not found"
            raise TagNotFoundError(msg)
        raw_songs = get_tag_songs_with_metadata(self.db, identity, limit=limit, offset=offset)
        total = count_songs_for_tag(self.db, identity)

        songs: list[TagSongItem] = [
            TagSongItem(
                file_id=s["file_id"],
                title=s.get("title", ""),
                artist=s.get("artist", ""),
                album=s.get("album", ""),
                path=s.get("path", ""),
            )
            for s in raw_songs
        ]
        return {"songs": songs, "total": total}

    def get_pending_commit_count(self) -> int:
        """Count files with pending tag writes.

        Returns:
            Number of files whose database tags have not yet been written to the audio file:
            not written, or written with tags that are no longer fresh (a cleaned namespace,
            an applied calibration, a changed write mode). The write job takes the same files.

        """
        return self._pending_writes(list_all_libraries(self.db))

    def _pending_writes(self, libraries: Sequence[Library]) -> int:
        return sum(count_files_needing_reconciliation(self.db, library) for library in libraries)

    def count_changed_on_disk(self) -> int:
        """Files with pending writes that another app changed after Nomarr read them.

        Nomarr writes none of them without a decision (``commit_pending_tags``
        with ``requested_mode`` "files" or "database"). Counted as write runs
        find them, so 0 until a write run has looked since the last restart.
        """
        return EXTERNAL_CHANGES.count()

    def commit_pending_tags(
        self, library: Library | None = None, requested_mode: Literal["none", "files", "database"] = "none"
    ) -> CommitResult:
        """Commit pending tag writes by writing tags for affected libraries.

        Args:
            library: Optional domain ``Library`` (natural identity) to scope.
                If None, finds libraries with pending files.
            requested_mode: What to do with files another app changed since
                Nomarr read them: "none" leaves them, "files" writes Nomarr's
                tags over them, "database" takes the files' tags.

        Returns:
            CommitResult with started flag and pending file count.

        """
        # Natural-name threading keeps the library identity semantic.
        # curation.py is under concurrent edit; preserve adjacent hunks.
        libraries = [library] if library is not None else list_all_libraries(self.db)
        pending = self._pending_writes(libraries)
        if pending == 0:
            return CommitResult(started=False, pending_files=0)

        for lib in libraries:
            try:
                self._pipeline.start_write(lib, requested_mode)
            except (LibraryOperationConflict, ValueError) as e:
                logger.info("Tag write for library %s not started: %s", lib.name, e)

        return CommitResult(started=True, pending_files=pending)

    def get_unique_tag_keys(self, nomarr_only: bool = False) -> UniqueTagKeysResult:
        """Get all unique tag keys across the library.

        Args:
            nomarr_only: If True, only return Nomarr-generated tag keys.

        Returns:
            UniqueTagKeysResult DTO with tag_keys list and total count.

        """
        keys = get_unique_names(self.db, nomarr_only)
        return UniqueTagKeysResult(tag_keys=keys, count=len(keys), calibration=None, library_id=None)

    def _tagged_song_dtos(self, carriers: Sequence[TaggedSong | TagMatchedSong]) -> list[LibrarySongWithTags]:
        """Project carriers to song DTOs, resolving every locator in one batch."""
        locators = locators_for_carriers(self.db, carriers)
        return [self._tagged_song_dto(carrier, locator) for carrier, locator in zip(carriers, locators, strict=True)]

    def _tagged_song_dto(
        self, carrier: TaggedSong | TagMatchedSong, locator: SongIdentity | None
    ) -> LibrarySongWithTags:
        """Project a typed tag-search carrier to a locator-addressed song DTO.

        Mirrors the already-migrated ``LibraryQueryMixin._tagged_song_dto``: the
        carrier's semantic ``Song`` is projected to its public ``SongIdentity``
        locator and ``file_id`` carries the opaque ``nom1`` token. Matched songs
        carry no sealed tag payload, so ``tags`` is always empty here.
        """
        if locator is None:
            raise ValueError("Unable to resolve song locator for tag-search projection")
        song: Song = carrier.song
        return LibrarySongWithTags(
            file_id=encode_song_locator(locator),
            path=song.path,
            library_uuid=locator.library.library_uuid,
            file_size=song.file_size,
            modified_time=song.modified_time,
            duration_seconds=song.duration_seconds,
            artist=cast("str | None", carrier.metadata.get("artist")),
            album=cast("str | None", carrier.metadata.get("album")),
            title=cast("str | None", carrier.metadata.get("title")),
            calibration_version=song.calibration_hash,
            scanned_at=song.scanned_at,
            last_tagged_at=song.last_tagged_at,
            tagged=song.tagged,
            tagged_version=None,
            skip_auto_tag=False,
            created_at=str(song.created_at),
            updated_at=None,
            tags=list(carrier.tags) if isinstance(carrier, TaggedSong) else [],
        )

    def get_unique_tag_values(self, tag_key: str) -> UniqueTagKeysResult:
        """Get all unique values for a specific tag key.

        Args:
            tag_key: Tag key to query (e.g., "genre", "nom:mood-strict").

        Returns:
            UniqueTagKeysResult DTO with tag_keys list and total count.

        """
        values = get_unique_tag_values(self.db, tag_key)
        return UniqueTagKeysResult(tag_keys=values, count=len(values), calibration=None, library_id=None)

    def get_unique_mood_values(self, mood_tier: str = "mood-strict", limit: int = 100) -> UniqueTagKeysResult:
        """Get unique individual mood values extracted from tuple string tags.

        Args:
            mood_tier: Mood tier to filter by (e.g., "mood-strict", "mood-broad").
            limit: Maximum number of results to return.

        Returns:
            UniqueTagKeysResult DTO with tag_keys list and total count.

        """
        values = get_unique_mood_values(self.db, mood_tier=mood_tier, limit=limit)
        return UniqueTagKeysResult(tag_keys=values, count=len(values), calibration=None, library_id=None)

    def cleanup_orphaned_tags(self) -> TagCleanupResult:
        """Delete tag definitions no song uses; returns removed_tags."""
        result = cleanup_orphaned_tags_workflow(self.db)
        return TagCleanupResult(removed_tags=result["removed_tags"])

    def search_songs_by_tag(
        self,
        tag_key: str,
        target_value: float | str,
        limit: int = 100,
        offset: int = 0,
    ) -> SearchFilesResult:
        """Search files by tag value with distance sorting (float) or exact match (string).

        Args:
            tag_key: Tag key to search (e.g., "nom:bpm", "genre")
            target_value: Target value (float for distance sort, string for exact match)
            limit: Maximum number of results
            offset: Pagination offset

        Returns:
            SearchFilesResult with matched files

        """
        files = search_songs_by_tag(self.db, tag_key, target_value, limit, offset)
        total = count_songs_by_tag(self.db, tag_key, target_value)
        files_with_tags = self._tagged_song_dtos(files)
        return SearchFilesResult(songs=files_with_tags, total=total, limit=limit, offset=offset)
