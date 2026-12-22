"""File tag I/O and tag-write job operations for TaggingFacade.

The tag-write job runs in the pipeline service; this mixin exposes it.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Literal

from nomarr.helpers.dataclasses.song_tag_dataclass import (
    NomTagCleanPreview,
    NomTagCleanResult,
    is_nomarr_owned_tag,
)
from nomarr.helpers.exceptions import LibraryOperationConflict
from nomarr.workflows.library.file_tags_io_wf import read_file_tags_workflow, remove_file_tags_workflow

if TYPE_CHECKING:
    from nomarr.helpers.dataclasses.library_dataclass import Library
    from nomarr.helpers.dto.tagging_dto import FileTagsRemovalResult
    from nomarr.persistence.db import Database
    from nomarr.services.pipeline_svc import LibraryPipelineService


class TaggingWriteMixin:
    """Read and remove file tags directly; write library tags as a pipeline job."""

    db: Database
    _pipeline: LibraryPipelineService

    def read_file_tags(self, path: str, namespace: str) -> dict[str, Any]:
        """Read one audio file's tags in ``namespace``."""
        return read_file_tags_workflow(db=self.db, path=path, namespace=namespace)

    def remove_file_tags(self, path: str, namespace: str) -> FileTagsRemovalResult:
        """Remove one audio file's tags in ``namespace``; the result carries removed_tags."""
        return remove_file_tags_workflow(db=self.db, path=path, namespace=namespace)

    def start_write_tags_background(
        self, library: Library, requested_mode: Literal["none", "files", "database"] = "none"
    ) -> str:
        """Start the library's tag-write job and return its task id.

        Raises:
            LibraryOperationConflict: The library cannot write right now.
            ValueError: A tag-write job is already running for the library.

        """
        return self._pipeline.start_write(library, requested_mode)

    def preview_clean_nom_tags(self) -> NomTagCleanPreview:
        """How many ``nom:`` tag assignments (and songs) a clean would remove."""
        assignments, songs = self.db.library.count_unowned_namespace_tags("nom", is_nomarr_owned_tag)
        return NomTagCleanPreview(assignments=assignments, songs=songs)

    def clean_nom_tags(self) -> NomTagCleanResult:
        """Remove ``nom:`` tags Nomarr did not generate and queue those files for rewrite.

        Nomarr writes only the mood tiers and its head scores. Other ``nom:`` tags were imported
        from files by older Nomarr versions (including the old ``nom:source`` /
        ``nom:reacquire`` conversion tags and ``nom:isrc``). Affected songs are marked for a
        tag rewrite, which clears the ``nom:`` namespace in the file; auto-write libraries
        start it now, others on their next tag write.

        Raises:
            LibraryOperationConflict: A library is writing tags right now.

        """
        libraries = self.db.library.list_libraries()
        writing = [library for library in libraries if self._pipeline.is_write_running(library)]
        if writing:
            raise LibraryOperationConflict("clean_nom_tags", scan_state="unknown", tag_write_state="writing")
        result = self.db.library.remove_unowned_namespace_tags("nom", is_nomarr_owned_tag)
        if result.changed_songs:
            for library in libraries:
                if library.library_auto_write and library.file_write_mode != "none":
                    self._pipeline.handle_auto_write_enabled(library)
        return result

    def get_reconcile_status(self, library: Library) -> dict[str, Any]:
        """Pending tag writes and the latest tag-write job outcome for a library."""
        return self._pipeline.get_write_status(library)
