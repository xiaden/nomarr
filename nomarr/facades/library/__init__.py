"""Library service package.

This package provides a modular LibraryFacade composed from focused mixins:
- LibraryAdminMixin: Library CRUD, configuration, and data management
- LibraryScanMixin: Scanning operations, status, and history
- LibraryQueryMixin: Statistics, search, and tag discovery
- LibrarySongsMixin: Song tag operations and path handling
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from nomarr.persistence.db import Database
    from nomarr.services.file_watcher_svc import FileWatcherService
    from nomarr.services.pipeline_svc import LibraryPipelineService

from .admin import LibraryAdminMixin, LibraryDataServices
from .config import LibraryFacadeConfig
from .query import LibraryQueryMixin
from .scan import LibraryScanMixin
from .songs import LibrarySongsMixin


class LibraryFacade(LibraryAdminMixin, LibraryScanMixin, LibraryQueryMixin, LibrarySongsMixin):
    """Unified library management service.

    This service composes functionality from multiple focused mixins:
    - Admin: Library CRUD, configuration checks, clear data
    - Scan: Scanning operations, status, history
    - Query: Statistics, search, tag discovery
    - Songs: Song tag operations, reconciliation, path resolution

    Usage:
        db = Database(...)
        cfg = LibraryFacadeConfig(namespace="nom", tagger_version="abc123def456", library_root="/music")
        service = LibraryFacade(db=db, cfg=cfg)

        # Admin operations
        libraries = service.list_libraries()
        service.create_library(name="Main", path="/music")

        # Scan operations (natural-name identity; resolve the Library once)
        library = service.get_library_by_name("Main")
        service.start_quick_scan(library)
        service.start_full_scan(library)
        status = service.get_status(library)

        # Query operations
        stats = service.get_library_stats()
        files = service.search_files(SearchFilesQuery(query_text="rock"))

        # Song operations (locator-addressed semantic SongIdentity)
        song = SongIdentity(
            library=LibraryIdentity(library_uuid="6313b0d3-d270-47a8-9e0d-21e8255107e3"),
            normalized_path="Artist/Album/Track.flac",
        )
        tags = service.get_song_tags(song=song)
        service.cleanup_orphaned_tags()
    """

    def __init__(
        self,
        cfg: LibraryFacadeConfig,
        db: Database,
        pipeline: LibraryPipelineService,
        file_watcher_service: FileWatcherService | None = None,
    ) -> None:
        """Initialize LibraryFacade.

        Args:
            cfg: Service configuration (namespace, library_root)
            db: Database instance
            pipeline: Pipeline service that runs the library's background jobs
            file_watcher_service: Optional file watcher service for library lifecycle orchestration

        """
        self.cfg = cfg
        self.db = db
        self.pipeline = pipeline
        self.file_watcher_service = file_watcher_service
        self.data_services = LibraryDataServices()


__all__ = ["LibraryDataServices", "LibraryFacade", "LibraryFacadeConfig"]
