# Workers & Lifecycle

**Audience:** Developers working on worker processes, health monitoring, or debugging worker behavior.

Nomarr runs three kinds of background execution: `DiscoveryWorker` processes for ML analysis (claim-based, crash-recovered), one in-process `TagExtractionWorker` thread that reads file tags during scans, and `BackgroundTaskService` threads for library jobs (scan, tag write, calibration, format conversion). Workers query the song state graph for work and claim songs via the canonical `db.app` claim facade. This document describes the worker lifecycle, claim-based processing, and crash recovery.

---

## Worker Process Model

### ML Worker: DiscoveryWorker

**Location:** `nomarr/services/workers/discovery_worker.py`

All ML workers are identical `DiscoveryWorker` processes (`multiprocessing.Process`). There are no separate scanner, calibration, or queue ML workers. The only other worker is the `TagExtractionWorker` thread described below.

**Worker loop:**

1. Query the song state graph for the next song in the `not_processed` state (excluding errored and already-claimed songs)
2. Claim file via the canonical `db.app.add_claim` intent (single active claim per song)
3. Process file using `process_file_workflow` (ONNX backbone + heads → tags)
4. Execute deferred DB writes (tags, model outputs, segment stats) on background thread
5. Release claim
6. Repeat immediately (no sleep between files; sleep only when idle)

Each worker:

- Runs in a separate Python process (`multiprocessing.Process`)
- Creates its own `Database` connection (process isolation)
- Reports health via OS pipe to `HealthMonitorService` (see [Health System](health.md))
- Manages its own ONNX model cache with lazy warmup and idle eviction

### Component IDs

Workers are identified by hierarchical component IDs:

```
worker:tag:{index}
```

Examples: `worker:tag:0`, `worker:tag:1`. (The `tag` is historical; these are the ML discovery workers.)

### Tag extraction worker

**Location:** `nomarr/services/workers/tag_extraction_worker.py`

`TagExtractionWorker` is a single daemon `threading.Thread` started by `Application` when a library root is configured. It is pass 2 of the two-pass scan: it claims songs in the `not_hydrated` state (`discover_and_claim_file_for_tags`) one at a time, reads their audio tags, and hydrates the extracted payloads together with one `db.library.songs.hydrate_songs_batch` call (one transaction per batch, not per song). It is not a `multiprocessing` worker and is not registered with `HealthMonitorService`. It shares the claim mechanism below. It never ends on its own: a database error, an unreadable library folder, or 10 failed songs in a row make it back off (5 s, doubling to 120 s) and retry, and a song is marked errored only when the fault is the song's own (a read error in an available library folder, or content that cannot be parsed).

The batch in hand is written at once when nothing more is claimable (a single new song never waits for a batch to fill), when it holds `TAG_HYDRATION_BATCH_SIZE` songs, when `TAG_HYDRATION_BATCH_MAX_WAIT_S` has passed since its first song was claimed, and on stop or pause (`pause()` returns only after the batch is written). The worker holds the claims of the batch until it is written, then releases them all with one `release_claims_for_worker` call; claims carry no lease, so a crash leaves them for the worker-system start-up cleanup as for any worker. If a batch does not commit, its songs are hydrated one at a time with `hydrate_song` and only the songs that still fail are marked `errored`; an extraction error affects only its own song. A lifecycle conflict (a tag write holds the library) defers the whole batch with back-off: no song is marked errored, the claims are released, and until a write succeeds again the worker reads one song at a time as a probe.

---

## Background Tasks (BTS)

Nomarr also uses an in-process **Background Task Service (BTS)** for lightweight background work that should stay in the main application process.

This is **not** the same as the multiprocessing worker system documented above:

 | Mechanism | Runtime model | Best for |
 | ----------- | --------------- | ---------- |
 | `BackgroundTaskService` | `threading.Thread` in the API process | Library jobs run by `LibraryPipelineService`: scan, tag write, calibration generate/apply, format conversion and container-tag clean |
 | `DiscoveryWorker` pool | `multiprocessing.Process` subprocesses | Isolated ML file processing, claim-based discovery, and crash recovery |

Use BTS when the task should share the application's existing services and process state. Use worker processes when the task needs isolation, separate process lifecycle management, or the full discovery/claim pipeline.

