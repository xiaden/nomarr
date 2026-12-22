"""DTOs for library-related operations.

Cross-layer data contracts for library service operations (used by services and interfaces).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal, TypedDict


class ReconcileResult(TypedDict):
    """Statistics from library path reconciliation operation."""

    total_files: int
    valid_files: int
    invalid_config: int
    unknown_status: int
    deleted_files: int
    errors: int


@dataclass
class LibraryScanStatusResult:
    """Result from library_service.get_status."""

    configured: bool
    library_path: str | None
    enabled: bool
    scan_status: str | None = None  # "idle", "scanning", "complete", "error"
    scan_progress: int | None = None  # Number of files processed
    scan_total: int | None = None  # Total files to process
    scanned_at: int | None = None  # Timestamp (ms) of last scan completion
    scan_error: str | None = None  # Error message if scan_status == "error"


@dataclass
class LibraryStatsResult:
    """Result from library_service.get_library_stats."""

    total_files: int
    total_artists: int
    total_albums: int
    total_duration: float | None
    total_size: int | None
    needs_tagging_count: int


@dataclass
class LibraryDict:
    """Single library transport projection (library_service.list_libraries or get_library).

    Built from a domain ``Library`` value — the storage primary key no
    longer crosses the component boundary, so ``id`` is ``None``. Wire ids live
    only in the interface adapter layer.
    """

    name: str
    root_path: str
    is_enabled: bool
    id: int | None = None  # storage PK (None post hard-cut)
    library_uuid: str | None = None  # immutable SongLocator library identity (ADR-048)
    watch_mode: Literal["off", "event", "poll"] = "off"  # File watching mode (default: off)
    file_write_mode: Literal["none", "minimal", "full"] = "full"  # Tag write mode (default: full)
    library_auto_write: bool = False
    scan_status: str | None = None
    scan_progress: int | None = None
    scan_total: int | None = None
    scanned_at: int | None = None
    scan_error: str | None = None
    last_scan_started_at: int | None = None  # Timestamp (ms) when scan started
    last_scan_at: int | None = None  # Timestamp (ms) of last scan completion
    scan_type_in_progress: str | None = None  # "quick" or "full" if a scan is running
    # Pipeline axis states (persisted in the pipeline_states table)
    scan_state: str = "not_scanned"
    ml_state: str = "not_ML_processed"
    calibration_state: str = "not_calibrated"
    tag_write_state: str = "not_written"
    # Vector search settings (per-library overrides)
    vector_search_thoroughness: int | None = None  # Percentage of neighbourhoods to probe (1-100)
    vector_group_size: int | None = None  # Number of tracks per FAISS group
    # Statistics (populated by service layer, not stored in DB)
    file_count: int = 0
    folder_count: int = 0


@dataclass
class StartScanResult:
    """Result from library_service.start_quick_scan or start_full_scan."""

    files_discovered: int
    files_queued: int
    files_skipped: int
    files_removed: int
    job_ids: list[str]


@dataclass
class UpdateLibraryFromTagsParams:
    """Parameters for components/library/library_update_comp.py::update_library_from_tags."""

    file_path: str
    metadata: dict[str, Any]
    namespace: str
    tagged_version: str | None
    calibration: dict[str, str] | None = None
    library_id: int | None = None


@dataclass
class FileTag:
    """Library/API contract, NOT a domain or persistence representation.

    Carries no persistence identifiers, namespace provenance, confidence, or
    storage timestamps. Produced from row-shaped inputs by the library mapper
    ``nomarr.components.library.tag_mapping_comp``.
    """

    key: str
    value: str
    tag_type: str
    is_nomarr: bool


@dataclass
class LibrarySongWithTags:
    """Library song with its tags."""

    file_id: str  # Opaque SongLocator token
    path: str
    library_uuid: str | None  # Owning library_uuid (None for orphaned files)
    file_size: int | None
    modified_time: int | None
    duration_seconds: float | None
    artist: str | None
    album: str | None
    title: str | None
    calibration_version: str | None
    scanned_at: int | None
    last_tagged_at: int | None
    tagged: bool
    tagged_version: str | None
    skip_auto_tag: bool
    created_at: str | None
    updated_at: str | None
    tags: list[FileTag]


@dataclass
class SearchFilesQuery:
    """Search/filter parameters for library file queries.

    Used across interface → service → component → persistence layers.
    """

    query_text: str = ""
    artist: str | None = None
    album: str | None = None
    tag_key: str | None = None
    tag_value: str | None = None
    tagged_only: bool = False
    limit: int = 100
    offset: int = 0


@dataclass
class SearchFilesResult:
    """Result from library_service.search_files."""

    songs: list[LibrarySongWithTags]
    total: int
    limit: int = 100
    offset: int = 0


def map_song_with_tags_to_dto(file_dict: dict[str, Any]) -> LibrarySongWithTags:
    """Convert a raw file dictionary to a LibrarySongWithTags DTO.

    ``file_dict["tags"]`` is expected to be a list of library-owned ``FileTag``
    objects already projected by the shared row-to-``FileTag`` mapper
    (``nomarr.components.library.tag_mapping_comp``); they are passed through
    unchanged rather than built from raw dict rows here.
    """
    return LibrarySongWithTags(
        file_id=file_dict["file_id"],
        path=file_dict["path"],
        library_uuid=file_dict.get("library_uuid"),
        file_size=file_dict.get("file_size"),
        modified_time=file_dict.get("modified_time"),
        duration_seconds=file_dict.get("duration_seconds"),
        artist=file_dict.get("artist"),
        album=file_dict.get("album"),
        title=file_dict.get("title"),
        calibration_version=file_dict.get("calibration_hash"),
        scanned_at=file_dict.get("scanned_at"),
        last_tagged_at=file_dict.get("last_tagged_at"),
        tagged=file_dict.get("tagged", False),
        tagged_version=file_dict.get("tagged_version"),
        skip_auto_tag=file_dict.get("skip_auto_tag", 0),
        created_at=file_dict.get("created_at"),
        updated_at=file_dict.get("updated_at"),
        tags=list(file_dict.get("tags", [])),
    )


@dataclass
class UniqueTagKeysResult:
    """Result from library_service.get_unique_tag_keys."""

    tag_keys: list[str]
    count: int
    calibration: dict[str, str] | None
    library_id: int | None


@dataclass
class TagCleanupResult:
    """Result from library_service.cleanup_orphaned_tags."""

    removed_tags: int


@dataclass
class FileTagsResult:
    """Result from the song-tag lookup (``get_song_tags``)."""

    file_id: str  # Opaque SongLocator token (never a generated integer id)
    path: str
    tags: list[FileTag]


# Failure-reason vocabulary for a tag write (DD §8.7), consumed by SafeWriteResult/WriteResult.
RecoveryMode = Literal["none", "files", "database"]
RecoveryEvidence = Literal["fingerprint_same", "fingerprint_different", "fingerprint_indeterminate"]


RecoveryTerminalOutcome = Literal["pending", "rebaselined", "refreshed", "replaced", "raced", "failed", "written"]


WriteOutcome = Literal[
    "modified_externally",
    "audio_sanity_failed",
    "probe_failed_transient",
    "probe_unsupported",
    "write_failed",
    "song_record_missing",
    "library_unresolved",
]


@dataclass
class WriteTagsResult:
    """Result from tagging_svc.write_tags_to_files."""

    processed: int  # Number of files successfully written
    remaining: int  # Files still pending tag write
    failed: int  # Files that failed during this batch
    outcome: Literal["complete", "partial"] = "partial"  # Conservative default; drained path sets "complete"
    requested_mode: Literal["none", "files", "database"] = "none"


@dataclass
class LibraryPipelineStatusDTO:
    """Pipeline status payload for a single library."""

    library_id: str  # natural library name (mechanism A)
    scan_state: str
    ml_state: str
    calibration_state: str
    tag_write_state: str
    untagged_count: int | None
    uncalibrated_count: int | None
    pending_write_count: int | None
    library_auto_write: bool
    file_write_mode: str
    write_outcome: str | None = None


class ErroredFileItem(TypedDict):
    """Single errored file with basic metadata."""

    file_id: str  # Opaque SongLocator token (never a generated integer id)
    path: str
    duration_seconds: float | None
    artist: str | None
    title: str | None


class ErroredFilesResult(TypedDict):
    """Result from library_service.get_errored_files."""

    files: list[ErroredFileItem]
    total: int


class RetryErroredResult(TypedDict):
    """Result from library_service.retry_errored_files."""

    changed_songs: int
    unchanged_songs: int
    missing_songs: int


__all__ = [
    "ErroredFileItem",
    "ErroredFilesResult",
    "FileTag",
    "FileTagsResult",
    "LibraryDict",
    "LibraryPipelineStatusDTO",
    "LibraryScanStatusResult",
    "LibrarySongWithTags",
    "LibraryStatsResult",
    "RetryErroredResult",
    "SearchFilesQuery",
    "SearchFilesResult",
    "StartScanResult",
    "TagCleanupResult",
    "UniqueTagKeysResult",
    "UpdateLibraryFromTagsParams",
    "WriteOutcome",
    "WriteTagsResult",
]
