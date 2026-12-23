"""Library administration - CRUD operations for library management.

This module handles:
- Library configuration checks
- Library CRUD (create, read, update, delete)
- Clearing library data
"""

from __future__ import annotations

import logging
import threading
from contextlib import contextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

from nomarr.components.library.library_admin_comp import (
    clear_library_data,
    create_library,
    delete_library,
    resolve_library_root,
    update_library_root,
)
from nomarr.components.library.library_records_comp import (
    get_library_by_name as component_get_library_by_name,
)
from nomarr.components.library.library_records_comp import (
    get_library_record,
    list_all_libraries,
    update_library_record,
)
from nomarr.components.library.library_scan_file_ops_comp import cleanup_stale_folders
from nomarr.components.library.update_library_metadata_comp import UpdateLibraryMetadataComp
from nomarr.components.tagging.external_change_comp import EXTERNAL_CHANGES
from nomarr.helpers.constants.pipeline_states import SCAN_IN_PROGRESS, WRITE_IN_PROGRESS
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.exceptions import DuplicateEntityError, LibraryOperationConflict

if TYPE_CHECKING:
    from collections.abc import Iterator

    from nomarr.helpers.dataclasses.library_dataclass import Library
    from nomarr.persistence.db import Database
    from nomarr.services.file_watcher_svc import FileWatcherService
    from nomarr.services.library_map_svc import LibraryMapService
    from nomarr.services.pipeline_svc import LibraryPipelineService
    from nomarr.services.section_index_svc import SectionIndexService
    from nomarr.services.sound_neighbour_svc import SoundNeighbourService
    from nomarr.services.text_search_svc import TextSearchService
    from nomarr.services.worker_system_svc import WorkerSystemService
    from nomarr.services.workers.tag_extraction_worker import TagExtractionWorker

    from .config import LibraryFacadeConfig


# Maximum seconds to wait for library-scoped background tasks (scan, tag-write)
# to quiesce before rejecting deletion.
_QUIESCE_TIMEOUT_SECONDS = 60.0

# One clear or delete at a time: two overlapping would each stop and restart the same workers,
# so one could restart them while the other is still wiping data.
_destructive_maintenance = threading.Lock()


logger = logging.getLogger(__name__)


@dataclass
class LibraryDataServices:
    """Services that produce or cache library data, outside the pipeline jobs.

    A library clear or removal stops them first and clears what they hold after,
    so nothing they computed from the old songs survives. The app fills these in
    once the services exist; any left ``None`` are skipped.
    """

    ml_workers: WorkerSystemService | None = None
    tag_worker: TagExtractionWorker | None = None
    section_index: SectionIndexService | None = None
    sound_neighbours: SoundNeighbourService | None = None
    library_map: LibraryMapService | None = None
    text_search: TextSearchService | None = None


