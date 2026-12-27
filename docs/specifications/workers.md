# Workers and background jobs

[All specifications](README.md)

<a id="20261221-073411-a-background-heap-trimmer-returns-freed-thread-arena-memory-to-the-syste"></a>

## A background trimmer gives freed memory back to the system

Specification `20261221-073411-a-background-heap-trimmer-returns-freed-thread-arena-memory-to-the-syste`, version 5

glibc keeps memory that threads freed in arenas of its own, so a worker that finished a burst looks as large as during it. A thread trims it periodically.

Serves:

- [Analysis leaves the host machine usable](workers.md#20261224-131634-analysis-leaves-the-host-machine-usable)

Proven by:

- `tests/unit/helpers/test_memory_helper.py`

<a id="20261225-230741-a-failed-reading-of-gpu-memory-is-not-free-room"></a>

## A failed reading of GPU memory is not free room

Specification `20261225-230741-a-failed-reading-of-gpu-memory-is-not-free-room`, version 1

A failed reading gives zeros with an error, and zero used must not be read as an empty card.

Serves:

- [Model execution stays within the GPU memory measured or allowed for it](analysis.md#20261222-034755-model-execution-stays-within-the-gpu-memory-measured-or-allowed-for-it)

Proven by:

- `tests/unit/components/platform/test_resource_monitor_comp.py`

<a id="20261221-073411-a-song-s-inference-results-are-durable-before-it-is-marked-processed"></a>

## A song is marked analysed only after everything else is stored

Specification `20261221-073411-a-song-s-inference-results-are-durable-before-it-is-marked-processed`, version 5

The tags, the fingerprint and the results are written first and the state last, so a crash in between leaves the song to be analysed again and not half done.

Serves:

- [Writes are idempotent](requirements.md#20261221-101950-a-refused-or-failed-write-changes-nothing)
- [A song keeps one coherent set of tags and derived data through scans, edits and writes](requirements.md#20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi)
- [A filesystem change comes before the database change that depends on it](requirements.md#20261225-230618-a-filesystem-change-comes-before-the-database-change-that-depends-on-it)
- [No failure is silent](requirements.md#20261225-230618-no-failure-is-silent)

Proven by:

- `tests/unit/services/test_discovery_worker_private_helpers.py`

<a id="20261225-230643-a-stopping-worker-reports-that-it-is-stopping-and-exits-within-a-bounded"></a>

## A stopping worker reports that it is stopping and exits within a bounded wait

Intent `20261225-230643-a-stopping-worker-reports-that-it-is-stopping-and-exits-within-a-bounded`, version 1

A stopping worker reports that it is stopping and exits within a bounded wait.

Serves:

- [Analysis keeps running unattended, with as many workers as the machine has room for](workers.md#20261224-131634-analysis-keeps-running-unattended-with-as-many-workers-as-the-machine-ha)

<a id="20261227-061017-a-worker-that-cannot-be-killed-is-reported-and-tried-again-later"></a>

## A worker that cannot be killed is reported and tried again later

Specification `20261227-061017-a-worker-that-cannot-be-killed-is-reported-and-tried-again-later`, version 1

A worker whose process cannot be killed is shown and logged as needing attention, and is tried again later. Until it has exited no other worker takes its place.

Serves:

- [Analysis keeps running unattended, with as many workers as the machine has room for](workers.md#20261224-131634-analysis-keeps-running-unattended-with-as-many-workers-as-the-machine-ha)

Proven by:

- `tests/unit/services/infrastructure/test_worker_system_svc_restart.py`

<a id="20261221-073411-stopping-a-worker-waits-then-terminates-then-kills"></a>

## A worker that cannot be killed stays in the pool with its claims

Specification `20261221-073411-stopping-a-worker-waits-then-terminates-then-kills`, version 3

Its claims and memory promises are still in use while the process exists. Stopping waits, then terminates, then kills.

Serves:

- [Analysis keeps running unattended, with as many workers as the machine has room for](workers.md#20261224-131634-analysis-keeps-running-unattended-with-as-many-workers-as-the-machine-ha)

Proven by:

- `tests/unit/services/infrastructure/test_worker_system_svc_restart.py`

<a id="20261222-034755-a-worker-s-reported-health-matches-its-real-state"></a>

## A worker's reported health matches its real state

Intent `20261222-034755-a-worker-s-reported-health-matches-its-real-state`, version 3

Health changes only on well-formed signals or deadlines, dead and failed are final.

Serves:

- [Analysis keeps running unattended, with as many workers as the machine has room for](workers.md#20261224-131634-analysis-keeps-running-unattended-with-as-many-workers-as-the-machine-ha)

Served by:

- [Nomarr's Essentia build releases the Python lock while it computes](analysis.md#20261222-024306-a-song-decode-does-not-stop-the-worker-s-other-threads-and-several-decod)

Proven by:

- `tests/unit/services/test_health_monitor_parsing.py`
- `tests/unit/services/test_health_telemetry.py`
- `tests/unit/services/test_text_search_supervisor.py`

<a id="20261224-131634-analysis-keeps-running-unattended-with-as-many-workers-as-the-machine-ha"></a>

## Analysis keeps running unattended, with as many workers as the machine has room for

Intent `20261224-131634-analysis-keeps-running-unattended-with-as-many-workers-as-the-machine-ha`, version 2

A worker that dies, or cannot be started again, is restarted after a growing pause or shown as failed. The number of workers follows the free memory and cores, up to the limit the user set, and a new limit takes effect at once. A limit outside 1 to 8 is brought inside, and an empty one means automatic.

Served by:

- [A worker that cannot be killed stays in the pool with its claims](workers.md#20261221-073411-stopping-a-worker-waits-then-terminates-then-kills)
- [A worker's reported health matches its real state](workers.md#20261222-034755-a-worker-s-reported-health-matches-its-real-state)
- [The free memory of a container counts its file cache as free](workers.md#20261223-201016-free-ram-is-the-smaller-of-what-the-host-and-the-container-have-left-wit)
- [A worker is counted with what it will need, not with what it holds now](analysis.md#20261223-201016-the-number-of-analysis-workers-is-as-many-as-fit-into-free-ram-gpu-memor)
- [The pool changes by one worker, and only after several equal readings](workers.md#20261223-201016-while-songs-are-analysed-the-pool-is-checked-regularly-and-changes-by-on)
- [A worker that cannot be killed is reported and tried again later](workers.md#20261227-061017-a-worker-that-cannot-be-killed-is-reported-and-tried-again-later)
- [A stopping worker reports that it is stopping and exits within a bounded wait](workers.md#20261225-230643-a-stopping-worker-reports-that-it-is-stopping-and-exits-within-a-bounded)

Proven by:

- `tests/unit/components/ml/resources/test_ml_worker_pool_size_comp.py`
- `tests/unit/persistence/database/test_app_repo.py`
- `tests/unit/services/infrastructure/test_config_svc.py`
- `tests/unit/services/infrastructure/test_worker_pool_size_ops.py`
- `tests/unit/services/infrastructure/test_worker_system_svc_restart.py`
- `tests/unit/test_app.py`

<a id="20261224-131634-analysis-leaves-the-host-machine-usable"></a>

## Analysis leaves the host machine usable

Intent `20261224-131634-analysis-leaves-the-host-machine-usable`, version 1

Nomarr runs next to other programs. Its workers give freed memory back to the system, drop models they have not used for a while, use one BLAS thread per process, and their threads are named and can be given a lower priority by the operator.

Served by:

- [A background trimmer gives freed memory back to the system](workers.md#20261221-073411-a-background-heap-trimmer-returns-freed-thread-arena-memory-to-the-syste)
- [Nomarr's Essentia build releases the Python lock while it computes](analysis.md#20261222-024306-a-song-decode-does-not-stop-the-worker-s-other-threads-and-several-decod)
- [Nomarr's Essentia build frees the packets of streams it skips](analysis.md#20261222-024306-decoding-a-song-leaves-no-memory-behind-whatever-other-streams-the-file-)
- [The vibe run is one process of its own that is ended when analysis has work](explore.md#20261224-111124-the-vibe-backfill-runs-in-one-process-of-its-own-at-the-lowest-priority)
- [Each backbone's embeddings are computed once per song and shared by its heads](analysis.md#20261224-131849-each-backbone-s-embeddings-are-computed-once-per-song-and-shared-by-its-)
- [Inference runs on a few long-lived threads](analysis.md#20261222-034800-inference-runs-on-bounded-long-lived-thread-pools)

Proven by:

- `tests/unit/helpers/test_thread_name_helper.py`
- `tests/unit/services/test_discovery_worker_private_helpers.py`

<a id="20261222-034800-workers-take-deterministic-unique-claims-with-a-filtered-release"></a>

## Cleaning up claims leaves the claims of reconcile work alone

Intent `20261222-034800-workers-take-deterministic-unique-claims-with-a-filtered-release`, version 5

Claims on songs that are finished, failed or gone are leftovers and are removed. Reconcile work is done on finished songs, so its claims look the same and are still in use.

Serves:

- [A song is worked on by one background worker at a time](curate.md#20261222-034755-a-song-is-worked-on-by-one-background-worker-at-a-time-and-pending-work-)

Proven by:

- `tests/unit/persistence/database/test_app_repo.py`

<a id="20261221-073411-vram-telemetry-sums-all-gpus-and-reports-zero-with-an-error-string-on-fa"></a>

## GPU memory is read for the card the models load on

Specification `20261221-073411-vram-telemetry-sums-all-gpus-and-reports-zero-with-an-error-string-on-fa`, version 8

That is the first card CUDA_VISIBLE_DEVICES names, or the first nvidia-smi lists.

Serves:

- [Model execution stays within the GPU memory measured or allowed for it](analysis.md#20261222-034755-model-execution-stays-within-the-gpu-memory-measured-or-allowed-for-it)

Proven by:

- `tests/unit/components/platform/test_resource_monitor_comp.py`

<a id="20261221-073411-cached-indexes-stored-uncompressed-in-npz-files-are-memory-mapped"></a>

## Large index arrays are mapped from disk, not read into memory

Specification `20261221-073411-cached-indexes-stored-uncompressed-in-npz-files-are-memory-mapped`, version 4

The operating system then holds them once and can drop them, instead of each process keeping a private copy. That is why they are stored uncompressed. An array that cannot be mapped is read normally.

Serves:

- [Work over a library or a result page runs a fixed number of queries and holds one batch in memory](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)

Proven by:

- `tests/unit/components/ml/segmentation/test_ml_mood_index_comp.py`
- `tests/unit/components/ml/segmentation/test_ml_mood_subspace_comp.py`
- `tests/unit/components/ml/vectors/test_ml_sound_neighbour_comp.py`
- `tests/unit/helpers/test_npz_mmap_helper.py`

<a id="20261223-201016-models-that-went-to-the-cpu-for-lack-of-gpu-memory-go-back-to-the-gpu-wh"></a>

## Models that went to the CPU for lack of GPU memory go back when there is room

Specification `20261223-201016-models-that-went-to-the-cpu-for-lack-of-gpu-memory-go-back-to-the-gpu-wh`, version 4

The worker looks at a fixed interval while it analyses. Models that are on the CPU for another reason, such as a CUDA that does not work, stay there.

Serves:

- [Model execution stays within the GPU memory measured or allowed for it](analysis.md#20261222-034755-model-execution-stays-within-the-gpu-memory-measured-or-allowed-for-it)
- [A model changes between GPU and CPU only when Nomarr moves it](analysis.md#20261225-230643-a-model-changes-between-gpu-and-cpu-only-when-nomarr-moves-it)

Proven by:

- `tests/unit/components/ml/onnx/test_ml_cache_pipelines.py`
- `tests/unit/services/test_discovery_worker_private_helpers.py`

<a id="20261225-230718-nomarr-can-always-say-where-a-library-is-in-the-pipeline"></a>

## Nomarr can always say where a library is in the pipeline

Intent `20261225-230718-nomarr-can-always-say-where-a-library-is-in-the-pipeline`, version 1

Nomarr can always say which step a library is at and how much is left.

Served by:

- [Home shows the pipeline as four steps, and what only a person can solve is listed apart](interface.md#20261223-224408-home-shows-the-pipeline-as-five-steps-that-each-open-to-their-controls)

Proven by:

- `tests/unit/components/library/test_work_status_comp.py`
- `tests/unit/services/domain/test_library_svc_query.py`
- `tests/unit/services/test_text_search_backfill_mode.py`

<a id="20261221-061019-ml-inference-persistence-atomically-replaces-canonical-output-streams-an"></a>

## Saving a song's results replaces only the backbone that ran

Specification `20261221-061019-ml-inference-persistence-atomically-replaces-canonical-output-streams-an`, version 7

Processing one backbone never erases another backbone's vectors, and a failed save leaves the earlier results unchanged.

Serves:

- [A song keeps one coherent set of tags and derived data through scans, edits and writes](requirements.md#20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi)

Proven by:

- `tests/characterization/pg_schema/test_embedding_streams_pg.py`
- `tests/characterization/test_ml_write_typed_aggregate.py`
- `tests/unit/services/test_discovery_worker_private_helpers.py`

<a id="20261221-073411-the-cli-reaches-the-database-through-pg-database-url-then-the-secret-fil"></a>

## The command line finds the database through the secret file as well

Specification `20261221-073411-the-cli-reaches-the-database-through-pg-database-url-then-the-secret-fil`, version 3

PG_DATABASE_URL is used when set, otherwise the /run/secrets/PG_DATABASE_URL file: the entrypoint copies the secret into the main process's environment only, so docker exec does not see it. Otherwise a local default is used.

Serves:

- [PostgreSQL with pgvector is the only database Nomarr persists to](requirements.md#20261221-101950-postgresql-with-pgvector-is-the-only-database-nomarr-persists-to)

Proven by:

- `tests/unit/services/infrastructure/test_cli_bootstrap_svc.py`

<a id="20261223-201016-free-ram-is-the-smaller-of-what-the-host-and-the-container-have-left-wit"></a>

## The free memory of a container counts its file cache as free

Specification `20261223-201016-free-ram-is-the-smaller-of-what-the-host-and-the-container-have-left-wit`, version 3

The kernel gives that cache back when it is needed, but the container's figure counts it as used, so a container that has read many songs would always look full. The smaller of what the host and the container have left is used.

Serves:

- [Analysis keeps running unattended, with as many workers as the machine has room for](workers.md#20261224-131634-analysis-keeps-running-unattended-with-as-many-workers-as-the-machine-ha)

Proven by:

- `tests/unit/components/platform/test_resource_monitor_comp.py`

<a id="20261224-131634-the-pipeline-moves-on-by-itself-a-step-starts-when-the-step-before-it-is"></a>

## The pipeline moves on by itself: a step starts when the step before it is done, also after a restart

Intent `20261224-131634-the-pipeline-moves-on-by-itself-a-step-starts-when-the-step-before-it-is`, version 3

Reading files, analysis, writing tags and preparing search follow each other without anyone pressing a button. A step that a restart cut off is taken up again.

Served by:

- [Home shows the pipeline as four steps, and what only a person can solve is listed apart](interface.md#20261223-224408-home-shows-the-pipeline-as-five-steps-that-each-open-to-their-controls)

Proven by:

- `tests/unit/components/library/test_library_records_comp.py`
- `tests/unit/components/library/test_scan_lifecycle_comp.py`
- `tests/unit/services/infrastructure/test_worker_idle_path_pipeline.py`
- `tests/unit/services/test_pipeline_job_endings.py`

<a id="20261223-201016-while-songs-are-analysed-the-pool-is-checked-regularly-and-changes-by-on"></a>

## The pool changes by one worker, and only after several equal readings

Specification `20261223-201016-while-songs-are-analysed-the-pool-is-checked-regularly-and-changes-by-on`, version 3

A pool that follows every reading would keep loading and unloading models. A worker is added only while every worker has songs and neither the GPU nor the CPU is busy to its limit, and the pool is left alone when there is nothing to analyse.

Serves:

- [Analysis keeps running unattended, with as many workers as the machine has room for](workers.md#20261224-131634-analysis-keeps-running-unattended-with-as-many-workers-as-the-machine-ha)

Proven by:

- `tests/unit/components/platform/test_resource_monitor_comp.py`
- `tests/unit/services/infrastructure/test_worker_pool_size_ops.py`

<a id="20261223-194624-generating-calibration-and-applying-it-do-not-run-at-the-same-time"></a>

## Thresholds do not change while moods are being updated

Intent `20261223-194624-generating-calibration-and-applying-it-do-not-run-at-the-same-time`, version 6

Changing a head's thresholds is refused while songs are being brought up to date. Why: that run reads the thresholds once at its start. Changes are taken one at a time, from reading the stored thresholds to starting the mood update, so that of two made together neither is lost: the second is refused while the first one's update runs.

Serves:

- [Every analysed song is decided again when moods are decided differently](analysis.md#20261225-230658-every-analysed-song-is-decided-again-when-moods-are-decided-differently)

Proven by:

- `tests/unit/facades/test_calibration_thresholds.py`

<a id="20261225-230708-workers-that-a-person-stopped-or-paused-are-not-started-again-by-themsel"></a>

## Workers that a person stopped or paused are not started again by themselves

Intent `20261225-230708-workers-that-a-person-stopped-or-paused-are-not-started-again-by-themsel`, version 1

Workers that a person stopped or paused, or that failed for good, are not started again by themselves.

Proven by:

- `tests/unit/services/infrastructure/test_worker_pool_size_ops.py`
- `tests/unit/services/infrastructure/test_worker_system_svc_restart.py`
