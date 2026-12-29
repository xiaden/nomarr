# Analysis and calibration

[All specifications](README.md)

<a id="20261225-230741-a-class-that-says-only-that-a-quality-was-not-found-is-named-not-plus-th"></a>

## A class that says only that a quality was not found is named Not plus that quality

Specification `20261225-230741-a-class-that-says-only-that-a-quality-was-not-found-is-named-not-plus-th`, version 1

A class that only says a quality was not found is named Not and the label of that quality (Not captivating, Not mainstream), never a word of its own: such a word reads as a finding the head did not make. Classes that each name something heard, like High-pitch vocal and Low-pitch vocal, keep their own names.

Serves:

- [Only fully configured, registered ML heads tag songs](analysis.md#20261222-034755-only-fully-configured-registered-ml-heads-tag-songs)

Proven by:

- `tests/unit/components/ml/onnx/test_ml_known_models_comp.py`

<a id="20261229-225131-a-crash-in-the-audio-decoder-never-ends-the-application"></a>

## A crash in the audio decoder never ends the application

Intent `20261229-225131-a-crash-in-the-audio-decoder-never-ends-the-application`, version 1

A crash of the native audio decoder on any file does not end the application process. The file counts as one that cannot be decoded, and the job it was part of goes on with the other files.

Proven by:

- `tests/unit/components/ml/audio/test_ml_decode_process_comp.py`

<a id="20261222-034755-a-failure-is-recorded-against-the-song-backbone-or-head-that-failed-and-"></a>

## A failure is recorded against the song, backbone or head that failed, and the rest carries on

Intent `20261222-034755-a-failure-is-recorded-against-the-song-backbone-or-head-that-failed-and-`, version 3

When reading, decoding, converting, a backbone or a head fails for a song, the failure is recorded against what failed and the other backbones, heads and songs still run. The song stays in the library and is marked errored until its file changes or someone retries it.

Served by:

- [One unreadable entry is a failed file](library.md#20261221-073410-a-per-file-stat-failure-that-is-not-mount-level-is-isolated-to-that-file)

Proven by:

- `tests/characterization/pg_schema/test_next_song_in_state_pg.py`
- `tests/unit/components/ml/inference/test_ml_backbone_embed_comp.py`
- `tests/unit/components/ml/inference/test_ml_head_pipeline_comp.py`
- `tests/unit/services/domain/test_library_svc_songs.py`
- `tests/unit/services/test_discovery_worker_private_helpers.py`
- `tests/unit/workflows/library/test_convert_library_format_wf.py`
- `tests/unit/workflows/processing/test_process_file_wf.py`

<a id="20261225-230638-a-file-that-cannot-be-read-is-never-stored-as-a-song-with-no-tags"></a>

## A file that cannot be read is never stored as a song with no tags

Intent `20261225-230638-a-file-that-cannot-be-read-is-never-stored-as-a-song-with-no-tags`, version 1

A file that cannot be read is never stored as a song with no tags.

Proven by:

- `tests/unit/components/library/test_metadata_extraction_reads.py`

<a id="20261222-071505-a-folder-that-only-nomarr-s-own-tag-writes-changed-keeps-its-quick-scan-"></a>

## A folder that only Nomarr's own tag writes changed keeps its quick-scan cache

Specification `20261222-071505-a-folder-that-only-nomarr-s-own-tag-writes-changed-keeps-its-quick-scan-`, version 2

Writing tags changes a folder's modified time, and the next quick scan would read every folder Nomarr wrote in. So the time and audio file count of a folder are read before the first write and after the last one, and the cached time moves from the before value to the after value in one step, only when the cache still holds the before values and the file count is unchanged. An outside replacement in the same folder between the last write and the second read is not detected until a full scan; that window is accepted.

Serves:

- [A quick scan skips a folder only when nothing in it can have changed](library.md#20261224-131634-a-quick-scan-skips-a-folder-only-when-nothing-in-it-can-have-changed)

Proven by:

- `tests/characterization/test_quick_scan_in_place_edit_pg.py`
- `tests/unit/components/library/test_folder_cache_own_writes.py`
- `tests/unit/persistence/database/test_folder_repo_advance.py`
- `tests/unit/workflows/processing/test_reconcile_library_tags_wf.py`

<a id="20261221-073411-a-fused-graph-is-valid-only-while-every-source-model-file-is-installed-a"></a>

## A fused graph is tied to its source models by their SHA-256

Specification `20261221-073411-a-fused-graph-is-valid-only-while-every-source-model-file-is-installed-a`, version 4

File names and dates do not show that a model was replaced. The manifest records the SHA-256 of every source file, and a changed, removed or added head or backbone retires the graph.

Serves:

- [A song gets every head's result whichever way the models run](analysis.md#20261222-034757-a-fused-graph-runs-only-with-the-exact-model-files-and-heads-it-was-buil)

Proven by:

- `tests/unit/components/ml/onnx/test_ml_pipeline_manifest.py`

<a id="20261225-230741-a-fused-graph-runs-with-the-settings-its-manifest-names"></a>

## A fused graph runs with the settings its manifest names

Specification `20261225-230741-a-fused-graph-runs-with-the-settings-its-manifest-names`, version 1

The CUDA options and the padding of the last block come from the graph's manifest, because the graph was measured with them.

Serves:

- [A song gets every head's result whichever way the models run](analysis.md#20261222-034757-a-fused-graph-runs-only-with-the-exact-model-files-and-heads-it-was-buil)

Proven by:

- `tests/unit/components/ml/onnx/test_ml_pipeline_manifest.py`

<a id="20261221-073411-a-failing-fused-graph-falls-back-to-the-separate-models-for-the-same-son"></a>

## A fused graph that fails on a song is dropped, and that song runs again through the separate models

Specification `20261221-073411-a-failing-fused-graph-falls-back-to-the-separate-models-for-the-same-son`, version 4

The failed run gives nothing to reuse, neither scores nor loudness. The graph stays off for that backbone afterwards.

Serves:

- [A song gets every head's result whichever way the models run](analysis.md#20261222-034757-a-fused-graph-runs-only-with-the-exact-model-files-and-heads-it-was-buil)

Proven by:

- `tests/unit/components/ml/onnx/test_ml_cache_pipelines.py`
- `tests/unit/workflows/processing/test_process_file_wf.py`

<a id="20261225-230643-a-gpu-memory-promise-does-not-outlive-its-model-or-worker"></a>

## A GPU memory promise does not outlive its model or worker

Intent `20261225-230643-a-gpu-memory-promise-does-not-outlive-its-model-or-worker`, version 1

A promise is given back whole when its model unloads or fails to load and when its worker ends, and one that a crashed run left behind is released at startup.

Served by:

- [A worker promises GPU memory before it loads a model](analysis.md#20261222-034800-ml-workers-admit-models-against-a-promised-measured-or-conservative-vram)
- [A model proves its need by running its largest input while it loads](analysis.md#20261225-230750-a-model-proves-its-need-by-running-its-largest-input-while-it-loads)

Proven by:

- `tests/integration/test_vram_concurrent_release.py`
- `tests/unit/components/ml/onnx/test_ml_base.py`
- `tests/unit/services/test_text_search_supervisor.py`

<a id="20261221-073411-each-shipped-head-s-output-labels-come-from-that-head-s-own-essentia-met"></a>

## A head's output labels come from its own Essentia metadata

Specification `20261221-073411-each-shipped-head-s-output-labels-come-from-that-head-s-own-essentia-met`, version 7

The order differs from head to head: some list the positive class first, some last. Prose lists get it wrong, and a swapped pair tags every song with the opposite mood.

Serves:

- [Only fully configured, registered ML heads tag songs](analysis.md#20261222-034755-only-fully-configured-registered-ml-heads-tag-songs)

Proven by:

- `tests/unit/components/ml/onnx/test_ml_known_models_comp.py`

<a id="20261221-073411-a-head-s-tier-is-decided-by-its-own-cut-offs-and-limited-by-its-own-stab"></a>

## A label's tier is decided by its own three cut-offs, taken from where its scores lie

Specification `20261221-073411-a-head-s-tier-is-decided-by-its-own-cut-offs-and-limited-by-its-own-stab`, version 5

Each label has its own loose, regular and strict cut-off on the calibrated scale, and a song's score reaches a tier when it is at or above that cut-off. The shipped cut-offs come from the scores of 0.5 and more in the library the calibration was measured on: strict is the score most of them have, which is 1.0, the top of the scale, for every label; regular is the median of those below strict; loose is the median of those below regular. How much a score varies along the song does not change its tier. Research can change the cut-offs of a label.

Serves:

- [Moods are always derived from the stored raw scores, and deciding moods never replaces the scores](curate.md#20261224-131634-moods-are-always-derived-from-the-stored-raw-scores-and-raw-scores-are-n)

Proven by:

- `tests/unit/components/ml/calibration/test_ml_calibration_comp.py`
- `tests/unit/components/ml/inference/test_tier_cutoffs.py`
- `tests/unit/facades/test_calibration_thresholds.py`

<a id="20261221-061019-library-tag-files-are-projections-reconciled-from-database-truth-by-an-e"></a>

## A library writes no Nomarr tags, only moods, or everything

Specification `20261221-061019-library-tag-files-are-projections-reconciled-from-database-truth-by-an-e`, version 9

Write mode none removes Nomarr's moods and scores from files, minimal writes only the mood tiers, full writes all available Nomarr tags and is the default.

Serves:

- [Writing tags into files is a step of its own that the user controls per library](analysis.md#20261224-131634-writing-tags-into-files-is-a-step-of-its-own-that-the-user-controls-per-)

Proven by:

- `tests/unit/components/library/test_library_admin_comp.py`
- `tests/unit/helpers/dataclasses/test_library_domain_contracts.py`
- `tests/unit/services/domain/test_library_svc_admin.py`
- `tests/unit/workflows/processing/test_write_file_tags_wf.py`

<a id="20261225-230643-a-model-changes-between-gpu-and-cpu-only-when-nomarr-moves-it"></a>

## A model changes between GPU and CPU only when Nomarr moves it

Intent `20261225-230643-a-model-changes-between-gpu-and-cpu-only-when-nomarr-moves-it`, version 1

A model changes between GPU and CPU only when Nomarr moves it: ONNX Runtime's own silent retry on the CPU is switched off. When the GPU fails during a run, the model moves to the CPU, or is unloaded when it may run on the GPU only.

Served by:

- [Models that went to the CPU for lack of GPU memory go back when there is room](workers.md#20261223-201016-models-that-went-to-the-cpu-for-lack-of-gpu-memory-go-back-to-the-gpu-wh)

Proven by:

- `tests/unit/components/ml/onnx/test_ml_base.py`
- `tests/unit/components/ml/onnx/test_ml_session_comp.py`

<a id="20261225-230750-a-model-proves-its-need-by-running-its-largest-input-while-it-loads"></a>

## A model proves its need by running its largest input while it loads

Specification `20261225-230750-a-model-proves-its-need-by-running-its-largest-input-while-it-loads`, version 1

Each model starts with a limit measured for its largest input and runs such an input while it loads, so that a model that does not fit fails then and not in the middle of a song. A model that runs out during a song is loaded again with the same limit first, and the limit is raised only when a newly loaded model runs out.

Serves:

- [Model execution stays within the GPU memory measured or allowed for it](analysis.md#20261222-034755-model-execution-stays-within-the-gpu-memory-measured-or-allowed-for-it)
- [A GPU memory promise does not outlive its model or worker](analysis.md#20261225-230643-a-gpu-memory-promise-does-not-outlive-its-model-or-worker)

Proven by:

- `tests/unit/components/ml/onnx/test_ml_base.py`
- `tests/unit/components/ml/resources/test_ml_vram_oom_helper_comp.py`

<a id="20261222-034757-a-fused-graph-runs-only-with-the-exact-model-files-and-heads-it-was-buil"></a>

## A song gets every head's result whichever way the models run

Intent `20261222-034757-a-fused-graph-runs-only-with-the-exact-model-files-and-heads-it-was-buil`, version 4

A backbone and its heads can run as one fused graph or as separate models, on the GPU or on the CPU, and the song gets the result of every registered head either way. A fused graph is used only while every model file it was built from is installed unchanged and it covers every head the cache runs. Otherwise, or when it fails on a song, the separate models run.

Served by:

- [A fused graph that fails on a song is dropped, and that song runs again through the separate models](analysis.md#20261221-073411-a-failing-fused-graph-falls-back-to-the-separate-models-for-the-same-son)
- [A fused graph is tied to its source models by their SHA-256](analysis.md#20261221-073411-a-fused-graph-is-valid-only-while-every-source-model-file-is-installed-a)
- [On the GPU a backbone and its heads run as one fused graph; the CPU never uses one](analysis.md#20261221-073411-on-the-gpu-a-backbone-runs-through-a-fused-graph-only-if-its-manifest-li)
- [Each backbone's embeddings are computed once per song and shared by its heads](analysis.md#20261224-131849-each-backbone-s-embeddings-are-computed-once-per-song-and-shared-by-its-)
- [A fused graph runs with the settings its manifest names](analysis.md#20261225-230741-a-fused-graph-runs-with-the-settings-its-manifest-names)

Proven by:

- `tests/unit/components/ml/onnx/test_ml_cache_pipelines.py`
- `tests/unit/components/ml/onnx/test_ml_pipeline_manifest.py`

<a id="20261224-131634-a-calibration-ends-applied-to-every-waiting-song-or-is-shown-as-failed"></a>

## A song has its moods as soon as it is analysed

Intent `20261224-131634-a-calibration-ends-applied-to-every-waiting-song-or-is-shown-as-failed`, version 3

Analysing a song decides its moods and scores in the same step, from the first song on: no song waits for the rest of its library, and no library is too small.

Proven by:

- `tests/unit/services/test_discovery_worker_private_helpers.py`
- `tests/unit/workflows/calibration/test_apply_calibration_wf.py`

<a id="20261225-230613-a-song-too-short-for-one-patch-still-counts-as-analysed"></a>

## A song too short for one patch still counts as analysed

Intent `20261225-230613-a-song-too-short-for-one-patch-still-counts-as-analysed`, version 1

Audio too short to produce a patch yields no embedding, the song's heads are reported skipped, and the song still counts as analysed.

Proven by:

- `tests/unit/components/ml/audio/test_ml_mel_frontend_comp.py`
- `tests/unit/components/ml/inference/test_ml_backbone_embed_comp.py`
- `tests/unit/components/ml/onnx/test_ml_pipeline.py`
- `tests/unit/services/test_discovery_worker_private_helpers.py`
- `tests/unit/workflows/processing/test_process_file_wf.py`

<a id="20261225-230718-a-song-with-changed-tags-is-always-queued-for-its-file"></a>

## A song with changed tags is always queued for its file

Intent `20261225-230718-a-song-with-changed-tags-is-always-queued-for-its-file`, version 1

A song whose tags change stays queued until its file holds them: it is queued before a curation change lands, and it is queued again when it is edited while its file is being written.

Served by:

- [A file that cannot be written is tried a few times and then left for a later run](curate.md#20261221-061019-tag-write-reconciliation-uses-bounded-retries-and-reports-partial-comple)
- [A tag exists only while a song carries it](curate.md#20261222-034755-a-curation-edit-queues-every-affected-song-s-file-for-rewrite-before-the)
- [A run that leaves files behind ends as partial and delays the Navidrome rescan](curate.md#20261225-230730-a-run-that-leaves-files-behind-ends-as-partial-and-delays-the-navidrome-)

Proven by:

- `tests/characterization/tag_curation_lifecycle/test_tag_curation_persistence_lifecycle.py`
- `tests/unit/components/library/test_reconciliation_comp.py`
- `tests/unit/services/domain/test_tagging_svc_curation.py`
- `tests/unit/workflows/calibration/test_apply_calibration_wf.py`

<a id="20261223-075510-a-song-s-embedding-stream-stores-float16-embeddings-with-per-patch-loudn"></a>

## A song's embeddings are stored as float16, with the loudness of each patch beside them

Specification `20261223-075510-a-song-s-embedding-stream-stores-float16-embeddings-with-per-patch-loudn`, version 2

Half precision halves the largest table and changes a value by less than 1e-3. The loudness lets silence be left out later without decoding the song again; a silent patch reads exactly -120 dB.

Serves:

- [Moods are always derived from the stored raw scores, and deciding moods never replaces the scores](curate.md#20261224-131634-moods-are-always-derived-from-the-stored-raw-scores-and-raw-scores-are-n)

Proven by:

- `tests/characterization/pg_schema/test_embedding_streams_pg.py`
- `tests/unit/components/ml/inference/test_embedding_stream_comp.py`

<a id="20261223-075510-stored-output-streams-are-matched-to-a-head-and-label-through-the-model-"></a>

## A stored output is tied to its label through the model's output index

Specification `20261223-075510-stored-output-streams-are-matched-to-a-head-and-label-through-the-model-`, version 2

The database id says nothing about the order of the labels. An output that matches no known one is not guessed: its scores are not used, and the song is analysed again.

Serves:

- [Only fully configured, registered ML heads tag songs](analysis.md#20261222-034755-only-fully-configured-registered-ml-heads-tag-songs)

Proven by:

- `tests/unit/components/ml/inference/test_ml_output_stream_store_comp.py`
- `tests/unit/workflows/processing/test_process_file_wf.py`

<a id="20261223-201016-the-number-of-analysis-workers-is-as-many-as-fit-into-free-ram-gpu-memor"></a>

## A worker is counted with what it will need, not with what it holds now

Specification `20261223-201016-the-number-of-analysis-workers-is-as-many-as-fit-into-free-ram-gpu-memor`, version 5

Another worker fits while the need of one is still free in RAM (with a reserve), GPU memory and cores. A running worker is never counted with less than the usual need, because one with its models on the CPU promises less than it needs later. A smaller measured need lets the pool grow; a larger one only holds new workers back. When memory cannot be read the pool keeps its size. The vibe run's memory counts as free, because it leaves when songs are waiting. One worker always runs, since models without room on the GPU run on the CPU.

Serves:

- [Analysis keeps running unattended, with as many workers as the machine has room for](workers.md#20261224-131634-analysis-keeps-running-unattended-with-as-many-workers-as-the-machine-ha)

Proven by:

- `tests/unit/components/ml/resources/test_ml_worker_pool_size_comp.py`
- `tests/unit/components/platform/test_resource_monitor_comp.py`
- `tests/unit/services/infrastructure/test_worker_pool_size_ops.py`

<a id="20261222-034800-ml-workers-admit-models-against-a-promised-measured-or-conservative-vram"></a>

## A worker promises GPU memory before it loads a model

Specification `20261222-034800-ml-workers-admit-models-against-a-promised-measured-or-conservative-vram`, version 6

Several workers would each see the same free memory. Check and promise are one step across processes.

Serves:

- [Model execution stays within the GPU memory measured or allowed for it](analysis.md#20261222-034755-model-execution-stays-within-the-gpu-memory-measured-or-allowed-for-it)
- [A GPU memory promise does not outlive its model or worker](analysis.md#20261225-230643-a-gpu-memory-promise-does-not-outlive-its-model-or-worker)

Proven by:

- `tests/integration/test_vram_concurrent_release.py`
- `tests/unit/components/ml/onnx/test_ml_base.py`
- `tests/unit/persistence/database/test_app_repo.py`

<a id="20261226-024250-analysis-measures-the-sound-of-every-file-that-has-no-source-record"></a>

## Analysis measures the sound of every file that has no source record

Specification `20261226-024250-analysis-measures-the-sound-of-every-file-that-has-no-source-record`, version 1

Files that are never converted would otherwise never be checked. The analysis has already decoded the file at its own sample rate, so the measurement uses that audio and does not open the file again.

Serves:

- [The re-acquire list is rebuilt from the files themselves](curate.md#20261226-024246-the-re-acquire-list-is-rebuilt-from-the-files-themselves)

Proven by:

- `tests/unit/components/conversion/test_conversion_record.py`
- `tests/unit/components/ml/audio/test_ml_audio_comp_source_cutoff.py`
- `tests/unit/services/test_discovery_worker_private_helpers.py`
- `tests/unit/workflows/processing/test_process_file_source_record.py`

<a id="20261225-230718-changing-a-library-s-write-mode-is-confirmed-first"></a>

## Changing a library's write mode is confirmed first

Intent `20261225-230718-changing-a-library-s-write-mode-is-confirmed-first`, version 1

Changing a library's write mode says what will be written and asks for confirmation; cancelling changes nothing. With automatic writing on, a confirmed change starts writing what waits at once.

Proven by:

- `tests/unit/interfaces/web/test_library_auto_write_toggle.py`
- `tests/unit/services/test_pipeline_job_endings.py`
- `ui/src/areas/home/WriteModeConfirm.test.tsx`

<a id="20261221-061056-calibration-freshness-is-tracked-by-a-global-calibration-hash-and-null-s"></a>

## Changing what a calibration writes makes every song outdated, not only a new calibration

Specification `20261221-061056-calibration-freshness-is-tracked-by-a-global-calibration-hash-and-null-s`, version 9

The calibration version is a hash of the percentiles and the cut-offs Nomarr ships, of the labels of the heads' outputs and of the format of what applying them writes. When a start finds that it differs from the stored one, calibrated songs go back to not calibrated. Changed thresholds send them back too; an analysis that read the old thresholds reads them again after it has published, and sends its own song back when they changed.

Serves:

- [Moods are always derived from the stored raw scores, and deciding moods never replaces the scores](curate.md#20261224-131634-moods-are-always-derived-from-the-stored-raw-scores-and-raw-scores-are-n)

Proven by:

- `tests/characterization/pg_schema/test_calibration_version_refresh_pg.py`
- `tests/unit/components/ml/calibration/test_ml_calibration_comp.py`
- `tests/unit/persistence/api/test_mood_contract.py`
- `tests/unit/services/test_discovery_worker_private_helpers.py`

<a id="20261224-131849-each-backbone-s-embeddings-are-computed-once-per-song-and-shared-by-its-"></a>

## Each backbone's embeddings are computed once per song and shared by its heads

Specification `20261224-131849-each-backbone-s-embeddings-are-computed-once-per-song-and-shared-by-its-`, version 1

Embeddings are computed once per file, reused by every head of that backbone, and released before the next backbone runs. Loading and running a backbone is the expensive part of an analysis.

Serves:

- [A song gets every head's result whichever way the models run](analysis.md#20261222-034757-a-fused-graph-runs-only-with-the-exact-model-files-and-heads-it-was-buil)
- [Analysis leaves the host machine usable](workers.md#20261224-131634-analysis-leaves-the-host-machine-usable)

Proven by:

- `tests/unit/components/ml/onnx/test_ml_pipeline.py`

<a id="20261221-061056-the-production-ml-base-image-builds-a-minimal-essentia-from-pinned-sourc"></a>

## Essentia is built from source with only the algorithms Nomarr uses

Specification `20261221-061056-the-production-ml-base-image-builds-a-minimal-essentia-from-pinned-sourc`, version 5

The published package lacks Nomarr's fixes. It is built in the base image on the CUDA runtime that the GPU models need, and the build tools are removed afterwards. The build is refused when the GPU provider, the audio loader or chromaprint do not work.

Serves:

- [The production image holds only what runs and is built from pinned sources](requirements.md#20261222-023508-the-production-image-holds-only-what-runs-and-is-built-from-pinned-sourc)
- [Essentia stays behind the two audio modules](analysis.md#20261222-034755-essentia-stays-behind-the-two-audio-modules)

<a id="20261222-034755-essentia-stays-behind-the-two-audio-modules"></a>

## Essentia stays behind the two audio modules

Intent `20261222-034755-essentia-stays-behind-the-two-audio-modules`, version 1

Only ml_audio_comp.py and ml_preprocess_comp.py import Essentia, because the development environment does not carry it.

Served by:

- [Essentia is built from source with only the algorithms Nomarr uses](analysis.md#20261221-061056-the-production-ml-base-image-builds-a-minimal-essentia-from-pinned-sourc)

Proven by:

- `tests/test_architecture_qc.py`

<a id="20261225-230658-every-analysed-song-is-decided-again-when-moods-are-decided-differently"></a>

## Every analysed song is decided again when moods are decided differently

Intent `20261225-230658-every-analysed-song-is-decided-again-when-moods-are-decided-differently`, version 1

When a release changes the calibration, or a head's thresholds are changed, every analysed song is decided again in the background from its stored scores, without its audio. A restart in between carries on, and songs analysed meanwhile are included.

Served by:

- [Scores are rescaled between a 5th and a 95th percentile that Nomarr ships, not those of the user's library](analysis.md#20261221-073411-calibration-rescales-a-raw-score-linearly-between-p5-and-p95)
- [Thresholds do not change while moods are being updated](workers.md#20261223-194624-generating-calibration-and-applying-it-do-not-run-at-the-same-time)

Proven by:

- `tests/unit/services/test_pipeline_job_endings.py`

<a id="20261224-131930-every-gpu-model-call-has-the-full-batch-shape"></a>

## Every GPU model call has the full batch shape

Specification `20261224-131930-every-gpu-model-call-has-the-full-batch-shape`, version 1

ONNX Runtime's CUDA provider keeps workspace for each input shape, so a new shape per song grows GPU memory. A short final batch of a separate model is therefore filled by repeating its last row, a fused graph pads as its manifest says, and the results of the added rows are dropped. The filling looks like waste and is not.

Serves:

- [Model execution stays within the GPU memory measured or allowed for it](analysis.md#20261222-034755-model-execution-stays-within-the-gpu-memory-measured-or-allowed-for-it)

Proven by:

- `tests/unit/components/ml/onnx/test_run_in_batches.py`

<a id="20261222-034755-every-shipped-fused-graph-states-its-licence-attribution-and-changes"></a>

## Every model file Nomarr changes or derives states its licence, attribution and changes

Intent `20261222-034755-every-shipped-fused-graph-states-its-licence-attribution-and-changes`, version 2

The Essentia models are CC BY-NC-SA 4.0. Each fused graph and each file derived from them states that licence with its URL, credit to the Music Technology Group with the non-commercial notice, that it is modified, and the exact changes made, matching how it was built.

Served by:

- [The mood mix's weights are derived from the shipped heads at image build](research.md#20261221-073411-the-shipped-mood-head-weights-reproduce-the-onnx-mood-heads)

Proven by:

- `tests/unit/components/ml/onnx/test_pipeline_model_license.py`
- `tests/unit/components/ml/segmentation/test_ml_mood_subspace_comp.py`

<a id="20261222-034755-gpu-health-probing-runs-apart-from-the-application-so-a-hung-probe-leave"></a>

## GPU health probing runs apart from the application, so a hung probe leaves the application responsive

Intent `20261222-034755-gpu-health-probing-runs-apart-from-the-application-so-a-hung-probe-leave`, version 3

The application reads the last published GPU snapshot and never asks the GPU itself. Before the first snapshot the GPU counts as unavailable.

Served by:

- [The GPU is probed by a separate process, with a time limit](analysis.md#20261222-034800-gpu-health-is-probed-by-a-separate-process-and-supervised-by-the-info-se)
- [Without an answer from nvidia-smi the application finds no usable GPU](analysis.md#20261225-230750-without-an-answer-from-nvidia-smi-the-application-finds-no-usable-gpu)

<a id="20261222-034800-inference-runs-on-bounded-long-lived-thread-pools"></a>

## Inference runs on a few long-lived threads

Specification `20261222-034800-inference-runs-on-bounded-long-lived-thread-pools`, version 3

CUDA keeps a context for every thread that ever called it, so new threads would use up GPU memory.

Serves:

- [Analysis leaves the host machine usable](workers.md#20261224-131634-analysis-leaves-the-host-machine-usable)

<a id="20261222-034755-model-execution-stays-within-the-gpu-memory-measured-or-allowed-for-it"></a>

## Model execution stays within the GPU memory measured or allowed for it

Intent `20261222-034755-model-execution-stays-within-the-gpu-memory-measured-or-allowed-for-it`, version 5

A GPU model load fits within the memory the fleet measured or conservatively allowed, after outstanding promises. A model that does not fit runs on CPU, and when the memory of the GPU cannot be read, no model is loaded on it.

Served by:

- [On the GPU a backbone and its heads run as one fused graph; the CPU never uses one](analysis.md#20261221-073411-on-the-gpu-a-backbone-runs-through-a-fused-graph-only-if-its-manifest-li)
- [GPU memory is read for the card the models load on](workers.md#20261221-073411-vram-telemetry-sums-all-gpus-and-reports-zero-with-an-error-string-on-fa)
- [A worker promises GPU memory before it loads a model](analysis.md#20261222-034800-ml-workers-admit-models-against-a-promised-measured-or-conservative-vram)
- [Models that went to the CPU for lack of GPU memory go back when there is room](workers.md#20261223-201016-models-that-went-to-the-cpu-for-lack-of-gpu-memory-go-back-to-the-gpu-wh)
- [When memory use per process is unknown, the lower estimate of free GPU memory counts](analysis.md#20261224-111124-without-memory-use-per-process-the-lower-estimate-of-free-gpu-memory-cou)
- [Every GPU model call has the full batch shape](analysis.md#20261224-131930-every-gpu-model-call-has-the-full-batch-shape)
- [A failed reading of GPU memory is not free room](workers.md#20261225-230741-a-failed-reading-of-gpu-memory-is-not-free-room)
- [A model proves its need by running its largest input while it loads](analysis.md#20261225-230750-a-model-proves-its-need-by-running-its-largest-input-while-it-loads)

Proven by:

- `tests/unit/components/ml/onnx/test_ml_base.py`
- `tests/unit/components/ml/resources/test_ml_vram_coordinator_comp.py`

<a id="20261222-024306-decoding-a-song-leaves-no-memory-behind-whatever-other-streams-the-file-"></a>

## Nomarr's Essentia build frees the packets of streams it skips

Specification `20261222-024306-decoding-a-song-leaves-no-memory-behind-whatever-other-streams-the-file-`, version 3

The stock build leaks them, so every song with embedded cover art would make the worker grow.

Serves:

- [Analysis leaves the host machine usable](workers.md#20261224-131634-analysis-leaves-the-host-machine-usable)

Proven by:

- `tests/unit/components/ml/audio/test_ml_audio_comp_memory.py`

<a id="20261222-024306-a-song-decode-does-not-stop-the-worker-s-other-threads-and-several-decod"></a>

## Nomarr's Essentia build releases the Python lock while it computes

Specification `20261222-024306-a-song-decode-does-not-stop-the-worker-s-other-threads-and-several-decod`, version 4

The stock build holds it, so a long decode would stop the worker's health messages and the worker would be taken for dead. Songs can be decoded on several threads at once without crashing.

Serves:

- [A worker's reported health matches its real state](workers.md#20261222-034755-a-worker-s-reported-health-matches-its-real-state)
- [Analysis leaves the host machine usable](workers.md#20261224-131634-analysis-leaves-the-host-machine-usable)

Proven by:

- `tests/unit/components/ml/audio/test_ml_audio_comp_threads.py`

<a id="20261221-073411-on-the-gpu-a-backbone-runs-through-a-fused-graph-only-if-its-manifest-li"></a>

## On the GPU a backbone and its heads run as one fused graph; the CPU never uses one

Specification `20261221-073411-on-the-gpu-a-backbone-runs-through-a-fused-graph-only-if-its-manifest-li`, version 5

One session per backbone saves a copy to and from the GPU for every head.

Serves:

- [Model execution stays within the GPU memory measured or allowed for it](analysis.md#20261222-034755-model-execution-stays-within-the-gpu-memory-measured-or-allowed-for-it)
- [A song gets every head's result whichever way the models run](analysis.md#20261222-034757-a-fused-graph-runs-only-with-the-exact-model-files-and-heads-it-was-buil)

Proven by:

- `tests/unit/components/ml/onnx/test_ml_cache_pipelines.py`

<a id="20261222-034755-only-fully-configured-registered-ml-heads-tag-songs"></a>

## Only fully configured, registered ML heads tag songs

Intent `20261222-034755-only-fully-configured-registered-ml-heads-tag-songs`, version 3

A head runs only when every output is registered and labelled; removing a model file removes its registration.

Served by:

- [A head's output labels come from its own Essentia metadata](analysis.md#20261221-073411-each-shipped-head-s-output-labels-come-from-that-head-s-own-essentia-met)
- [A stored output is tied to its label through the model's output index](analysis.md#20261223-075510-stored-output-streams-are-matched-to-a-head-and-label-through-the-model-)
- [A class that says only that a quality was not found is named Not plus that quality](analysis.md#20261225-230741-a-class-that-says-only-that-a-quality-was-not-found-is-named-not-plus-th)

Proven by:

- `tests/unit/components/ml/onnx/test_ml_discovery_heads.py`
- `tests/unit/components/ml/onnx/test_ml_model_registry_comp.py`
- `tests/unit/workflows/platform/test_register_ml_models_wf.py`

<a id="20261225-230644-registering-an-ml-model-again-keeps-what-was-configured-for-it"></a>

## Registering an ML model again keeps what was configured for it

Intent `20261225-230644-registering-an-ml-model-again-keeps-what-was-configured-for-it`, version 1

Registering a model again keeps what was configured for it.

Proven by:

- `tests/unit/components/ml/onnx/test_ml_model_registry_comp.py`
- `tests/unit/persistence/api/test_ml_db.py`

<a id="20261221-073411-calibration-rescales-a-raw-score-linearly-between-p5-and-p95"></a>

## Scores are rescaled between a 5th and a 95th percentile that Nomarr ships, not those of the user's library

Specification `20261221-073411-calibration-rescales-a-raw-score-linearly-between-p5-and-p95`, version 6

Heads use only a part of their range and each a different one. p5 becomes 0, p95 becomes 1, and scores beyond them clamp, so a few extreme songs do not set the scale. Each label of each head has its own pair, measured once over the pooled scores of 46,668 songs of mixed genres. Measuring them per library was dropped: leaving the largest genre out of the measurement moves 2.8% of the moods, less than the 4.5% that differ between two copies of one recording, while a library of a single genre with a scale of its own moves 10% and more, because it ranks its songs only against each other.

Serves:

- [Every analysed song is decided again when moods are decided differently](analysis.md#20261225-230658-every-analysed-song-is-decided-again-when-moods-are-decided-differently)

Proven by:

- `tests/unit/components/ml/calibration/test_ml_calibration_comp.py`
- `tests/unit/components/ml/inference/test_tier_cutoffs.py`
- `tests/unit/facades/test_calibration_thresholds.py`

<a id="20261225-230658-songs-whose-moods-cannot-be-decided-are-reported-not-retried"></a>

## Songs whose moods cannot be decided are reported, not retried

Intent `20261225-230658-songs-whose-moods-cannot-be-decided-are-reported-not-retried`, version 1

A song that cannot be decided stays waiting, and Home shows that with the reason; the run is not repeated by itself.

Proven by:

- `tests/unit/interfaces/web/test_calibration_if.py`
- `tests/unit/services/test_discovery_worker_private_helpers.py`
- `tests/unit/services/test_pipeline_job_endings.py`
- `tests/unit/workflows/calibration/test_apply_calibration_wf.py`
- `ui/src/lib/pipelineSteps.test.ts`
- `ui/src/lib/stage.test.ts`

<a id="20261225-230726-tag-writing-claims-only-files-that-are-out-of-date"></a>

## Tag writing claims only files that are out of date

Specification `20261225-230726-tag-writing-claims-only-files-that-are-out-of-date`, version 1

Only files whose recorded state differs from the wanted one are claimed for writing.

Serves:

- [Writing tags into files is a step of its own that the user controls per library](analysis.md#20261224-131634-writing-tags-into-files-is-a-step-of-its-own-that-the-user-controls-per-)

<a id="20261221-102010-a-tag-reconciliation-batch-writes-up-to-8-files-at-once"></a>

## Tag writing works on a fixed number of files at once

Specification `20261221-102010-a-tag-reconciliation-batch-writes-up-to-8-files-at-once`, version 5

One at a time is impractically slow on a network-backed library. The number (WRITE_CONCURRENCY) stays under the database connection pool, since each write holds a connection while it updates state.

Serves:

- [Work over a library or a result page runs a fixed number of queries and holds one batch in memory](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)
- [Writing tags into files is a step of its own that the user controls per library](analysis.md#20261224-131634-writing-tags-into-files-is-a-step-of-its-own-that-the-user-controls-per-)
- [Page, batch and result sizes are bounded and the work ends inside the statement timeout](requirements.md#20261225-230622-page-batch-and-result-sizes-are-bounded-and-the-work-ends-inside-the-sta)

Proven by:

- `tests/unit/workflows/processing/test_reconcile_library_tags_wf.py`

<a id="20261225-230718-tags-waiting-to-be-written-can-always-be-seen"></a>

## Tags waiting to be written can always be seen

Intent `20261225-230718-tags-waiting-to-be-written-can-always-be-seen`, version 1

What still waits to be written can always be seen.

Proven by:

- `tests/unit/interfaces/web/test_tag_curation_if.py`
- `tests/unit/services/domain/test_tagging_svc_query.py`
- `ui/src/lib/pipelineSteps.test.ts`

<a id="20261221-061018-nomarr-inference-uses-the-frozen-essentia-compatible-log-mel-model-front"></a>

## The audio frontend reproduces Essentia's exactly and is not tuned

Specification `20261221-061018-nomarr-inference-uses-the-frozen-essentia-compatible-log-mel-model-front`, version 7

The models were trained on Essentia's features, and a small difference in them changes the scores without an error. Effnet and Musicnn use 96-bin Slaney mel power bands from 0–8 kHz with 512-sample frames, 256-sample hops, zero-phase windowing without padding, log10(10000*x+1) compression, and respectively 128-frame/93-frame-hop and 187-frame/128-frame-hop patches; VGGish and Yamnet use 64-bin HTK mel magnitude bands from 125–7500 Hz with 400-sample frames, 160-sample hops, 112-sample zero padding, log(mel+0.01) compression, and non-overlapping 96-frame patches.

Serves:

- [Moods are always derived from the stored raw scores, and deciding moods never replaces the scores](curate.md#20261224-131634-moods-are-always-derived-from-the-stored-raw-scores-and-raw-scores-are-n)

Proven by:

- `tests/unit/components/ml/audio/test_ml_mel_frontend_comp.py`
- `tests/unit/components/ml/audio/test_ml_preprocess_comp_mel.py`
- `tests/unit/components/ml/inference/test_embedding_stream_comp.py`

<a id="20261222-034800-gpu-health-is-probed-by-a-separate-process-and-supervised-by-the-info-se"></a>

## The GPU is probed by a separate process, with a time limit

Specification `20261222-034800-gpu-health-is-probed-by-a-separate-process-and-supervised-by-the-info-se`, version 4

nvidia-smi can hang for good when the driver has a problem, and a hung call cannot be stopped from inside. The process publishes what it reads through the database, and is started again when it is reported dead.

Serves:

- [GPU health probing runs apart from the application, so a hung probe leaves the application responsive](analysis.md#20261222-034755-gpu-health-probing-runs-apart-from-the-application-so-a-hung-probe-leave)

Proven by:

- `tests/unit/services/test_info_svc_gpu_restart.py`

<a id="20261224-131849-the-mood-heads-stay-on-musicnn-unless-a-pre-registered-held-out-test-say"></a>

## The mood heads stay on musicnn unless a pre-registered held-out test says otherwise

Specification `20261224-131849-the-mood-heads-stay-on-musicnn-unless-a-pre-registered-held-out-test-say`, version 1

Nomarr's mood heads run on the musicnn backbone. A switch needs a pre-registered held-out test on independently labelled songs with a paired bootstrap per mood; a single accuracy figure, a vendor's figure or a library-wide agreement number is not grounds to switch. The 2026-12-23 test (7,006 labelled songs, switch only if effnet wins at least 3 moods and musicnn wins none) gave effnet 0 wins, musicnn 2 (sad, danceable) and 4 ties.

Serves:

- [Moods are always derived from the stored raw scores, and deciding moods never replaces the scores](curate.md#20261224-131634-moods-are-always-derived-from-the-stored-raw-scores-and-raw-scores-are-n)

<a id="20261223-060106-installing-the-vibe-model-does-not-change-the-model-suite-hash"></a>

## The vibe model is left out of the version that marks songs for analysis

Specification `20261223-060106-installing-the-vibe-model-does-not-change-the-model-suite-hash`, version 3

Every analysed song carries a hash of the models that tagged it. If text search's files were part of it, adding or updating them would send the whole library back to analysis.

Serves:

- [Text search only uses vectors made by the installed model](explore.md#20261224-131634-text-search-only-uses-vectors-made-by-the-installed-model)

Proven by:

- `tests/unit/components/ml/onnx/test_vibe_model_suite_hash.py`

<a id="20261224-111124-without-memory-use-per-process-the-lower-estimate-of-free-gpu-memory-cou"></a>

## When memory use per process is unknown, the lower estimate of free GPU memory counts

Specification `20261224-111124-without-memory-use-per-process-the-lower-estimate-of-free-gpu-memory-cou`, version 3

Without it, memory that is both promised and in use cannot be told apart. Free memory is then the lower of two estimates: after what is used now, and after what is promised.

Serves:

- [Model execution stays within the GPU memory measured or allowed for it](analysis.md#20261222-034755-model-execution-stays-within-the-gpu-memory-measured-or-allowed-for-it)

Proven by:

- `tests/unit/components/ml/resources/test_ml_vram_coordinator_comp.py`

<a id="20261225-230643-whether-the-gpu-probe-is-alive-is-shown-apart-from-what-it-last-read"></a>

## Whether the GPU probe is alive is shown apart from what it last read

Intent `20261225-230643-whether-the-gpu-probe-is-alive-is-shown-apart-from-what-it-last-read`, version 1

Whether the probe is still alive is shown apart from what it last read.

<a id="20261225-230750-without-an-answer-from-nvidia-smi-the-application-finds-no-usable-gpu"></a>

## Without an answer from nvidia-smi the application finds no usable GPU

Specification `20261225-230750-without-an-answer-from-nvidia-smi-the-application-finds-no-usable-gpu`, version 1

A missing or unanswered nvidia-smi means there is no usable GPU.

Serves:

- [GPU health probing runs apart from the application, so a hung probe leaves the application responsive](analysis.md#20261222-034755-gpu-health-probing-runs-apart-from-the-application-so-a-hung-probe-leave)

Proven by:

- `tests/unit/components/platform/test_resource_monitor_comp.py`

<a id="20261224-131634-writing-tags-into-files-is-a-step-of-its-own-that-the-user-controls-per-"></a>

## Writing tags into files is a step of its own that the user controls per library

Intent `20261224-131634-writing-tags-into-files-is-a-step-of-its-own-that-the-user-controls-per-`, version 4

The database holds Nomarr's tags and the files are projections of it. Computing or curating tags never touches a file; a separate step writes them, only where the library's write mode allows it, and by itself only when automatic writing is on.

Served by:

- [A library writes no Nomarr tags, only moods, or everything](analysis.md#20261221-061019-library-tag-files-are-projections-reconciled-from-database-truth-by-an-e)
- [A file's own field is rewritten only when its values differ from the database](curate.md#20261221-073412-curated-standard-tags-are-written-back-into-the-file-s-own-fields-change)
- [Tag writing works on a fixed number of files at once](analysis.md#20261221-102010-a-tag-reconciliation-batch-writes-up-to-8-files-at-once)
- [A tag exists only while a song carries it](curate.md#20261222-034755-a-curation-edit-queues-every-affected-song-s-file-for-rewrite-before-the)
- [A file another app changed keeps that app's edits unless the user chooses otherwise](curate.md#20261222-034755-a-file-another-app-changed-keeps-that-app-s-edits-unless-the-request-s-o)
- [A tag write replaces the audio file whole or keeps the original](curate.md#20261222-034755-a-tag-write-replaces-the-audio-file-whole-or-keeps-the-original)
- [Nomarr's file tags use short names that other music apps can show and filter on](curate.md#20261222-040328-nomarr-s-file-tags-use-short-names-that-other-music-apps-can-show-and-fi)
- [A conversion writes the Nomarr tags into the new file itself](curate.md#20261224-131930-a-conversion-writes-the-nomarr-tags-into-the-new-file-itself)
- [A tag write's backup and temporary files are not ingested by the scanner](curate.md#20261225-230643-a-tag-write-s-backup-and-temporary-files-are-not-ingested-by-the-scanner)
- [A library that writes no tags is not converted](curate.md#20261225-230718-a-library-that-writes-no-tags-is-not-converted)
- [Curate offers edits only to the tags that go back into files](curate.md#20261225-230741-curate-offers-edits-only-to-the-tags-that-go-back-into-files)
- [Tag writing claims only files that are out of date](analysis.md#20261225-230726-tag-writing-claims-only-files-that-are-out-of-date)

Proven by:

- `tests/unit/interfaces/web/test_library_auto_write_toggle.py`
- `tests/unit/interfaces/web/test_tag_curation_if.py`
- `tests/unit/services/test_pipeline_job_endings.py`
- `ui/src/areas/home/Home.test.tsx`
