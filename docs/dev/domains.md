# Domain Architecture

**Audience:** Developers making "where does this code belong?" decisions.

Nomarr's architecture has TWO orthogonal organizing principles:

## Layers (Horizontal)

```
interfaces  ← Transport (HTTP, CLI)
facades     ← One convenience API per domain
services    ← Stateful machinery (threads, workers, config cache)
workflows   ← Orchestration
components  ← Atomic operations, domain logic
persistence ← Database access
helpers     ← Pure utilities
```

Layers define **dependency direction** and **what kind of code**. See [Architecture Overview](architecture.md).

## Domains (Vertical)

```
library | tagging | ml | metadata | analytics | navidrome | ...
 | | | | | | 
   v        v       v       v           v           v
[Data Ownership + Invariants + Public API]
```

Domains define **data ownership** and **invariant enforcement**.

---

## What is a Domain?

A domain is a **vertical slice** through the layers that encapsulates:

### 1. Data Ownership

The domain owns specific PostgreSQL tables.

### 2. Invariants

Rules that MUST stay true about that data.

### 3. Public API

**Components** that enforce invariants when reading/writing data.

### 4. Private Implementation

Persistence internals are **private** to the domain. Services and workflows may call injected public intent facades such as `db.library` for thin single-atomic-intent operations, while direct cross-domain persistence access remains component-owned.

**Metaphor:** Domains are like in-process microservices. You call their API (components), you never touch their database directly.

---

## Critical Rules

### Rule 1: Components Enforce Invariants

**Only components may import persistence internals directly.** Services and workflows may call
injected public intent facades (`db.library`, `db.app`, and `db.ml`) for thin single-atomic-intent
operations; direct cross-domain persistence access remains component-owned.

```python
# ✅ GOOD — Component imports persistence
# components/library/library_song_mutation_comp.py
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
from nomarr.helpers.dto import LibraryPath
from nomarr.persistence.db import Database


def upsert_library_song(
    db: Database,
    path: LibraryPath,
    library: Library,
    file_size: int,
    modified_time: int,
) -> SongIdentity:
    # The component validates the path and composes a typed command; persistence
    # resolves (library_uuid, normalized_path) and returns the locator.
    command = ...  # SongUpsertInput(library=LibraryIdentity(...), path=..., scan=...)
    return db.library.add_song_to_library(command)


# ✅ GOOD — Workflow calls component
# workflows/library/scan_library_full_wf.py
from nomarr.components.library import upsert_library_song


def scan_library(db, library: Library):
    for path in discovered:
        locator: SongIdentity = upsert_library_song(db, path, library, file_size, modified_time)


# ❌ BAD — Workflow bypasses the typed scan owner
 db.library.add_songs_to_library_batch(...)  # Use the scan/reconciliation workflow owner instead
```

### Rule 2: Cross-Domain via Components Only

**To write to another domain's data, call its components.**

```python
# ✅ GOOD — Library workflow calls metadata domain component
from nomarr.components.metadata.entity_seeding_comp import build_song_tag_assignments


def scan_song_workflow(db, song: SongIdentity, tags):
    assignments = build_song_tag_assignments(tags)  # Metadata domain (compute-only)
    db.library.replace_song_tags(song, assignments)  # Library domain persistence


# ❌ BAD — Library workflow bypasses metadata domain
db.entities.insert({"id": artist_id})  # No invariant enforcement!
```

---

## Domain Catalog

Each domain maps to a subfolder under `components/` and owns specific PostgreSQL tables.

### library

**Components:** `components/library/`

**Owns:**

- `libraries` — Library definitions, root paths
- `songs` — File records, paths, audio metadata, tagging state
- `library_folders` — Folder cache for quick scanning
- `library_scans` — Scan runs and progress
- `pipeline_states` — Per-library pipeline axes (`scan_state`, `ml_state`, `calibration_state`, `tag_write_state`)
- `song_states` / `song_state_assignments` — Song lifecycle state lookup and per-song state assignments (e.g., `processed`, `not_hydrated`; see [Song State Machine](file-state-machine.md))

**Invariants:**

- File paths must be under library root
- File paths unique within a library
- Scan progress 0–100%
- Folder mtimes determine staleness

**Key components:**

- `library_song_mutation_comp.py` — Add/update songs with path validation, returning the ``SongIdentity`` locator
- `file_batch_scanner_comp.py` — Batch file discovery
- `scan_lifecycle_comp.py` — Scan state management
- `move_detection_comp.py` — Match chromaprints for moved files
- `reconcile_paths_comp.py` — Path reconciliation with claim locking
- `search_files_comp.py` — Library search queries
- `library_song_state_comp.py` — Validated song-state transitions
- `library_scan_state_comp.py` — Per-library pipeline-axis state