class LibraryAdminMixin:
    """Mixin providing library administration methods."""

    # Attributes provided by composed class (LibraryFacade)
    cfg: LibraryFacadeConfig
    db: Database
    file_watcher_service: FileWatcherService | None
    pipeline: LibraryPipelineService
    data_services: LibraryDataServices

    def get_library_by_name(self, name: str) -> Library | None:
        """Resolve a library by its natural name.

        This is the ONLY name resolver above persistence. It delegates to the
        natural-name component (``library_records_comp.get_library_by_name``).
        The interface adapter  resolves a decoded wire name exactly once
        via this method before invoking any other service method; services never
        perform wire-ID decoding or an integer-to-library lookup.

        Args:
            name: Natural library name.

        Returns:
            The matching domain ``Library``, or ``None`` when no such library exists.

        """
        return component_get_library_by_name(self.db, name)

    def get_library_by_uuid(self, library_uuid: str) -> Library | None:
        """Resolve a library by its immutable ``library_uuid`` identity (ADR-048).

        This is the owning-service helper the interface layer uses to resolve a
        decoded SongLocator ``library_uuid`` to its complete ``Library`` (current
        name/root_path metadata). It never interprets the UUID as an integer
        ``libraries.id``.

        Args:
            library_uuid: Concrete ``libraries.library_uuid`` value.

        Returns:
            The matching domain ``Library``, or ``None`` when absent.

        """
        return self.db.library.get_library_by_uuid(library_uuid)

    def build_song_locator(self, library_uuid: str, normalized_path: str) -> SongIdentity:
        """Build a UUID-bearing ``SongIdentity`` locator from a decoded token.

        Reconstructs the complete ``LibraryIdentity`` from the current persisted
        library row (name/root_path are compare=False/hash=False metadata) and
        returns the request-scoped locator. Interface routes call this once after
        :func:`decode_song_locator_or_400`; a missing library is a 404 at the
        route, not a format error.

        Args:
            library_uuid: Concrete ``libraries.library_uuid`` value.
            normalized_path: Canonical library-relative normalized path.

        Returns:
            The UUID-bearing ``SongIdentity`` locator.

        Raises:
            ValueError: If no library exists with ``library_uuid``, or the
                resolved library has no persisted ``library_uuid``, or no song
                exists at ``normalized_path`` within it.

        """
        library = self.db.library.get_library_by_uuid(library_uuid)
        if library is None:
            msg = f"Unknown library_uuid: {library_uuid}"
            raise ValueError(msg)
        stored_uuid = library.library_uuid
        if stored_uuid is None:
            msg = f"Library {library_uuid} has no persisted library_uuid"
            raise ValueError(msg)
        identity = LibraryIdentity(
            library_uuid=stored_uuid,
            name=library.name,
            root_path=library.root_path,
        )
        locator = SongIdentity(library=identity, normalized_path=normalized_path)
        if self.db.library.get_song(locator) is None:
            msg = f"Unknown song path for library_uuid: {library_uuid}"
            raise ValueError(msg)
        return locator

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

    def list_libraries(self, enabled_only: bool = False) -> list[Library]:
        """List all configured libraries as domain ``Library`` values.

        Args:
            enabled_only: Only return enabled libraries.

        Returns:
            List of domain ``Library`` values. Transport projections are built
            by the interface adapter ; per-library file/folder counts are
            exposed via ``LibraryFacade.get_library_counts`` (mechanism A).
            Services no longer construct ``LibraryDict`` or expose generated ids.

        """
        libraries = list_all_libraries(self.db)
        if enabled_only:
            libraries = [lib for lib in libraries if lib.is_enabled]
        return libraries

    def get_library(self, library: Library) -> Library:
        """Get a library by its natural identity.

        Args:
            library: Domain ``Library`` (natural identity).

        Returns:
            The persisted domain ``Library`` value.

        Raises:
            ValueError: If library not found.

        """
        return self._get_library_or_error(library)

    def create_library(
        self,
        name: str | None,
        root_path: str,
        is_enabled: bool = True,
        watch_mode: str = "off",
        file_write_mode: str = "full",
        library_auto_write: bool = False,
    ) -> Library:
        """Create a new library record and return the domain ``Library``.

        Creates the library record. Per-backbone vector collections are
        created once during schema setup (not per-library), so no vector
        provisioning is needed here.

        Args:
            name: Optional display name for the library.
            root_path: Filesystem root path for the library.
            is_enabled: Whether the library starts enabled.
            watch_mode: Watch mode to store on the library.
            file_write_mode: File write mode to store on the library.
            library_auto_write: Whether to enable automatic tag writing for the library.

        Returns:
            The persisted domain ``Library`` value for the created library.

        Raises:
            ValueError: The name contains ``/`` or ``%``, or is taken, or the path is not usable.

        """
        if name and name.strip():  # a blank name is made from the folder's
            self._require_usable_name(name)
        library = create_library(
            db=self.db,
            base_library_root=self.cfg.library_root,
            name=name,
            root_path=root_path,
            is_enabled=is_enabled,
            watch_mode=watch_mode,
            file_write_mode=file_write_mode,
            library_auto_write=library_auto_write,
        )
        self._sync_watchers()
        return library

    def update_library_root(self, library: Library, root_path: str) -> Library:
        """Update a library's root path.

        Args:
            library: Domain ``Library`` (natural identity).
            root_path: New filesystem root path.

        Returns:
            The updated domain ``Library`` value.

        Raises:
            LibraryOperationConflict: A scan or tag write is running for the library.

        """
        self._refuse_root_change_while_busy(library)
        update_library_root(
            db=self.db,
            base_library_root=self.cfg.library_root,
            library=library,
            root_path=root_path,
        )
        self._forget_folder_cache(library)
        self._sync_watchers()
        return self._get_library_or_error(library)

    def update_library(
        self,
        library: Library,
        *,
        name: str | None = None,
        root_path: str | None = None,
        is_enabled: bool | None = None,
        watch_mode: str | None = None,
        file_write_mode: str | None = None,
        library_auto_write: bool | None = None,
    ) -> Library:
        """Update library properties.

        Args:
            library: Domain ``Library`` (natural identity).
            name: New display name (optional).
            root_path: New filesystem root path (optional).
            is_enabled: New enabled state (optional).
            watch_mode: New watch mode ('off', 'event', or 'poll') (optional).
            file_write_mode: New tag write mode ('none', 'minimal', or 'full') (optional).
            library_auto_write: New auto-write setting (optional).

        Returns:
            The updated domain ``Library`` value.

        Raises:
            ValueError: The library does not exist, or a new name is blank.
            LibraryOperationConflict: A root change is asked for while a scan or tag write
                runs, or a write-mode change while a tag write runs. Nothing is changed then.

        """
        # Validate library exists
        self._get_library_or_error(library)
        self._require_usable_name(name)

        # Refuse before the first change, so a refused request changes nothing.
        if root_path is not None:
            self._refuse_root_change_while_busy(library)
        if file_write_mode is not None:
            state = self.db.library.get_pipeline_state(library)
            if state.tag_write_state == WRITE_IN_PROGRESS:
                raise LibraryOperationConflict(
                    "write_mode", scan_state=state.scan_state, tag_write_state=state.tag_write_state
                )

        normalized_root_path = None
        if root_path is not None:
            normalized_root_path = resolve_library_root(self.db, self.cfg.library_root, library, root_path)

        if normalized_root_path is not None:
            try:
                update_library_record(
                    self.db,
                    library,
                    name=name,
                    root_path=normalized_root_path,
                    is_enabled=is_enabled,
                    watch_mode=watch_mode,
                    library_auto_write=library_auto_write,
                )
            except DuplicateEntityError as error:
                raise ValueError(f"Library name already exists: {name}") from error
            if normalized_root_path != library.root_path:
                self._forget_folder_cache(library)
        elif name is not None or is_enabled is not None or watch_mode is not None or library_auto_write is not None:
            self.update_library_metadata(
                library,
                name=name,
                is_enabled=is_enabled,
                watch_mode=watch_mode,
                library_auto_write=library_auto_write,
            )

        # A write-mode change is a lifecycle transition, not an ordinary metadata
        # field: it must invalidate written tags coherently and serialize against
        # active tag writes, so it is routed through its own atomic intent.
        if file_write_mode is not None:
            self.update_write_mode(library, file_write_mode)

        self._sync_watchers()
        return self.get_library(library)

    def _forget_folder_cache(self, library: Library) -> None:
        """Drop the library's folder cache after its root moved.

        Songs keep the absolute paths they were stored with, and only a walk of a folder
        rewrites them. A quick scan skips every folder whose cached time and count still match,
        so with the cache kept it would leave every song under the old root.
        """
        cleanup_stale_folders(self.db, library, set())

    @staticmethod
    def _require_usable_name(name: str | None) -> None:
        """A library is addressed by its name in every URL, so a name no URL can carry would lock it out."""
        if name is None:
            return
        if not name.strip():
            msg = "Library name must not be empty"
            raise ValueError(msg)
        if "/" in name or "%" in name:
            msg = "Library name must not contain / or %"
            raise ValueError(msg)

    def _refuse_root_change_while_busy(self, library: Library) -> None:
        """Refuse a root change while a scan or tag write runs against the old root."""
        state = self.db.library.get_pipeline_state(library)
        if state.scan_state == SCAN_IN_PROGRESS or state.tag_write_state == WRITE_IN_PROGRESS:
            raise LibraryOperationConflict(
                "root_path", scan_state=state.scan_state, tag_write_state=state.tag_write_state
            )

    def update_write_mode(self, library: Library, file_write_mode: str) -> int:
        """Change a library's write mode and mark affected tags for reconciliation.

        The mode change and the ``tags_current`` → ``tags_not_fresh`` transition
        are owned by one atomic persistence intent: a failed attempt leaves both
        the previous mode and the previous freshness state intact. An admitted
        tag write is serialized against the change and surfaces as
        ``LibraryOperationConflict`` rather than being silently overwritten.

        Args:
            library: Domain ``Library`` (natural identity).
            file_write_mode: New tag write mode ('none', 'minimal', or 'full').

        Returns:
            Number of songs marked for reconciliation.

        """
        return self.db.library.change_write_mode(library, file_write_mode)

    def delete_library(self, library: Library) -> bool:
        """Stop all library-scoped work and delete the library.

        Coordinated lifecycle: stops the file watcher, cooperatively cancels and
        joins the library's scan and tag-write background tasks, verifies
        quiescence, then removes the library's persistence state. Rejects
        deletion if any library-scoped task refuses to quiesce.

        Args:
            library: Domain ``Library`` (natural identity) to delete.

        Returns:
            True if the library was deleted, False if it was not found.

        Raises:
            RuntimeError: If library-scoped work cannot be quiesced within the
                configured timeout.

        Note:
            The watcher service keys observers by ``str``; the natural
            ``Library.name`` is used as the watcher key. The watcher service
            internals still refer to the key as a "library database ID" and need
            a natural-name pass .

        """
        with self._all_library_work_stopped():
            self.pipeline.quiesce_library(library, _QUIESCE_TIMEOUT_SECONDS)
            deleted = delete_library(db=self.db, library=library)
            if deleted:
                self._forget_derived_library_data()
        return deleted

    def _sync_watchers(self) -> None:
        """Bring file watchers in line with library settings after a change."""
        if self.file_watcher_service is None:
            return
        try:
            self.file_watcher_service.sync_watchers()
        except Exception:
            logger.exception("Failed to sync file watchers after a library change")

    def update_library_metadata(
        self,
        library: Library,
        *,
        name: str | None = None,
        is_enabled: bool | None = None,
        watch_mode: str | None = None,
        library_auto_write: bool | None = None,
    ) -> Library:
        """Update library metadata fields.

        Only the provided keyword arguments are updated; omitted fields are
        left unchanged. Delegates to the ``UpdateLibraryMetadataComp``
        component for persistence. Write mode is deliberately excluded: changes
        to it go through ``update_write_mode`` so the mode and tag freshness
        stay coherent.

        Args:
            library: Domain ``Library`` (natural identity) to update.
            name: Optional new display name for the library.
            is_enabled: Optionally enable or disable the library.
            watch_mode: Optional watch mode (e.g. ``"polling"``, ``"inotify"``).
            library_auto_write: When True, tags are written automatically after
                ML processing completes.

        Returns:
            The updated domain ``Library`` value.

        Raises:
            ValueError: If the library does not exist.

        """
        self._get_library_or_error(library)
        self._require_usable_name(name)
        UpdateLibraryMetadataComp(self.db).update(
            library,
            name=name,
            is_enabled=is_enabled,
            watch_mode=watch_mode,
            library_auto_write=library_auto_write,
        )

        return self._get_library_or_error(library)

    def clear_library_data(self) -> None:
        """Stop all library work, then clear every library's data, keeping the libraries' configuration.

        Stops the file watchers, ML and tag-reading workers, index builds and every
        pipeline job (scans, tag writes, format jobs, calibration), wipes songs,
        tags, vectors, scans, pipeline states and calibration, forgets every cache
        built from them, then starts the watchers and workers again. Intended for a
        full re-import.

        Raises:
            ValueError: No library root is configured.
            RuntimeError: Some work did not stop in time; nothing was cleared.

        """
        if not self.cfg.library_root:
            msg = "Library root not configured"
            raise ValueError(msg)
        with self._all_library_work_stopped():
            self.pipeline.stop_all_jobs(_QUIESCE_TIMEOUT_SECONDS)
            clear_library_data(db=self.db)
            self._forget_derived_library_data()

    @contextmanager
    def _all_library_work_stopped(self) -> Iterator[None]:
        """Stop the work outside the pipeline jobs, and start it again afterwards whatever happens.

        Raises:
            RuntimeError: Another library clear or delete is already running.

        """
        if not _destructive_maintenance.acquire(blocking=False):
            msg = "Another library clear or delete is already running"
            raise RuntimeError(msg)
        try:
            with self._work_stopped():
                yield
        finally:
            _destructive_maintenance.release()

    @contextmanager
    def _work_stopped(self) -> Iterator[None]:
        services = self.data_services
        ml_workers_were_running = services.ml_workers is not None and services.ml_workers.is_running()
        try:
            if services.text_search is not None:
                services.text_search.pause()  # before its run is stopped: no start slips in meanwhile
            if self.file_watcher_service is not None:
                self.file_watcher_service.stop_all()
            if services.ml_workers is not None and ml_workers_were_running:
                services.ml_workers.stop_all_workers()
            if services.tag_worker is not None and not services.tag_worker.pause(_QUIESCE_TIMEOUT_SECONDS):
                msg = "Tag reading is still running"
                raise RuntimeError(msg)
            for name, index in (
                ("section index", services.section_index),
                ("sound index", services.sound_neighbours),
                ("library map", services.library_map),
                ("song vector backfill", services.text_search),
            ):
                if index is not None and not index.stop_and_wait(_QUIESCE_TIMEOUT_SECONDS):
                    msg = f"The {name} build is still running"
                    raise RuntimeError(msg)
            yield
        finally:
            if services.tag_worker is not None:
                services.tag_worker.resume()
            if services.text_search is not None:
                services.text_search.resume()
            if services.ml_workers is not None and ml_workers_were_running:
                services.ml_workers.start_all_workers()
            self._sync_watchers()

    def _forget_derived_library_data(self) -> None:
        """Drop everything held outside the database that was built from songs now gone."""
        services = self.data_services
        if services.section_index is not None:
            services.section_index.discard()
        if services.sound_neighbours is not None:
            services.sound_neighbours.discard()
        if services.library_map is not None:
            services.library_map.discard()
        if services.text_search is not None:
            services.text_search.discard()
        EXTERNAL_CHANGES.clear()
        self.pipeline.forget_job_results()
