"""Library scanning operations.

This module handles:
- Starting and cancelling scans
- Scan status and history
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from nomarr.components.library import (
    get_library_scan_histories,
    resolve_library_for_scan,
)
from nomarr.components.library.library_scan_state_comp import (
    _pipeline_state_to_scan_status,
    get_pipeline_state,
    get_scan_state,
)
from nomarr.helpers.dto.library_dto import LibraryScanStatusResult, StartScanResult
from nomarr.workflows.library.validate_library_tags_wf import validate_library_tags_workflow

logger = logging.getLogger(__name__)
if TYPE_CHECKING:
    from nomarr.helpers.dataclasses.library_dataclass import Library
    from nomarr.persistence.db import Database
    from nomarr.services.pipeline_svc import LibraryPipelineService

    from .config import LibraryFacadeConfig


class LibraryScanMixin:
    """Scans: start, cancel and repair run as pipeline jobs; status and validation run here."""

    cfg: LibraryFacadeConfig
    db: Database
    pipeline: LibraryPipelineService

    def start_quick_scan(self, library: Library) -> StartScanResult:
        """Start an incremental scan job.

        Raises:
            LibraryOperationConflict: The library is already scanning or writing.

        """
        resolve_library_for_scan(self.db, library)
        return self.pipeline.start_scan(library)

    def start_full_scan(self, library: Library, skip_validation_autorepair: bool = False) -> StartScanResult:
        """Start a full scan job (see ``start_quick_scan`` for errors)."""
        resolve_library_for_scan(self.db, library)
        return self.pipeline.start_scan(library, full=True, skip_validation_autorepair=skip_validation_autorepair)

    def cancel_scan(self, library: Library) -> bool:
        """Signal a library's running scan to stop. Returns whether one was running."""
        return self.pipeline.cancel_scan(library)

    def repair_library_tags(self, library: Library) -> StartScanResult:
        """Re-extract every song's tags: mark all songs not-hydrated and start a full scan."""
        resolve_library_for_scan(self.db, library)
        return self.pipeline.repair_tags(library)

    def get_status(self, library: Library | None = None) -> LibraryScanStatusResult:
        """Get current library scan status.

        Args:
            library: Optional ``Library`` (natural identity) to check scan status for.

        Returns:
            LibraryScanStatusResult with configured, library_path, enabled, scan_status, progress, total

        """
        if not self.cfg.library_root:
            return LibraryScanStatusResult(
                configured=False,
                library_path=None,
                enabled=False,
            )
        if library is None:
            return LibraryScanStatusResult(
                configured=True,
                library_path=self.cfg.library_root,
                enabled=True,
            )
        resolve_library_for_scan(self.db, library)  # Validate library exists
        scan_state = get_scan_state(self.db, library)
        try:
            pipeline_state = get_pipeline_state(self.db, library)
        except ValueError:
            pipeline_state = None
        scan_status = _pipeline_state_to_scan_status(pipeline_state, scan_state)
        scan_progress = 0 if scan_state is None else int(scan_state.files_processed or 0)
        scan_total = 0 if scan_state is None else int(scan_state.files_found or 0)
        scanned_at = None if scan_state is None else scan_state.finished_at
        scan_error = None if scan_state is None else scan_state.error
        enabled = True
        return LibraryScanStatusResult(
            configured=True,
            library_path=self.cfg.library_root,
            enabled=enabled,
            scan_status=scan_status,
            scan_progress=scan_progress,
            scan_total=scan_total,
            scanned_at=scanned_at,
            scan_error=scan_error,
        )

    def get_scan_history(self, limit: int = 100) -> list[dict[str, Any]]:
        """Get recent library scan history from library records.

        Note: Queue-based job history removed in favor of library.scanned_at field.
        Returns simplified scan info from library records.

        Args:
            limit: Maximum number of libraries to return

        Returns:
            List of scan info dicts with library_id (natural name), name, scanned_at, scan_status

        """
        return get_library_scan_histories(self.db, limit=limit)

    def validate_library_tags(
        self,
        library: Library,
        auto_repair: bool = True,
    ) -> dict[str, Any]:
        """Validate tag completeness for files in a library.

        Checks that every file marked as tagged has edges for all discovered
        ML heads.  Incomplete files are optionally repaired by marking them
        back to the ``not_written`` state so discovery workers reprocess them.

        Args:
            library: Domain ``Library`` (natural identity) to validate.
            auto_repair: If True, mark incomplete files for re-tagging

        Returns:
            Validation summary dict (files_checked, incomplete_files, etc.)

        """
        resolve_library_for_scan(self.db, library)
        return validate_library_tags_workflow(
            db=self.db,
            models_dir=self.cfg.models_dir,
            library=library,
            namespace=self.cfg.namespace,
            auto_repair=auto_repair,
        )