### ManagedTask API

`BackgroundTaskService.start_task()` accepts a `ManagedTask` object:

```python
from functools import partial

from nomarr.helpers import ManagedTask

# Managed task IDs are derived from the persisted, immutable library UUID
# (nomarr/helpers/task_ids.py: write_tags_task_id, library_task_id).
task = ManagedTask(
    task_id=write_tags_task_id(library),  # "write_tags:<library_uuid>"
    fn=partial(reconcile_library_tags_workflow, db, library, stop_event, "none"),
)
```

`ManagedTask` fields:

 | Field | Purpose |
 | ------- | --------- |
 | `task_id` | Stable UUID-owned identifier used for deduplication, cancellation, and polling |
 | `fn` | Zero-argument callable executed on the background thread; prefer `functools.partial(...)` when you need to bind arguments |
 | `stop_event` | Cooperative cancellation signal checked by the task at safe checkpoints |
 | `on_complete` | Optional callback invoked with the task result after the task's work succeeds. BTS records `complete` only once this callback itself succeeds; if it raises, the task is recorded as `error` instead |
 | `requested_mode` | Optional tag-write mode metadata (`none`, `files`, `database`) carried with write tasks |
 | `daemon` | Whether the thread runs as a daemon; BTS tasks default to `True` |

### Canonical Dispatch Example: Write-Tags

The write-tags flow is the canonical BTS example. `TaggingFacade.start_write_tags_background()` delegates to `LibraryPipelineService.start_write()`, which admits the write (`db.library.regions.admit_tag_write`), builds the task ID, and submits the reconcile workflow through BTS. Files are written 8 at a time (`WRITE_CONCURRENCY` in `workflows/processing/reconcile_library_tags_wf.py`).

```python
import threading

task_id = tagging_service.start_write_tags_background(library, requested_mode="none")
```

Inside `LibraryPipelineService.start_write()`, the task is dispatched as a managed in-process thread, and its `on_complete` advances the `tag_write` axis and triggers the Navidrome rescan. The
persisted `library_uuid` is the strict owner; a UUID-less library is invalid for
managed-task construction. Natural `(name, root_path)` lookup is only a
persistence-internal construction fallback and never an operation identity:

```python
from nomarr.helpers import ManagedTask

task_id = self.bts.start_task(
    ManagedTask(
        task_id=write_tags_task_id(library),
        fn=functools.partial(reconcile_library_tags_workflow, self.db, library, stop_event, requested_mode),
        stop_event=stop_event,
        on_complete=on_complete,
        requested_mode=requested_mode,
        daemon=True,
    ),
)
```

`reconcile_library_tags_workflow` is a **three-exit, bounded-retry driver**, not a loop that runs until `remaining == 0`:

1. **Drained** — `remaining == 0`: returns the result with `outcome="complete"`.
2. **Partial** — `remaining > 0` but no eligible candidate remains (`eligible_remaining == 0` after every retryable failure either succeeded or entered the run-scoped exclusion set): returns a result with `outcome="partial"`. The task still reaches BTS `complete` and `on_complete` fires with a partial signal; the `tag_write` axis returns to `not_written` and the Navidrome rescan is skipped until a later run fully drains the library.
3. **Cancelled** — `stop_event` set with work outstanding: raises `TaskCancelledError`, so BTS records `cancelled` and skips `on_complete`.

Each locator receives a bounded, run-local retry budget — at most `MAX_WRITE_ATTEMPTS` (3, `helpers/constants/retry_policy.py`) total attempts per run, with a fixed `_INTER_ATTEMPT_DELAY_SECONDS` (1.0 s) delay applied via `stop_event.wait` (cancellation-responsive). A non-retryable structured outcome excludes the locator immediately; a retryable failure is excluded once its budget is exhausted. The exclusion set and attempt counters are created fresh per dispatch and never persisted, so a new write-tags run gets a fresh budget.

### Other pipeline jobs