---

### metadata

**Components:** `components/metadata/`

**Owns:**

- Pure, compute-only helpers that derive entity tag assignments and metadata
  cache-field mappings from already-parsed file metadata. No table is owned by
  this domain; persistence of the derived assignments belongs to the
  `library`/`tagging` domains (`db.library.replace_song_tags`).

**Invariants:**

- Entity keys must be normalized (deduplication)
- These helpers perform no database reads or writes

**Key components:**

- `entity_seeding_comp.py` — Compute entity tag assignments from tags (pure; no DB writes — `build_song_tag_assignments`, `extract_entity_tag_mapping`)
- `metadata_cache_comp.py` — Compute metadata cache-field mappings from raw metadata (pure; ADR-045 removed the cache writer, so no cache writer remains)

---

### tagging

**Components:** `components/tagging/`

**Owns:**

- `tags` — Identity-only rows (`id`, `namespace`, `name`, `value`); no assignment metadata or integer application identity
- `song_tags` — Edge-owned song/tag assignments and their `confidence`, `source`, and `created_at` metadata
- `song_mood_calibration_markers` — Private additive current marker owned by `LibraryTagsDb`; it is publication metadata, not a synthetic tag or history/registry
- `LibraryTagsDb` — Exact `SongIdentity`-only mood owner and same-transaction assignment/marker boundary; historical artifacts remain provenance only and do not define current ownership


**Invariants:**

- Tags must reference valid files and valid model outputs
- Tag scores are normalized floats

**Key components:**

- `tagging_writer_comp.py` — Write tags to audio files
- `tagging_reader_comp.py` — Read tags from audio files
- `tagging_aggregation_comp.py` — Aggregate ML predictions into tags
- `tag_normalization_comp.py` — Normalize tag labels
- `tag_parsing_comp.py` — Parse tag strings
- `tag_write_comp.py`, `safe_write_comp.py` — Tag write planning and safe file writes
- `tagging_reconstruction_comp.py` — Reconstruct tags from model outputs

---

### ml

**Components:** `components/ml/`

**Owns:**

- `ml_models` — Registered model definitions (backbone + heads)
- `ml_model_outputs` — Raw model output storage
- `ml_output_streams` — ML output streaming status per song/model
- `ml_embedding_streams` — Embedding computation progress per song/backbone
- `embeddings` — Vector embeddings (single table, addressed by `backbone_id`)
- `calibration_states` — Current calibration parameters per model
- `calibration_history` — Historical calibration records
- `vram_promises` — VRAM allocation tracking

**Subpackages:**

- `audio/` — Audio loading (`ml_audio_comp.py` via Essentia MonoLoader), chromaprint, mel preprocessing
- `segmentation/` — Section/segment indexes, mood subspace, head-share and section similarity
- `calibration/` — Per-label calibration computation and state
- `inference/` — Backbone embedding, head pipeline, segment stats
- `onnx/` — ONNX Runtime session management, model discovery, caching
- `resources/` — VRAM promises and limits, worker pool size, timing
- `vectors/` — Vector persistence, retrieval, idle promotion, maintenance

**Invariants:**

- Models must be discoverable ONNX files in the models directory
- Sessions are managed with VRAM-aware eviction
- Calibration is per-model and per-label

---

### analytics

**Components:** `components/analytics/`

**Owns:**

- No persistent tables (computes on-demand from other domains)

**Key components:**

- `analytics_comp.py` — Tag frequency statistics
- `collection_overview_comp.py` — Library-wide collection metrics
- `mood_analysis_comp.py` — Mood-based analysis

**Note:** Analytics is read-only. It's a domain because it provides a cohesive API for analytical queries.

---

### navidrome

**Components:** `components/navidrome/`

**Owns:**

