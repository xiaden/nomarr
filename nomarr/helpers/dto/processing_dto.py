"""Processing domain DTOs.

Data transfer objects for audio processing configuration and tag writing.
These form cross-layer contracts between interfaces, services, and workflows.

Rules:
- Import only stdlib and typing (no nomarr.* imports)
- Pure data structures only (no I/O, no DB access, no business logic)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Literal

if TYPE_CHECKING:
    from collections.abc import Sequence

    from nomarr.helpers.dataclasses.ml_embedding_stream_dataclass import EmbeddingStream
    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.helpers.dataclasses.tags_dataclass import Tags
    from nomarr.helpers.dataclasses.vector_dataclass import BackboneVectorWrite


@dataclass
class TagWriteProfile:
    """Controls what tags are written to media files vs stored only in DB.

    Similar to a logging level - allows configuration-driven control over
    tag verbosity in media files.

    Attributes:
        file_write_mode: Controls tag writing to media files:
            - "none": No tags written to files (DB only)
            - "minimal": Only high-level summary tags (mood-*, genre, etc.)
            - "full": Rich tag set including numeric scores (but never *_tier or calibration)

    """

    file_write_mode: Literal["none", "minimal", "full"] = "minimal"


@dataclass
class ResourceManagementConfig:
    """Configuration for GPU/CPU adaptive resource management.

    - enabled: Whether resource management is active
    - vram_budget_mb: Maximum VRAM ML may consume (absolute MB)
    - ram_budget_mb: Maximum RAM ML may consume (absolute MB)
    - ram_detection_mode: How to detect RAM usage (auto/cgroup/host)
    """

    enabled: bool = True
    vram_budget_mb: int = 12288  # 12GB default
    ram_budget_mb: int = 16384  # 16GB default
    ram_detection_mode: Literal["auto", "cgroup", "host"] = "auto"


@dataclass
class ProcessorConfig:
    """Configuration for the audio processing pipeline.

    Contains values fixed at startup: model paths, internal constants,
    and tagger versioning. Created once by ConfigService.make_processor_config()
    and serialized to worker subprocesses at spawn time.

    These fields never change at runtime. User-changeable processing settings
    (calibrate_heads) are read live from
    ConfigService by each consuming service at use time.
    """

    # Path to models directory containing embeddings and heads
    models_dir: str

    # Minimum audio duration in seconds
    min_duration_s: int

    # Allow processing files shorter than min_duration_s
    allow_short: bool

    # Batch size for head prediction (VRAM control)
    batch_size: int

    # Tag namespace (e.g., "nom")
    namespace: str

    # Key name for the version tag
    version_tag_key: str

    # Current tagger version string
    tagger_version: str

    # Resource management configuration (GPU/CPU adaptive)
    resource_management: ResourceManagementConfig | None = None


@dataclass
class WorkerEnabledResult:
    """Result from worker_service pause_workers/resume_workers."""

    worker_enabled: bool


@dataclass
class WorkerStatusResult:
    """Result from worker_service.get_status/pause/resume."""

    enabled: bool
    worker_count: int
    running: int
    workers: list[dict[str, Any]]


@dataclass(frozen=True)
class DeferredOutputStreamWrite:
    """Deferred canonical stream write for one model output."""

    output_id: str
    values: list[float]
    output_index: int | None = None


@dataclass(frozen=True)
class DeferredBackboneVectorWrite:
    """Deferred typed vector commands for one backbone.

    Carries the backbone name plus the typed :class:`BackboneVectorWrite`
    commands derived for it. These are persisted via the aggregate
    ``db.ml.replace_song_inference_results`` alongside the song's output streams
    in one ``(song, backbone)``-scoped atomic replacement. Commands carry only
    application semantics — no storage-shaped keys cross this boundary.
    """

    backbone: str
    vectors: Sequence[BackboneVectorWrite]
    embedding_stream: EmbeddingStream | None = None


@dataclass(frozen=True)
class DeferredFileWrites:
    """DB write payloads collected during ML processing.

    Returned by ``process_file_workflow`` so the caller can execute writes
    asynchronously (e.g. on a background thread) while the ML loop continues
    with the next file.

    The expected execution order is:
    1. ``set_chromaprint``               (fingerprint)
    2. ``replace_song_inference_results`` (canonical output streams + backbone
                                          vectors, one atomic aggregate write
                                          per backbone)
    3. ``transition_song_state`` to processed + ``update_last_tagged_at``
                                           (only if 1-2 succeeded)
    4. ``transition_song_state`` to vectors-extracted
                                           (only if step 3 succeeded)
    5. ``release_claim``                  (always, even on error)

    No tags are stored here: mood tiers and head scores are decided by
    calibration's mood owner, and the version tag lives in the file only.

    ``song`` is the semantic :class:`SongIdentity` of the processed file; the
    worker resolves it to the storage song row only inside persistence. No
    integer storage key crosses this deferred-write boundary.
    """

    song: SongIdentity
    path: str
    namespace: str
    tagger_version: str
    chromaprint: str | None
    raw_output_streams: list[DeferredOutputStreamWrite]
    backbone_vectors: list[DeferredBackboneVectorWrite] = field(default_factory=list)


@dataclass
class ProcessFileResult:
    """Result from process_file_workflow."""

    file_path: str
    elapsed: float
    duration: float | None
    heads_processed: int
    tags_written: int
    head_results: dict[str, dict[str, Any]]
    mood_aggregations: dict[str, int] | None
    tags: Tags | None
    timing_summary: str | None = None
    deferred_writes: DeferredFileWrites | None = None