`LibraryPipelineService` also runs scans, calibration generation/apply (fixed ids `calibration_generate` / `calibration_apply`), and Curate's format jobs. Scan and format tasks use `library_task_id(library, operation)` = `library-<operation>-<library_uuid>`. Format conversion and container-tag clean share one per-library slot, `library-format_convert-<uuid>`, so only one runs at a time per library; both hold the library's tag-write admission while they rewrite files, so scans and tag writes are refused meanwhile. Conversion writes each song's tags into its new file and marks it written; when it converted songs, the service starts a tag write on completion for any whose tags changed mid-conversion. The conversion record (source, re-acquire reason) is kept on the song row, not in tags.

### Cancellation Protocol

BTS uses **cooperative** cancellation — it never forcibly kills threads:

1. Call `bts.cancel_task(task_id)` to signal cancellation, or `bts.cancel_and_join(task_id, timeout)` to signal *and* wait for the task to finish
2. BTS sets the task's `stop_event` and returns immediately
3. The task exits cooperatively when it next checks `stop_event.is_set()`

Example:

```python
was_signaled = bts.cancel_task(write_tags_task_id(library))

if was_signaled:
    logger.info("Write-tags cancellation requested")
```

Tasks should check `stop_event.is_set()` at natural checkpoints inside loops, before starting another batch, or before expensive follow-up work. BTS does not forcibly kill threads.

A task that stops cooperatively with work still pending is **not** considered complete: it records `{"status": "cancelled"}` and its `on_complete` callback is skipped. For the write-tags flow this keeps the library's `tag_write` axis resumable — `pipeline_svc.stop_write()` resets it back to `not_written` so pending writes can be re-dispatched later.

### Status Querying

Use `bts.get_task_status(task_id)` to inspect current state:

```python
status = bts.get_task_status(write_tags_task_id(library))
```

Return values:

- `{"status": "running"}` while the task is active
- `{"status": "complete"}` after the task's work *and* its `on_complete` callback both succeed
- `{"status": "cancelled"}` after cooperative cancellation (the task stopped at a checkpoint with work pending; `on_complete` is skipped)
- `{"status": "error"}` if the task raised an exception, or if its `on_complete` callback raised
- `None` if BTS has never seen that `task_id`

Interface code can combine BTS status with database state for richer polling responses, such as "pending files remaining" plus "is a background reconcile loop still running?"

---

## Lifecycle

### 1. Spawn

When `WorkerSystemService.start_all_workers()` is called:

1. **Admission control** runs: GPU capability check → capacity probe → tier selection → worker count
2. Service creates one OS pipe per worker (read-end for parent, write-end for worker)
3. Service spawns `DiscoveryWorker` as `multiprocessing.Process` with stagger delay (2s between workers, `WORKER_STAGGER_DELAY_S`)
4. Service registers each worker with `HealthMonitorService` (pipe + `DEFAULT_WORKER_POLICY` + callback handler)
5. Worker subprocess:
   - Configures subprocess logging
   - Starts health writer thread (sends `HEALTH|{json}` frames every 3s)
   - Checks ML backend availability (ONNX Runtime)
   - Creates its own `Database` connection
   - Clears any stale VRAM promises from previous crashes
   - Transitions to `healthy` status

### 2. Discovery & Claiming

**Work discovery** uses `nomarr/components/workers/worker_discovery_comp.py`:

```python
song = discover_and_claim_file(db, worker_id="worker:tag:0")  # SongIdentity | None
```