- No persistent tables. Nomarr never stores Navidrome tracks, song↔Navidrome-ID mappings, or playcounts. Navidrome play data arrives through the plugin/request boundary (e.g. the personal-playlists request's `top_plays`) and is used transiently for taste-profile computation.

**Invariants:**

- Play data is never persisted locally; song↔Navidrome-ID resolution is owned by the Navidrome plugin, not the database

**Key components:**

- `subsonic_client_comp.py` — Subsonic API client
- `descriptor_match_comp.py` — Build and resolve portable track descriptors
- `playlist_builder_comp.py` — Build playlists from tag queries
- `m3u_comp.py` — M3U file generation
- `templates_comp.py` — Playlist template management
- `taste_profile_comp.py` — User taste profile computation
- `tag_query_comp.py` — Tag-based track queries
- `artist_rerank_comp.py`, `genre_family_comp.py`, `mood_seed_comp.py` — Playlist ranking and seeding helpers

---

### seasonal

**Components:** `components/seasonal/`

**Owns:**

- The `season*` columns on `songs` (`season`, `season_status`, `season_source`, `season_reason`, `season_score`, `season_decided_at`). Nomarr's own record, never written to the file. A song holds at most one mark.

**Invariants:**

- Only `confirmed` marks affect generated lists; `suggested` and `rejected` never do
- A scan replaces earlier suggestions but never overwrites a `confirmed` or `rejected` mark
- Evidence ranks `user` > `tag` > `list` > `text` > `genre`; suggestions only fill songs with no mark
- Only songs of the seasons in `seasonal_kept_out` leave everyday mixes. That is applied in one place per route: `SeasonalFilter` in the vector search, the mood-mix carrier set, and the taste-profile plays

**Key components:**

- `season_evidence_comp.py` — Suggestions from genre tags, the list of well-known songs and title/album words
- `holiday_songs_comp.py` — Matches a song against `holiday_songs.json`, which `scripts/tools/build_holiday_songs.py` builds from Wikipedia and `holiday_staples.txt`

Season dates live in the `seasonal_windows` setting and the kept-out seasons in `seasonal_kept_out` (both read by `helpers/season_windows_helper.py`); the seasons, their default dates and words in `helpers/constants/seasons.py`.

---

### workers

**Components:** `components/workers/`

**Owns:**

- `worker_claims` — Ephemeral worker claims (work leases)
- `worker_restart_policies` — Per-worker restart policy tracking

**Invariants:**

- Single active claim per song across typed and untyped (persistence-internal unique claim key)
- Claims are ephemeral (represent active work, not scheduled work)

**Key components:**

- `worker_discovery_comp.py` — Find next song needing ML processing; claim, release and stale-claim cleanup
- `worker_tag_comp.py` — Find next song needing tag extraction (`not_hydrated`)
- `worker_crash_comp.py` — Restart/backoff decision logic (`should_restart_worker`)

**Note:** Worker *process management* lives in `services/` (`worker_system_svc/` for `WorkerSystemService`, `workers/` for `DiscoveryWorker` and `TagExtractionWorker`). Components handle only domain logic (discovery, claims, crash recovery).

---

### platform

**Components:** `components/platform/`

**Owns:**

- App bookkeeping & operational state (schema version, worker_enabled flag, VRAM limits, GPU snapshots) — exposed through the semantic `db.app` intents
- `worker_health` — Latest health status per component (history-only, written by `HealthMonitorService`)
- `locks` and `meta` — Operational locks and key/value bookkeeping
- `sessions` — API session data

**Key components:**

- `locks_comp.py` — Operational locks
- `gpu_probe_comp.py` — GPU hardware detection
- `gpu_monitor_comp.py` — GPU health monitoring
- `resource_monitor_comp.py` — System resource monitoring

**Note:** Platform is infrastructure, not a traditional domain. It has no business invariants but does own system-level tables.

---

### playlist_import

**Components:** `components/playlist_import/`

**Owns:**

- No persistent tables (processes external playlists into library references)

**Key components:**

- `spotify_fetcher_comp.py` — Fetch playlist data from Spotify
- `deezer_fetcher_comp.py` — Fetch playlist data from Deezer
- `track_matcher_comp.py` — Match external tracks to library files
- `url_parser_comp.py` — Parse playlist URLs
- `metadata_normalizer_comp.py` — Normalize external metadata

---

### processing

**Components:** `components/processing/`

**Owns:**

- No tag persistence ownership; mood-tag replacement is owned by `LibraryTagsDb.replace_mood_tags*`
- No persistent tables (coordinates file writing)

**Key components:**

- `file_write_comp.py` — Safe file write operations

---

### conversion

**Components:** `components/conversion/`

**Owns:**

- No persistent tables (audio probing, format policy/plan, transcoding and container-tag cleanup for Curate's format jobs)

**Key components:**

- `format_policy_comp.py` / `format_plan_comp.py` — Target format and per-file plan
- `transcode_comp.py` — Transcode a file; the song's conversion record (source, re-acquire reason) is kept on the song row by `conversion_record_comp.py`
- `container_tags_comp.py` — Remove other containers' fields from file tags
- `audio_probe_comp.py` — Probe a file's codec and bitrate

Jobs are orchestrated by `workflows/library/convert_library_format_wf.py` and `clean_container_tags_wf.py`, started by `LibraryPipelineService`.

---

### lidarr

**Components:** `components/lidarr/`; service `services/lidarr_svc.py`; facade `facades/lidarr.py`; persistence `db.lidarr`

**Owns:**

- Tables `lidarr_notices` (changed folders waiting to be reported to Lidarr, with attempts and the last error) and `lidarr_requests` (each song sent to Lidarr and what became of it, keyed by library uuid and library-relative path; the rows still waiting are the line)
- The optional connection's five settings (`lidarr_enabled`, `lidarr_url`, `lidarr_api_key` (sealed), `lidarr_path_map`, `lidarr_add_artists`)

**Key components:**

- `lidarr_client_comp.py` — Lidarr v1 HTTP client; the key goes only in a header
- `lidarr_paths_comp.py` / `lidarr_match_comp.py` — Nomarr path to Lidarr artist, album and track file
- `lidarr_artist_comp.py` — which missing artist to add for a song (its top folder, one exact name), and whether Lidarr still has to scan the folder
- `lidarr_guess_comp.py` — whether Lidarr's own guess for an unmatched file is the same song (title and length), so it can be confirmed
- `lidarr_release_comp.py` — which interactive-search release to grab (lossless, overridable rejections only, and as long as the edition on disk)
- `lidarr_notice_comp.py` — `note_converted_file` (the hook a conversion calls; queues a folder, never raises, no-op while off) and `flush_notices` (RescanFolders commands, retried with backoff)

`LidarrService` runs two idle-while-off threads (notice flush every 30 s; the re-acquire line, one album folder at a time, on hold while Lidarr is full, away or cannot search). Nothing here changes Lidarr's quality profiles.

---

### research

**Components:** `components/research/`

**Owns:**

- No persistent tables (`compare_comp.py`, `duel_comp.py`: comparison and duel helpers behind the research facades)

---

### infrastructure

**Components:** `components/infrastructure/`

**Owns:**

- No persistent tables

**Key components:**

- `health_comp.py` — Health status helpers
- `path_comp.py` — Path resolution utilities

**Related infrastructure services:**

- `HealthMonitorService` — Reads worker health and pipeline frames from OS pipes
- `WorkerSystemService` — Owns worker process lifecycle and health callback wiring
- `LibraryPipelineService` (`services/pipeline_svc.py`) — Runs scans, tag writes, calibration and format jobs, advances each library's pipeline axes, and handles startup recovery

---

## Decision Rules

### Where does this component belong?

**Q1: Does it write to a specific table?**
→ Component belongs to the domain that owns that table.

**Q2: Does it enforce invariants for a specific domain?**
→ Component belongs to that domain.

**Q3: Is it a pure utility with no domain knowledge?**
→ It's a helper (`helpers/`), not a component.

**Q4: Is it infrastructure/bootstrap/monitoring?**
→ It's platform (`components/platform/`).

### Quick Examples

 | Question | Answer |
 | ---------- | -------- |
 | Where does "normalize tag label" belong? | `components/tagging/tag_normalization_comp.py` — enforces tagging invariants |
 | Where does "discover next file to process" belong? | `components/workers/worker_discovery_comp.py` — queries the song state graph |
 | Where does "load audio file" belong? | `components/ml/audio/ml_audio_comp.py` — ML domain audio I/O |
 | Where does "bootstrap database" belong? | `workflows/platform/prepare_database_wf.py` — runs `alembic upgrade head` |
 | Where does "match Spotify tracks" belong? | `components/playlist_import/track_matcher_comp.py` — playlist_import domain |

---

## Enforcement

### Import Linter

`import-linter` enforces that only `nomarr.persistence` touches storage internals (`persistence.database`, `.sql`, `.models`, `.mappers`), and that interfaces never import workflows, components or persistence. Layers above persistence receive an injected `Database` and call its intent facades; keeping domain invariants in components is a convention, not a linter rule.

### Code Review Checklist

- ☐ Does this component write a table? (Only if it owns that table)
- ☐ Does this workflow or service do more than a thin single-intent `db.*` call? (If so, move it into a component)
- ☐ Are invariants enforced before writing?
- ☐ Is the component in the correct domain folder?
- ☐ Cross-domain access goes through the target domain's components?

---

## Related Documentation

- [Architecture Overview](architecture.md) — Layer structure and dependency rules
- [Health System](health.md) — Health monitoring domain
- [Workers & Lifecycle](workers.md) — Worker domain and claim-based processing
- [Migrations](migrations.md) — Database migration system
