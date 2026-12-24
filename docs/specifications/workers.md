# Workers and background jobs

[All specifications](README.md)

<a id="20261221-073411-a-background-heap-trimmer-returns-freed-thread-arena-memory-to-the-syste"></a>

## A background heap trimmer returns freed thread-arena memory to the system

Specification `20261221-073411-a-background-heap-trimmer-returns-freed-thread-arena-memory-to-the-syste`, version 4

Memory freed by bursts of threaded work goes back to the system rather than staying in glibc per-thread arenas: a background heap trimmer returns it periodically and stops on request.

Serves:

- [Worker processes stay inside the host resource budget](requirements.md#20261222-023508-worker-processes-stay-inside-the-host-resource-budget)

Proven by:

- `tests/unit/helpers/test_memory_helper.py`

<a id="20261222-034755-a-background-task-ends-complete-cancelled-or-errored-with-one-run-per-ta"></a>

## A background task ends complete, cancelled or errored, with one run per task id

Intent `20261222-034755-a-background-task-ends-complete-cancelled-or-errored-with-one-run-per-ta`, version 1

Every task started through the background task service reaches one end state, its completion hook sees that same state, and one task per id runs at a time.

Serves:

- [Every background job can be stopped, and a stopped job ends as cancelled and starts no further work](requirements.md#20261221-101950-a-stopped-background-job-ends-as-cancelled-and-starts-no-further-work)

Served by:

- [A task's completion hook runs before complete is published and a failing hook ends the task in error](library.md#20261221-073410-a-task-s-completion-hook-runs-before-complete-is-published-and-a-failing)
- [Background task cleanup removes only finished tasks](library.md#20261221-073410-background-task-cleanup-removes-only-finished-tasks)
- [Background tasks allow one running task per id and are stopped through their stop event](library.md#20261221-073410-background-tasks-allow-one-running-task-per-id-and-are-stopped-through-t)

<a id="20261221-073411-a-changed-tagger-worker-count-adds-or-removes-the-difference-while-nomar"></a>

## A changed worker limit takes effect while Nomarr runs

Specification `20261221-073411-a-changed-tagger-worker-count-adds-or-removes-the-difference-while-nomar`, version 4

When the worker limit changes while Nomarr runs, workers above it are stopped and workers that fit under it are started at once. A removed worker is not restarted and its pending restart is cancelled.

Serves:

- [Worker processes are supervised](requirements.md#20261221-101950-worker-processes-are-supervised)

Proven by:

- `tests/unit/services/infrastructure/test_worker_pool_size_ops.py`
- `tests/unit/services/infrastructure/test_worker_system_svc_restart.py`
- `tests/unit/test_app.py`

<a id="20261223-194624-a-library-counts-as-calibrated-only-when-none-of-its-analysed-songs-wait"></a>

## A library counts as calibrated only when none of its analysed songs waits for calibration

Specification `20261223-194624-a-library-counts-as-calibrated-only-when-none-of-its-analysed-songs-wait`, version 1

When a calibration apply ends, a library with a song still waiting returns to not calibrated. Songs analysed while the apply ran get an apply of their own once it ends. A run that failed on songs, or that processed none while songs wait, is not repeated automatically.

Serves:

- [Calibration is persisted state that can be regenerated, exported and cleared without rerunning inference](requirements.md#20261222-023508-calibration-is-persisted-state-that-can-be-regenerated-exported-and-clea)

Proven by:

- `tests/unit/services/test_pipeline_job_endings.py`

<a id="20261221-073411-a-process-is-gpu-capable-only-if-nvidia-smi-answers-within-5-seconds"></a>

## A process is GPU-capable only if nvidia-smi answers within the probe timeout

Specification `20261221-073411-a-process-is-gpu-capable-only-if-nvidia-smi-answers-within-5-seconds`, version 4

A process is GPU-capable only if nvidia-smi runs and answers within the probe timeout (a constant in nomarr/helpers/constants); a missing binary, timeout or failed call means not capable, checked once and cached.

Serves:

- [GPU health probing runs apart from the application, so a hung probe leaves the application responsive](analysis.md#20261222-034755-gpu-health-probing-runs-apart-from-the-application-so-a-hung-probe-leave)

Proven by:

- `tests/unit/components/platform/test_resource_monitor_comp.py`

<a id="20261221-073411-a-song-s-inference-results-are-durable-before-it-is-marked-processed"></a>

## A song's inference results are durable before it is marked processed

Specification `20261221-073411-a-song-s-inference-results-are-durable-before-it-is-marked-processed`, version 3

The deferred write runs tags, chromaprint, the atomic ML replacement, then calibrated to not-calibrated (only when outputs were written), processed, last-tagged and vectors-extracted, in that order, so a song is never marked processed before its results are durable.

Serves:

- [Writes are idempotent and no failure is silent](requirements.md#20261221-101950-a-refused-or-failed-write-changes-nothing)
- [A song keeps one coherent set of tags and derived data through scans, edits and writes](requirements.md#20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi)

Proven by:

- `tests/unit/services/test_discovery_worker_private_helpers.py`

<a id="20261221-073411-a-worker-accepts-only-a-postgresql-url-with-a-database-name"></a>

## A worker accepts only a PostgreSQL URL with a database name

Specification `20261221-073411-a-worker-accepts-only-a-postgresql-url-with-a-database-name`, version 2

A worker accepts only a PostgreSQL URL with a database name; empty, sqlite, database-less and unparseable URLs raise before any engine is created.

Serves:

- [PostgreSQL with pgvector is the only database Nomarr persists to](requirements.md#20261221-101950-postgresql-with-pgvector-is-the-only-database-nomarr-persists-to)

Proven by:

- `tests/unit/services/test_discovery_worker_private_helpers.py`

<a id="20261221-073411-a-worker-death-schedules-a-restart-after-a-backoff-or-marks-the-worker-f"></a>

## A worker death schedules a restart after a backoff, or marks the worker failed

Specification `20261221-073411-a-worker-death-schedules-a-restart-after-a-backoff-or-marks-the-worker-f`, version 2

On a worker death (not during shutdown) the restart policy decides: restart schedules a timer with the backoff, and a second death replaces the pending timer; mark-failed sets the health monitor to failed and persists the failure with no timer. A restart is skipped when workers are disabled or shutting down; a restart spawns a replacement and registers it with the health monitor.

Serves:

- [Worker processes are supervised](requirements.md#20261221-101950-worker-processes-are-supervised)

Proven by:

- `tests/unit/services/infrastructure/test_worker_system_svc_restart.py`

<a id="20261221-073411-a-worker-idle-for-more-than-40-seconds-drops-its-onnx-cache"></a>

## A worker idle past the cache timeout drops its ONNX cache

Specification `20261221-073411-a-worker-idle-for-more-than-40-seconds-drops-its-onnx-cache`, version 4

A worker idle for longer than the cache idle timeout (CACHE_IDLE_TIMEOUT_S, a constant in nomarr/helpers/constants) drops its ONNX cache, marks it cold and trims memory, while less idle time keeps the cache.

Serves:

- [Worker processes stay inside the host resource budget](requirements.md#20261222-023508-worker-processes-stay-inside-the-host-resource-budget)
- [Model execution stays within the GPU memory measured or allowed for it](analysis.md#20261222-034755-model-execution-stays-within-the-gpu-memory-measured-or-allowed-for-it)

Proven by:

- `tests/unit/services/test_discovery_worker_private_helpers.py`

<a id="20261221-073411-a-worker-shutting-down-waits-at-most-30-seconds-for-its-pending-write"></a>

## A worker shutting down waits a bounded time for its pending write

Specification `20261221-073411-a-worker-shutting-down-waits-at-most-30-seconds-for-its-pending-write`, version 4

On shutdown a worker awaits its pending deferred write for at most the pending-write timeout (a constant in nomarr/helpers/constants), marks health 'stopping' and exits.

Serves:

- [A worker's reported health matches its real state](workers.md#20261222-034755-a-worker-s-reported-health-matches-its-real-state)
- [Shutdown finishes local teardown whether or not the database is reachable](storage.md#20261222-034755-shutdown-finishes-local-teardown-whether-or-not-the-database-is-reachabl)

Proven by:

- `tests/unit/services/test_discovery_worker_private_helpers.py`

<a id="20261222-023509-a-worker-stops-after-a-bounded-number-of-consecutive-failures"></a>

## A worker stops after a bounded number of consecutive failures

Specification `20261222-023509-a-worker-stops-after-a-bounded-number-of-consecutive-failures`, version 3

A worker persists an error state, continues through transient individual failures, and stops after a bounded number of consecutive failures (MAX_CONSECUTIVE_ERRORS, a constant in nomarr/helpers/constants). This is about worker processes, which the supervisor restarts; the tag extraction thread backs off and carries on instead.

Serves:

- [A song is worked on by one background worker at a time, and pending work survives restarts](curate.md#20261222-034755-a-song-is-worked-on-by-one-background-worker-at-a-time-and-pending-work-)

<a id="20261221-073411-a-worker-whose-vram-and-ram-headroom-checks-both-fail-releases-its-claim"></a>

## A worker that has too little RAM to load its models releases its song and backs off

Specification `20261221-073411-a-worker-whose-vram-and-ram-headroom-checks-both-fail-releases-its-claim`, version 5

Before loading its models, a worker whose machine has less RAM free than the models need releases its claim, reports recovering and does not claim again for the back-off period (constants in nomarr/helpers/constants). A short GPU does not stop it: models without room there run on the CPU.

Serves:

- [A song is worked on by one background worker at a time, and pending work survives restarts](curate.md#20261222-034755-a-song-is-worked-on-by-one-background-worker-at-a-time-and-pending-work-)
- [Model execution stays within the GPU memory measured or allowed for it](analysis.md#20261222-034755-model-execution-stays-within-the-gpu-memory-measured-or-allowed-for-it)

Proven by:

- `tests/unit/services/test_discovery_worker_private_helpers.py`

<a id="20261222-034755-a-worker-s-reported-health-matches-its-real-state"></a>

## A worker's reported health matches its real state

Intent `20261222-034755-a-worker-s-reported-health-matches-its-real-state`, version 1

Health changes only on well-formed signals or deadlines, dead and failed are final, and a stopping worker reports that it is stopping and exits within a bounded wait.

Serves:

- [Worker processes are supervised](requirements.md#20261221-101950-worker-processes-are-supervised)

Served by:

- [Health monitoring uses deadline-driven terminal transitions](workers.md#20261221-061019-health-monitoring-uses-deadline-driven-terminal-transitions)
- [A worker shutting down waits a bounded time for its pending write](workers.md#20261221-073411-a-worker-shutting-down-waits-at-most-30-seconds-for-its-pending-write)
- [Only a well-formed HEALTH| frame with a known status changes a component](workers.md#20261222-023511-only-a-well-formed-health-frame-with-a-known-status-changes-a-component)

<a id="20261223-194624-an-analysis-worker-does-not-blame-a-song-when-its-library-folder-is-unav"></a>

## An analysis worker does not blame a song when its library folder is unavailable

Specification `20261223-194624-an-analysis-worker-does-not-blame-a-song-when-its-library-folder-is-unav`, version 1

When a song cannot be decoded and its library folder is missing, empty or unreadable, the worker releases the song and backs off instead of marking it errored. A shutdown while a song loads leaves the song as it was.

Serves:

- [Worker processes are supervised](requirements.md#20261221-101950-worker-processes-are-supervised)

Proven by:

- `tests/unit/services/test_discovery_worker_private_helpers.py`

<a id="20261221-073411-application-startup-exits-with-a-critical-message-when-pg-database-url-i"></a>

## Application startup exits with a critical message when PG_DATABASE_URL is missing or empty

Specification `20261221-073411-application-startup-exits-with-a-critical-message-when-pg-database-url-i`, version 2

Application startup validates its environment first: if PG_DATABASE_URL is missing or empty Nomarr logs a CRITICAL message naming the variable and exits with status 1.

Serves:

- [PostgreSQL with pgvector is the only database Nomarr persists to](requirements.md#20261221-101950-postgresql-with-pgvector-is-the-only-database-nomarr-persists-to)

Proven by:

- `tests/unit/test_app.py`

<a id="20261222-091349-at-startup-a-library-whose-analysis-is-complete-but-which-is-not-calibra"></a>

## At startup, a library whose analysis is complete but which is not calibrated starts calibration

Specification `20261222-091349-at-startup-a-library-whose-analysis-is-complete-but-which-is-not-calibra`, version 1

After startup recovery and after the workers start, Nomarr starts calibration (Apply when calibration data exists, otherwise generation first) if any library's ML state is complete and its calibration state is not calibrated. A restart during calibration therefore resumes it instead of waiting for new analysis to finish. Libraries whose analysis is not complete are not started by this check.

Proven by:

- `tests/unit/services/test_pipeline_job_endings.py`
- `tests/unit/services/test_pipeline_jobs.py`

<a id="20261221-102010-busy-workers-log-one-info-progress-line-per-minute"></a>

## Busy workers log one INFO progress line per minute

Specification `20261221-102010-busy-workers-log-one-info-progress-line-per-minute`, version 1

Per-song worker lines are DEBUG, except notices that a song was skipped or spilled out of VRAM. A worker that is processing songs writes one INFO progress line per minute: "[worker id] N songs in the last Ns (rate/s, avg s each); T since start", with ", F failed" when F is not zero. Idle minutes write nothing.

Serves:

- [Telemetry and logs stay low-volume and free of credentials](requirements.md#20261221-101950-telemetry-and-logs-stay-low-volume-and-free-of-credentials)

Proven by:

- `tests/unit/services/test_health_telemetry.py`

<a id="20261221-073411-cached-indexes-stored-uncompressed-in-npz-files-are-memory-mapped"></a>

## Cached index arrays are memory-mapped, not read into RAM

Specification `20261221-073411-cached-indexes-stored-uncompressed-in-npz-files-are-memory-mapped`, version 3

The large arrays of a cached index (section vectors, mood-subspace medoids, sound-neighbour tables) are stored uncompressed and memory-mapped when the index is loaded, so the page cache holds them and the process keeps no private copy; scoring results are the same as with the arrays read into RAM. An array that cannot be mapped is read normally.

Serves:

- [Work over a library or a result page is set-based and bounded](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)

Proven by:

- `tests/unit/components/ml/segmentation/test_ml_mood_index_comp.py`
- `tests/unit/components/ml/segmentation/test_ml_mood_subspace_comp.py`
- `tests/unit/components/ml/vectors/test_ml_sound_neighbour_comp.py`
- `tests/unit/helpers/test_npz_mmap_helper.py`

<a id="20261221-073411-decode-and-write-threads-use-nomarr-io-thread-nice-clamped-to-20-19"></a>

## Decode and write threads take an operator-set nice value, clamped to the OS range

Specification `20261221-073411-decode-and-write-threads-use-nomarr-io-thread-nice-clamped-to-20-19`, version 3

Decode and write threads use the operator-set NOMARR_IO_THREAD_NICE value clamped to the OS nice range; a non-integer value is ignored.

Serves:

- [Worker processes stay inside the host resource budget](requirements.md#20261222-023508-worker-processes-stay-inside-the-host-resource-budget)

Proven by:

- `tests/unit/services/test_discovery_worker_private_helpers.py`

<a id="20261223-194624-generating-calibration-and-applying-it-do-not-run-at-the-same-time"></a>

## Generating calibration and applying it do not run at the same time

Specification `20261223-194624-generating-calibration-and-applying-it-do-not-run-at-the-same-time`, version 1

Starting calibration generation is refused while generation or apply is running. Why: apply reads the calibration once at its start.

Serves:

- [Calibration is persisted state that can be regenerated, exported and cleared without rerunning inference](requirements.md#20261222-023508-calibration-is-persisted-state-that-can-be-regenerated-exported-and-clea)

Proven by:

- `tests/unit/services/test_pipeline_job_endings.py`

<a id="20261221-061019-health-monitoring-uses-deadline-driven-terminal-transitions"></a>

## Health monitoring uses deadline-driven terminal transitions

Specification `20261221-061019-health-monitoring-uses-deadline-driven-terminal-transitions`, version 5

Health monitoring distinguishes pending startup timeout, recovering deadline expiry, stale healthy/unhealthy heartbeats, and pipe closure. Dead and failed states are terminal for deadline checks, transitions are idempotent, and lifecycle callbacks are emitted outside the monitor lock.

Serves:

- [A worker's reported health matches its real state](workers.md#20261222-034755-a-worker-s-reported-health-matches-its-real-state)

Proven by:

- `tests/unit/services/test_health_telemetry.py`

<a id="20261221-073412-health-polls-and-static-assets-are-not-traced-while-api-calls-are"></a>

## Health polls and static assets are not traced while API calls are

Specification `20261221-073412-health-polls-and-static-assets-are-not-traced-while-api-calls-are`, version 2

Health polls (/info, /api/web/health) and static assets are not traced while API calls are.

Serves:

- [Telemetry and logs stay low-volume and free of credentials](requirements.md#20261221-101950-telemetry-and-logs-stay-low-volume-and-free-of-credentials)

Proven by:

- `tests/unit/helpers/test_telemetry.py`

<a id="20261222-034800-inference-runs-on-bounded-long-lived-thread-pools"></a>

## Inference runs on bounded long-lived thread pools

Specification `20261222-034800-inference-runs-on-bounded-long-lived-thread-pools`, version 1

Backbone inference uses one bounded long-lived worker pool because CUDA keeps a context per calling thread. Head prediction goes through a bounded reusable pool with predictors resolved first. Pools shut down when the worker exits.

Serves:

- [Worker processes stay inside the host resource budget](requirements.md#20261222-023508-worker-processes-stay-inside-the-host-resource-budget)

Proven by:

- `tests/unit/services/test_discovery_worker_private_helpers.py`

<a id="20261221-073411-long-conversion-and-curation-jobs-list-a-library-s-songs-without-fingerp"></a>

## Long conversion and curation jobs list a library's songs without fingerprints

Specification `20261221-073411-long-conversion-and-curation-jobs-list-a-library-s-songs-without-fingerp`, version 2

Long conversion or curation jobs list a library's songs without fingerprints instead of holding them for the whole run.

Serves:

- [Work over a library or a result page is set-based and bounded](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)

Proven by:

- `tests/unit/persistence/database/test_song_repo.py`

<a id="20261222-023511-only-a-well-formed-health-frame-with-a-known-status-changes-a-component"></a>

## Only a well-formed HEALTH| frame with a known status changes a component

Specification `20261222-023511-only-a-well-formed-health-frame-with-a-known-status-changes-a-component`, version 2

A component's status changes only on a well-formed heartbeat frame: a string carrying the HEALTH| prefix followed by a JSON object with a known status (healthy, or recovering with optional recover_for_s). Frames without the prefix, non-string data, malformed JSON, JSON with no status and unknown status values are ignored: the status stays as it was, no lifecycle callback fires and the monitor does not crash.

Serves:

- [A worker's reported health matches its real state](workers.md#20261222-034755-a-worker-s-reported-health-matches-its-real-state)

Proven by:

- `tests/unit/services/test_health_monitor_parsing.py`

<a id="20261221-073411-spawned-workers-start-with-openblas-num-threads-1-unless-the-operator-se"></a>

## Spawned workers start with OPENBLAS_NUM_THREADS=1 unless the operator set it

Specification `20261221-073411-spawned-workers-start-with-openblas-num-threads-1-unless-the-operator-se`, version 4

Spawned workers start with OPENBLAS_NUM_THREADS=1 unless the operator set it (the parent environment is untouched).

Serves:

- [Worker processes stay inside the host resource budget](requirements.md#20261222-023508-worker-processes-stay-inside-the-host-resource-budget)

Proven by:

- `tests/unit/services/test_discovery_worker_private_helpers.py`

<a id="20261221-073411-stopping-a-worker-waits-then-terminates-then-kills"></a>

## Stopping a worker waits, then terminates, then kills

Specification `20261221-073411-stopping-a-worker-waits-then-terminates-then-kills`, version 2

Stopping a worker waits up to the timeout, then terminates, then kills; a worker still alive after kill stays in the pool with its claims, VRAM promises and health registration intact.

Serves:

- [Worker processes are supervised](requirements.md#20261221-101950-worker-processes-are-supervised)

Proven by:

- `tests/unit/services/infrastructure/test_worker_system_svc_restart.py`

<a id="20261221-073411-stopping-all-workers-cancels-pending-restart-timers"></a>

## Stopping all workers cancels pending restart timers

Specification `20261221-073411-stopping-all-workers-cancels-pending-restart-timers`, version 2

Stopping all workers cancels pending restart timers before setting shutting-down.

Serves:

- [Worker processes are supervised](requirements.md#20261221-101950-worker-processes-are-supervised)

Proven by:

- `tests/unit/services/infrastructure/test_worker_system_svc_restart.py`

<a id="20261221-073411-the-cli-reaches-the-database-through-pg-database-url-then-the-secret-fil"></a>

## The CLI reaches the database through PG_DATABASE_URL, then the secret file, then a default

Specification `20261221-073411-the-cli-reaches-the-database-through-pg-database-url-then-the-secret-fil`, version 2

The CLI reaches the server's database through PG_DATABASE_URL when set, otherwise the /run/secrets/PG_DATABASE_URL file (the entrypoint copies the secret into the main process's environment only, so docker exec needs the file), otherwise postgresql+psycopg2://nomarr:nomarr@localhost:5432/nomarr.

Serves:

- [PostgreSQL with pgvector is the only database Nomarr persists to](requirements.md#20261221-101950-postgresql-with-pgvector-is-the-only-database-nomarr-persists-to)

Proven by:

- `tests/unit/services/infrastructure/test_cli_bootstrap_svc.py`

<a id="20261221-073411-the-tagger-worker-count-is-the-configured-value-clamped-to-1-8"></a>

## The configured number of analysis workers is the most that may run, and an empty setting lets Nomarr choose

Specification `20261221-073411-the-tagger-worker-count-is-the-configured-value-clamped-to-1-8`, version 4

The setting is clamped to the supported range (constants in nomarr/helpers/constants). It is an upper limit: fewer workers run when the machine has no room for that many. Empty, the limit is the top of the range.

Serves:

- [Worker processes are supervised](requirements.md#20261221-101950-worker-processes-are-supervised)

Proven by:

- `tests/unit/services/infrastructure/test_config_svc.py`

<a id="20261221-073411-the-persisted-worker-restart-count-is-incremented-atomically-per-compone"></a>

## The persisted worker restart count is incremented atomically per component

Specification `20261221-073411-the-persisted-worker-restart-count-is-incremented-atomically-per-compone`, version 2

Recording a restart increments the persisted restart count in one atomic statement, stamps the last restart time and preserves other stored fields such as the failure reason, one row per component.

Serves:

- [Worker processes are supervised](requirements.md#20261221-101950-worker-processes-are-supervised)

Proven by:

- `tests/unit/persistence/database/test_app_repo.py`

<a id="20261221-073411-vram-telemetry-sums-all-gpus-and-reports-zero-with-an-error-string-on-fa"></a>

## VRAM telemetry reads the GPU the models load on and reports an error string on failure

Specification `20261221-073411-vram-telemetry-sums-all-gpus-and-reports-zero-with-an-error-string-on-fa`, version 5

Memory and load are read for the GPU the models load on: the first one CUDA_VISIBLE_DEVICES names, or the first one nvidia-smi lists when it names none. Workers number GPUs the same way. A failed reading gives zeros with an error string and is not treated as free room. GPU memory per process is read by PID; a driver that lists no processes in a container gives an empty list.

Serves:

- [Model execution stays within the GPU memory measured or allowed for it](analysis.md#20261222-034755-model-execution-stays-within-the-gpu-memory-measured-or-allowed-for-it)

Proven by:

- `tests/unit/components/platform/test_resource_monitor_comp.py`

<a id="20261223-201016-while-songs-are-analysed-the-pool-is-checked-regularly-and-changes-by-on"></a>

## While songs are analysed the pool is checked regularly and changes by one worker at a time

Specification `20261223-201016-while-songs-are-analysed-the-pool-is-checked-regularly-and-changes-by-on`, version 1

The check runs at a fixed interval, and only several equal answers in a row change the pool (constants in nomarr/helpers/constants). A worker is added only when every worker is running and busy and neither the GPU nor the CPU is already saturated; one is removed only when memory is really short. Why: a pool that follows every reading would keep loading and unloading models.

Serves:

- [Worker processes are supervised](requirements.md#20261221-101950-worker-processes-are-supervised)

Proven by:

- `tests/unit/components/platform/test_resource_monitor_comp.py`
- `tests/unit/services/infrastructure/test_worker_pool_size_ops.py`

<a id="20261221-073411-worker-pool-threads-take-a-kernel-visible-name-and-may-set-their-own-nic"></a>

## Worker pool threads take a kernel-visible name and may set their own nice value

Specification `20261221-073411-worker-pool-threads-take-a-kernel-visible-name-and-may-set-their-own-nic`, version 4

Worker pool threads take an OS-level thread name (truncated to the kernel's 15 bytes) so the host can see them, and may set their own nice value without changing the calling thread; with no value the thread inherits, and if the OS refuses the value the thread keeps running at its inherited value.

Serves:

- [Worker processes stay inside the host resource budget](requirements.md#20261222-023508-worker-processes-stay-inside-the-host-resource-budget)

Proven by:

- `tests/unit/helpers/test_thread_name_helper.py`

<a id="20261222-034800-workers-take-deterministic-unique-claims-with-a-filtered-release"></a>

## Workers take deterministic unique claims with a filtered release

Specification `20261222-034800-workers-take-deterministic-unique-claims-with-a-filtered-release`, version 1

Items are claimed deterministically before work. A claim removal names a worker, song, stale cutoff or cleanup flag, and removing all claims lives on the maintenance surface only. Stale claims are reclaimable.

Serves:

- [A song is worked on by one background worker at a time, and pending work survives restarts](curate.md#20261222-034755-a-song-is-worked-on-by-one-background-worker-at-a-time-and-pending-work-)

Proven by:

- `tests/characterization/pg_schema/test_claim_race_pg.py`
- `tests/characterization/pg_schema/test_next_song_in_state_pg.py`
- `tests/unit/components/workers/test_worker_discovery_comp.py`
- `tests/unit/components/workers/test_worker_tag_comp.py`
- `tests/unit/helpers/dataclasses/test_worker_claim_dataclass.py`
- `tests/unit/persistence/database/test_app_repo.py`
- `tests/unit/services/test_discovery_worker_private_helpers.py`
- `tests/unit/workflows/library/test_clean_container_tags_wf.py`
- `tests/unit/workflows/library/test_convert_library_format_wf.py`