**Claim mechanism** goes through the `db.app` intent facade (post-ADR-040 sync persistence). Worker claims live in the `worker_claims` table, but worker processes never touch it directly and never see storage rows, claim keys, or JSON payloads — they use the canonical `AppDb` claim methods with frozen domain values:

 | Operation | AppDb method | Description |
 | ----------- | ------------ | ------------- |
 | Claim file | `db.app.add_claim(WorkerClaim, *, now_ms=None, lease_ms=None) -> bool` | Insert a claim; single active claim per song across typed/untyped. `lease_ms=None` is insert-only (no replacement); with a lease, an expired claim is replaced exactly-key-atomically. `True` on insert/replace, `False` on active conflict or missing song |
 | Release claim | `db.app.remove_claim(WorkerClaimIdentity) -> bool` | Release one claim by exact ownership (worker + song identity); `False` if no such claim |
 | Bulk release | `db.app.remove_claims(ClaimRemovalRequest) -> int` | Remove claims matching worker ids, song identities, stale workers, and/or missing/completed/errored songs; preserves active reconcile claims; returns count removed |
 | List claims | `db.app.list_claims() -> list[WorkerClaim]` | All resolvable claims as domain `WorkerClaim` values (orphan rows quarantined) |
 | Count claims | `db.app.count_claims() -> int` | Direct count of persisted claim rows |

 Callers pass frozen `WorkerClaim` / `WorkerClaimIdentity` / `ClaimRemovalRequest` values (from `nomarr/helpers/dataclasses/worker_claim_dataclass.py`). The `claim_<song_id>` / `claim_<claim_type>_<song_id>` key encoding and the JSONB payload are persistence-internal to `app_repo.py` and never cross the boundary.

 **Key properties:**

 - **One claim per file:** Only one worker can process a song at a time (single active claim across typed and untyped)
 - **Exact-key atomicity:** an expired claim is replaced via exact-key UPDATE — never deletes/overwrites another row — leaving exactly one claim per song
 - **Ephemeral:** Represents active work, not scheduled work; deleted after processing
 - **Liveness:** `remove_claims(remove_errored_songs=True)` releases errored/retry-eligible claims so retried songs are not re-blocked; stale-worker claims are released via `stale_workers_before_ms`

### 3. File Processing

For each claimed file:

1. Receive the claimed song's `SongIdentity`
2. Lazy-warm ONNX model cache on first file (avoids VRAM allocation until work arrives)
3. Run `process_file_workflow` (audio load → mel spectrogram → backbone embedding → head inference → tag aggregation)
4. Submit deferred DB writes to background thread (overlaps I/O with next file's ML)
5. Trim glibc heap to release freed numpy arrays back to OS
6. Release claim (via deferred write chain, or immediately on skip/error)

**Resource management:** If resource management is enabled and both VRAM and RAM are exhausted, the worker releases the claim, enters `recovering` status (reported via health frame), and waits 30 seconds before retrying. Audio for upcoming songs is decoded ahead on prefetch threads (`PREFETCH_DECODE_SLOTS`).

### 4. Idle Behavior

When no work is found:

- Sleep for 1 second between polls (`IDLE_SLEEP_S`)
- After 600 seconds idle (`CACHE_IDLE_TIMEOUT_S`), evict ONNX model cache to free VRAM
- After 3 consecutive empty polls, send an `IDLE|{json}` frame over the health pipe; when every worker is idle, `WorkerSystemService` dispatches one vector promotion task (`idle_promotion_vectors_wf`) on a daemon thread

### Idle-Path Pipeline Trigger

The worker idle path also advances the library automation pipeline.

When `discover_and_claim_file()` returns `None`, the subprocess checks `find_ml_complete_libraries(db, ...)` (in `nomarr/components/library/library_records_comp.py`) for libraries whose untagged file count has reached zero. For each, the worker transitions the library's `ml_state` axis to `ML_processed` and, when the tagged file count meets `INTERNAL_CALIBRATION_MIN_FILES`, resets `calibration_state` to `not_calibrated`.

If at least one transition fires, the worker sends a pipeline frame over the existing health pipe:

```text
PIPELINE|calibration_trigger
```

`HealthMonitorService` reads that frame in the main process and forwards it through the registered pipeline callback. `WorkerSystemService` wires the callback to `pipeline_svc.trigger_calibration()` (run on a short-lived daemon thread so the monitor thread is not blocked), keeping calibration dispatch in the main process where `BackgroundTaskService`, `CalibrationFacade`, and the other long-lived services already live.

### 5. Pause/Resume

`WorkerSystemService` controls workers globally via the `worker_enabled` intent (`db.app.set_worker_system_enabled()`).

### 6. Graceful Termination

When `WorkerSystemService.stop_all_workers()` is called:

1. Service sets `self._shutting_down = True` to gate restart decisions during global shutdown
2. Service cancels all pending restart timers (no new restarts while shutting down)
3. Each worker receives a signal via its **own per-worker `multiprocessing.Event`** (created in `_spawn_worker()` or `_restart_worker()`)
4. Workers finish current file (drain pending async writes, up to 30s)
5. Workers release VRAM promises, shut down audio loader and head pool
6. Workers close health pipe (signals EOF to parent → status transitions to `dead`)
7. If worker doesn't exit within timeout, service force-kills the process

The `_shutting_down` flag is checked in `_handle_worker_death()` and `_restart_worker()` — when set, death events are logged but no restart is attempted, and pending restarts are skipped.

---

## Crash Recovery

Crash recovery is coordinated between `HealthMonitorService` and `WorkerSystemService`.

### Detection

`HealthMonitorService` detects worker death via:

- **Pipe closure:** Worker process exits → pipe EOF → immediate `dead` status
- **Staleness:** Worker stops sending health frames → `healthy` → `unhealthy` → `dead` (after `max_consecutive_misses`)
- **Startup timeout:** Worker never sends first frame → `pending` → `dead`

See [Health System](health.md) for the full status state machine.

### Recovery Flow

When `HealthMonitorService` transitions a worker to `dead`, it calls `WorkerSystemService.on_status_change()`:

1. **Release file claims:** `release_claims_for_worker(worker_id)` frees all claimed songs for rediscovery
2. **Release VRAM promises:** Reclaims fleet headroom from the dead worker
3. **Consult restart policy:** `worker_restart_policies` table tracks per-worker restart count and history
4. **Decision:**
   - **Restart:** Increment restart count, schedule replacement worker with backoff delay
   - **Mark failed:** Call `health_monitor.set_failed()` → permanent, no further monitoring

### Restart Policy

Restart decisions use `should_restart_worker(restart_count, last_restart_ms)` (`nomarr/components/workers/worker_crash_comp.py`) which returns:

- `action="restart"` with `backoff_seconds` (exponential: 1, 2, 4 ... capped at 60 s)
- `action="mark_failed"` with `failure_reason` when either limit is hit: 5 restarts within a 5-minute window, or 20 restarts in total

**Restart state** is tracked in the `worker_restart_policies` table per component ID.

### Claim Recovery

When a worker crashes mid-file:

- Its claim row remains in `worker_claims`
- `WorkerSystemService.on_status_change("dead")` immediately releases the claim
- The song stays in the `not_processed` state and becomes rediscoverable
- The replacement worker (or any other worker) will pick it up

Additionally, `WorkerSystemService.cleanup_stale_claims()` can be called periodically to catch edge cases.

---

## WorkerSystemService

**Location:** `nomarr/services/worker_system_svc/` (`main.py`, with `gpu_admission_ops.py` and `worker_death_ops.py` mixins)

Manages the worker pool lifecycle and implements `ComponentLifecycleHandler` for health callbacks.

### Key Methods

 | Method | Purpose |
 | -------- | -------- |
 | `start_all_workers()` | Admission control → tier selection → spawn workers |
 | `stop_all_workers(timeout)` | Graceful shutdown with force-kill fallback |
 | `add_workers(n)` | Dynamically add n workers to the pool (no admission control re-run) |
 | `remove_workers(n)` | Dynamically drain and remove n workers from end of pool |
 | `is_running()` | Check if any workers are running |
 | `get_workers_status()` | Worker pool status dict |
 | `cleanup_stale_claims()` | Remove stale/ineligible claims (cleanup intent) |
 | `on_status_change(...)` | Health callback → restart/fail decisions |

### Admission Control

Before spawning workers, `WorkerSystemService` runs admission control:

1. **GPU capability check:** `nvidia-smi` succeeds? (cached at startup)
2. **Capacity probe:** Measure available GPU/CPU resources
3. **Tier selection:** Choose execution tier 0–4 (Fast Path, Reduced Cache, Sequential GPU, Sequential CPU, Refuse; `ExecutionTier` in `ml_tier_selection_comp.py`)
   - Tier 0–3: Workers started with varying resource allocation
   - Tier 4: Refusal — no workers started (insufficient resources)
4. **Worker count:** Calculated based on tier and available resources

If resource management is disabled in config, admission control is skipped and the configured worker count runs at tier 0.

---

## VRAM Probe & OOM Self-Healing

On first startup (and after model files change), Nomarr measures how much VRAM each ONNX model actually consumes before allowing GPU placement. Results are persisted as per-model VRAM limits (via `db.app.set_model_vram_limit`) and reused across restarts.

### Initial Probe

`_warm_onnx_cache()` in the discovery worker calls `has_model_vram_measurements()` before the cache is warmed. If no measurements exist, it runs `probe_all_models()`, which:

1. Warms the CUDA context with a minimal identity model (~400–600 MB overhead, not attributed to any backbone)
2. Loads each backbone and head model on GPU sequentially (only one live at a time)
3. Records peak VRAM delta with 10% headroom (`measured_bytes * 1.1`)
4. Persists the result as the model's VRAM limit (via `db.app.set_model_vram_limit`, bytes as string)

If a model fails to load or falls back to CPU (silent CUDA EP rejection), it is recorded as `sys.maxsize` — the coordinator will then immediately reject GPU placement for that model without wasting a real attempt.

### OOM Self-Healing During Inference

ONNX Runtime's BFC arena grows dynamically and can OOM mid-inference even if the initial load succeeded (e.g. model needs more memory for a longer input sequence than the probe used). When this happens inside `BaseONNXModel.run()`:

1. The BFC error message is parsed to extract the **requested byte count**
2. The stored probe value is raised via `update_model_vram_from_oom()` to the larger of 125% of the old value or the old value plus the requested bytes
3. The model is unloaded and reloaded on GPU with the updated VRAM cap
4. If the coordinator rejects the new (larger) promise — not enough free headroom — the model falls back to **CPU** automatically
5. The loop repeats until inference succeeds or the model is running on CPU

This means the first few processing runs after a fresh install (or after models change) may trigger OOM → reprobe cycles. **This is expected behavior.** Each cycle produces a `[vram_probe] OOM self-heal` warning log and progressively converges the stored limit toward the model's true peak requirement. Once stabilized, the measurements are reused and no further OOM cycles occur under normal conditions.

---

## Debugging

### Check Worker Status

```bash
# Via API
curl -H "Authorization: Bearer <api_key>" http://127.0.0.1:8356/api/v1/info
```

### View Worker Logs

```bash
# All workers
docker logs nomarr

# Filter for specific worker
docker logs nomarr 2>&1 | grep "worker:tag:0"
```

### Common Issues

**Worker stuck in `pending`:**

- ONNX model loading can take 30–60s on first run
- Check GPU accessibility (`nvidia-smi` in container)
- Startup timeout (`startup_timeout_s=60.0` default) will transition to `dead` automatically

**Worker keeps crashing:**

- Check logs for specific file paths causing crashes
- Verify VRAM availability (effnet backbone requires significant GPU memory)
- Check restart count via the `worker_restart_policies` table
- Inspect problematic files with `ffprobe`

**`[vram_probe] OOM self-heal` warnings on startup:**

- Expected on first run or after model files change — see [VRAM Probe & OOM Self-Healing](#vram-probe--oom-self-healing)
- Each warning raises the stored VRAM cap (by at least 25%) and reloads
- Cycles converge within a few files; logs should stop once limits stabilize
- If a model consistently ends up on CPU after several cycles, the GPU simply does not have enough free headroom for it at that time

**Workers not processing files:**

- Verify `worker_enabled` is true (`/api/v1/info`)
- Ensure songs exist in the `not_processed` state and are not `errored`
- Check worker is `healthy` (health pipe active)
- Check for orphaned claims: query `worker_claims` table

**Consecutive error shutdown:**

- After 10 consecutive errors (`MAX_CONSECUTIVE_ERRORS`), worker shuts down
- Check logs for the error pattern and fix root cause
- Worker will be restarted by health system (if within restart limits)
- A decode failure in a library folder that is missing, empty or unreadable does not count: the song stays as it was and the worker backs off

### Exit Codes

 | Code | Meaning |
 | ------ | -------- |
 | `0` | Clean exit |
 | `1` | Uncaught exception |
 | `130` | SIGINT (Ctrl+C) |
 | `137` | SIGKILL |
 | `143` | SIGTERM |

---

## Related Documentation

- [Health System](health.md) — Pipe/FD-based health monitoring, ComponentStatus state machine, ComponentPolicy
- [Architecture Overview](architecture.md) — System design, layer structure, data flow
- [Domains](domains.md) — Workers domain (claims, crash recovery) and platform domain
- [Migrations](migrations.md) — Database migration system
