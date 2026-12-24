# Analysis and calibration

[All specifications](README.md)

<a id="20261221-073411-a-failing-fused-graph-falls-back-to-the-separate-models-for-the-same-son"></a>

## A failing fused graph falls back to the separate models for the same song

Specification `20261221-073411-a-failing-fused-graph-falls-back-to-the-separate-models-for-the-same-son`, version 3

A backbone whose fused graph raises on a song is dropped from the pipeline cache and that same song is processed through the separate backbone and head models (no precomputed scores, no loudness from the fused graph).

Serves:

- [A failure is recorded against the song, backbone or head that failed, and the rest of the pipeline carries on](analysis.md#20261222-034755-a-failure-is-recorded-against-the-song-backbone-or-head-that-failed-and-)
- [Each backbone's embeddings are computed once per song and shared by its heads](analysis.md#20261222-034755-each-backbone-s-embeddings-are-computed-once-per-song-and-shared-by-its-)

Proven by:

- `tests/unit/components/ml/onnx/test_ml_cache_pipelines.py`
- `tests/unit/workflows/processing/test_process_file_wf.py`

<a id="20261222-034755-a-failure-is-recorded-against-the-song-backbone-or-head-that-failed-and-"></a>

## A failure is recorded against the song, backbone or head that failed, and the rest of the pipeline carries on

Intent `20261222-034755-a-failure-is-recorded-against-the-song-backbone-or-head-that-failed-and-`, version 1

When decoding, a backbone or a head fails for a song, the failure is recorded against what failed and the other backbones, heads and songs still run. The song stays in the library.

Served by:

- [A failing fused graph falls back to the separate models for the same song](analysis.md#20261221-073411-a-failing-fused-graph-falls-back-to-the-separate-models-for-the-same-son)
- [One failing backbone or head does not stop the others](analysis.md#20261221-073411-one-failing-backbone-or-head-does-not-stop-the-others)
- [Undecodable audio ends as a crash with no tags; the song is kept and marked errored until it changes or is retried](analysis.md#20261221-073411-undecodable-audio-ends-as-a-retryable-crash-with-no-tags-and-the-song-ke)
- [When every backbone rejects the audio all heads are reported skipped with no tags](analysis.md#20261221-073411-when-every-backbone-rejects-the-audio-all-heads-are-reported-skipped-wit)

Proven by:

- `tests/unit/services/test_discovery_worker_private_helpers.py`
- `tests/unit/workflows/processing/test_process_file_wf.py`

<a id="20261222-071505-a-folder-that-only-nomarr-s-own-tag-writes-changed-keeps-its-quick-scan-"></a>

## A folder that only Nomarr's own tag writes changed keeps its quick-scan cache

Specification `20261222-071505-a-folder-that-only-nomarr-s-own-tag-writes-changed-keeps-its-quick-scan-`, version 1

Each tag-write batch reads every folder it writes in (mtime and audio file count) before the first write and after the last write in that folder. The folder's cached mtime then moves from the before value to the after value in one compare-and-set, only when the cache still holds the before mtime and file count and the audio file count is unchanged. Otherwise the cache is left alone and the next scan reads the folder. The library root has no cache record and is never updated. An outside rename-replace in the same folder between our last write and the after read is not detected until a full scan; that window is accepted.

Proven by:

- `tests/unit/components/library/test_folder_cache_own_writes.py`
- `tests/unit/persistence/database/test_folder_repo_advance.py`
- `tests/unit/workflows/processing/test_reconcile_library_tags_wf.py`

<a id="20261221-073411-a-fused-graph-is-valid-only-while-every-source-model-file-is-installed-a"></a>

## A fused graph is validated against the sha256 of every source model file listed in its manifest

Specification `20261221-073411-a-fused-graph-is-valid-only-while-every-source-model-file-is-installed-a`, version 3

A fused graph is valid only while every source model file it was built from is installed and byte-identical (sha256 recorded in the manifest); a changed, removed or added head or backbone file, a missing graph file or a missing manifest retires it and the separate models run instead.

Serves:

- [Each backbone's embeddings are computed once per song and shared by its heads](analysis.md#20261222-034755-each-backbone-s-embeddings-are-computed-once-per-song-and-shared-by-its-)
- [A fused graph runs only with the exact model files and heads it was built from](analysis.md#20261222-034757-a-fused-graph-runs-only-with-the-exact-model-files-and-heads-it-was-buil)

Proven by:

- `tests/unit/components/ml/onnx/test_ml_pipeline_manifest.py`

<a id="20261222-034757-a-fused-graph-runs-only-with-the-exact-model-files-and-heads-it-was-buil"></a>

## A fused graph runs only with the exact model files and heads it was built from

Intent `20261222-034757-a-fused-graph-runs-only-with-the-exact-model-files-and-heads-it-was-buil`, version 1

A fused graph is used while every model file it was built from is installed unchanged and it covers every head the cache runs. Otherwise the separate models run.

Serves:

- [Each backbone's embeddings are computed once per song and shared by its heads](analysis.md#20261222-034755-each-backbone-s-embeddings-are-computed-once-per-song-and-shared-by-its-)

Served by:

- [A fused graph is validated against the sha256 of every source model file listed in its manifest](analysis.md#20261221-073411-a-fused-graph-is-valid-only-while-every-source-model-file-is-installed-a)
- [On the GPU a backbone runs through one fused graph, with its CUDA options and padding flag taken from the manifest](analysis.md#20261221-073411-on-the-gpu-a-backbone-runs-through-a-fused-graph-only-if-its-manifest-li)

<a id="20261222-043633-a-head-score-is-the-head-output-s-calibrated-score-and-a-head-output-wit"></a>

## A head score is the head output's calibrated score, and a head output without calibration gets no score

Specification `20261222-043633-a-head-score-is-the-head-output-s-calibrated-score-and-a-head-output-wit`, version 1

Applying calibration pools each head output's stored stream and rescales it with that output's library calibration (p5/p95); that value is the head score tag. An output with no calibration has no score tag, so raw model output never reaches a file. A calibration change re-publishes the scores and queues a file write only for songs whose scores changed.

Serves:

- [Nomarr's file tags use short names that other music apps can show and filter on](curate.md#20261222-040328-nomarr-s-file-tags-use-short-names-that-other-music-apps-can-show-and-fi)

Proven by:

- `tests/unit/components/tagging/test_head_scores_from_outputs.py`
- `tests/unit/persistence/api/test_mood_owner.py`
- `tests/unit/workflows/calibration/test_apply_calibration_wf.py`
- `tests/unit/workflows/calibration/test_write_calibrated_tags_wf.py`

<a id="20261221-073411-a-head-threshold-set-with-out-of-range-unordered-or-unknown-fields-is-re"></a>

## A head threshold set with out-of-range, unordered or unknown fields is refused

Specification `20261221-073411-a-head-threshold-set-with-out-of-range-unordered-or-unknown-fields-is-re`, version 2

A threshold set is refused when a cut-off is outside (0, 1] or not a number, when the cut-offs are not non-decreasing (loose, regular, strict) or the caps not non-decreasing, or when a field is unknown.

Serves:

- [Writes are idempotent and no failure is silent](requirements.md#20261221-101950-a-refused-or-failed-write-changes-nothing)
- [Mood tiers are derived from stored raw scores](requirements.md#20261221-101950-mood-tiers-and-shares-are-derived-from-stored-raw-scores)

Proven by:

- `tests/unit/components/ml/inference/test_head_thresholds.py`

<a id="20261221-073411-a-head-s-tier-is-decided-by-its-own-cut-offs-and-limited-by-its-own-stab"></a>

## A head's tier is decided by its own cut-offs and limited by its own stability caps

Specification `20261221-073411-a-head-s-tier-is-decided-by-its-own-cut-offs-and-limited-by-its-own-stab`, version 3

A head's tier (low, medium, high) is decided by its own loose, regular and strict cut-offs and limited by its own stability caps (maximum standard deviation for strict, regular and any; the defaults are constants in nomarr/helpers/constants): a score whose spread exceeds a cap drops to a lower tier. Tag reconstruction applies the thresholds by head name.

Serves:

- [Mood tiers are derived from stored raw scores](requirements.md#20261221-101950-mood-tiers-and-shares-are-derived-from-stored-raw-scores)

Proven by:

- `tests/unit/components/ml/inference/test_head_thresholds.py`
- `tests/unit/components/ml/inference/test_ml_head_pipeline_comp.py`

<a id="20261222-024306-a-song-decode-does-not-stop-the-worker-s-other-threads-and-several-decod"></a>

## A song decode does not stop the worker's other threads, and several decodes run at once

Specification `20261222-024306-a-song-decode-does-not-stop-the-worker-s-other-threads-and-several-decod`, version 2

Nomarr's Essentia bindings release the Python GIL while an algorithm computes, so a long decode does not stall the worker's other threads (its health frames keep going), and songs can be decoded on several threads at once without crashing.

Serves:

- [Worker processes stay inside the host resource budget](requirements.md#20261222-023508-worker-processes-stay-inside-the-host-resource-budget)

Proven by:

- `tests/unit/components/ml/audio/test_ml_audio_comp_threads.py`

<a id="20261223-075510-a-song-s-embedding-stream-stores-float16-embeddings-with-per-patch-loudn"></a>

## A song's embedding stream stores float16 embeddings with per-patch loudness in dB, silence reading as -120 dB

Specification `20261223-075510-a-song-s-embedding-stream-stores-float16-embeddings-with-per-patch-loudn`, version 1

Building a song's per-patch embedding stream keeps each embedding at float16 precision (1e-3 round trip) and records each patch's loudness in dB from its own samples, so a silent patch reads exactly -120 dB and an audible one reads its true level. Why: segmentation research needs the embeddings compactly stored and silence droppable later.

Proven by:

- `tests/unit/components/ml/inference/test_embedding_stream_comp.py`

<a id="20261223-075510-a-song-s-raw-output-streams-read-back-ordered-by-output-index"></a>

## A song's raw output streams read back ordered by output index

Specification `20261223-075510-a-song-s-raw-output-streams-read-back-ordered-by-output-index`, version 1

Reading a song's stored raw output streams returns all of them sorted by output index, then output id.

Proven by:

- `tests/unit/components/ml/inference/test_ml_output_stream_store_comp.py`

<a id="20261221-102010-a-tag-reconciliation-batch-writes-up-to-8-files-at-once"></a>

## A tag-reconciliation batch writes a fixed number of files at once

Specification `20261221-102010-a-tag-reconciliation-batch-writes-up-to-8-files-at-once`, version 2

A tag-reconciliation batch writes a fixed number of files at once, set by WRITE_CONCURRENCY (a constant in nomarr/helpers/constants), because serial writes on network-backed libraries are impractically slow. The number stays under the database connection pool, since each write holds a connection while it updates state.

Serves:

- [Tag writeback SHALL be explicit, observable, and separate from tag computation](requirements.md#20261221-061019-tag-writeback-shall-be-explicit-observable-and-separate-from-tag-computa)
- [Work over a library or a result page is set-based and bounded](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)

Proven by:

- `tests/unit/workflows/processing/test_reconcile_library_tags_wf.py`

<a id="20261221-061020-bulk-calibration-apply-is-non-blocking-and-reports-progress"></a>

## Bulk calibration apply is non-blocking and reports progress

Specification `20261221-061020-bulk-calibration-apply-is-non-blocking-and-reports-progress`, version 3

Starting a bulk apply returns started or already_running immediately. Status exposes running/completed/error state, per-file progress, and processed, failed and total counts.

Serves:

- [Mood tiers are derived from stored raw scores](requirements.md#20261221-101950-mood-tiers-and-shares-are-derived-from-stored-raw-scores)
- [Calibration is persisted state that can be regenerated, exported and cleared without rerunning inference](requirements.md#20261222-023508-calibration-is-persisted-state-that-can-be-regenerated-exported-and-clea)

Proven by:

- `tests/unit/interfaces/web/test_calibration_if.py`

<a id="20261221-061056-calibration-freshness-is-tracked-by-a-global-calibration-hash-and-null-s"></a>

## Calibration freshness is tracked by a global calibration hash and null state is treated as outdated

Specification `20261221-061056-calibration-freshness-is-tracked-by-a-global-calibration-hash-and-null-s`, version 5

Nomarr tracks whether each song's derived mood tags were computed against the current calibration state. The global calibration version is a deterministic hash of the persisted calibration definitions combined with the format of what calibration apply writes, which is bumped whenever that changes. When the current version differs from the stored one, songs that were calibrated are sent back to the not-calibrated state; a song in the not-calibrated state is outdated, and one in the calibrated state is current. If the library has never been calibrated (no stored version), nothing is re-queued.

Serves:

- [Mood tiers are derived from stored raw scores](requirements.md#20261221-101950-mood-tiers-and-shares-are-derived-from-stored-raw-scores)

Proven by:

- `tests/characterization/pg_schema/test_calibration_version_refresh_pg.py`
- `tests/characterization/test_mood_owner_pg.py`
- `tests/unit/components/ml/calibration/test_ml_calibration_comp.py`
- `tests/unit/components/ml/calibration/test_ml_calibration_state_comp.py`
- `tests/unit/interfaces/web/test_calibration_if.py`
- `tests/unit/persistence/database/test_app_repo.py`
- `tests/unit/workflows/calibration/test_generate_calibration_wf.py`
- `tests/unit/workflows/calibration/test_write_calibrated_tags_wf.py`

<a id="20261221-073411-calibration-history-snapshots-are-stored-per-model-head-and-label-and-tr"></a>

## Calibration history snapshots are stored per model, head and label and trimmed to the newest N

Specification `20261221-073411-calibration-history-snapshots-are-stored-per-model-head-and-label-and-tr`, version 4

Calibration history snapshots are stored per (model, head, label) with their own created_at; listing and latest are scoped to that identity; trimming keeps the newest N snapshots of one identity and returns how many were removed, N=0 removes all of them, a negative N is refused; counting is per identity, not model-wide.

Serves:

- [Calibration is persisted state that can be regenerated, exported and cleared without rerunning inference](requirements.md#20261222-023508-calibration-is-persisted-state-that-can-be-regenerated-exported-and-clea)

Proven by:

- `tests/unit/persistence/database/test_calibration_repo.py`

<a id="20261221-073411-calibration-import-matches-entries-to-registered-models-and-skips-unmatc"></a>

## Calibration import matches entries to registered models and skips unmatched or unchanged ones

Specification `20261221-073411-calibration-import-matches-entries-to-registered-models-and-skips-unmatc`, version 4

On import each entry is matched to a registered model by backbone and embedder release date; an entry with no matching model is skipped and counted as no_model and never saved; an entry whose stored state has the same definition hash is skipped unless overwrite is requested; otherwise it is stored with n read back as the sample count. The result reports imported, skipped and no_model counts and the recomputed global version.

Serves:

- [Calibration is persisted state that can be regenerated, exported and cleared without rerunning inference](requirements.md#20261222-023508-calibration-is-persisted-state-that-can-be-regenerated-exported-and-clea)

Proven by:

- `tests/unit/components/ml/calibration/test_ml_calibration_comp.py`
- `tests/unit/workflows/calibration/test_import_calibration_bundle_wf.py`

<a id="20261221-073411-calibration-rescales-a-raw-score-linearly-between-p5-and-p95"></a>

## Calibration rescales a raw score linearly between p5 and p95

Specification `20261221-073411-calibration-rescales-a-raw-score-linearly-between-p5-and-p95`, version 3

A calibrated score is (score - p5) / (p95 - p5) clamped to 0..1: p5 gives 0, p95 gives 1, and scores below or above clamp. Only calibration states carrying both p5 and p95 are used; the lookup is keyed by head and label.

Serves:

- [Mood tiers are derived from stored raw scores](requirements.md#20261221-101950-mood-tiers-and-shares-are-derived-from-stored-raw-scores)
- [Calibration is persisted state that can be regenerated, exported and cleared without rerunning inference](requirements.md#20261222-023508-calibration-is-persisted-state-that-can-be-regenerated-exported-and-clea)

Proven by:

- `tests/unit/components/ml/calibration/test_ml_calibration_comp.py`
- `tests/unit/components/ml/calibration/test_ml_calibration_state_comp.py`
- `tests/unit/components/tagging/test_head_scores_from_outputs.py`

<a id="20261221-061056-calibration-state-is-derived-from-bounded-database-histograms-and-suppor"></a>

## Calibration state is derived from bounded database histograms and supports idempotent recalculation

Specification `20261221-061056-calibration-state-is-derived-from-bounded-database-histograms-and-suppor`, version 4

Calibration generation must derive each model head's p5 and p95 from the current database values using a sparse uniform histogram: numeric Nomarr outputs are grouped into a fixed bounded number of bins, underflow and overflow are counted separately, and percentile values are selected from the cumulative bins. Calibration values must be pooled from each song's stored raw per-segment output stream using the same 10% trimmed-mean pooling as tag reconstruction; generation must not rerun inference. The resulting calibration state is the authoritative persisted result, keyed stably by model, head and label and carrying its definition hash; sidecars and JSON bundles are transport or export artifacts, never the production source of truth. Importing a calibration-state export must validate its declared format, and applying calibration remains a separate operation over already stored raw scores without rerunning ML inference.

Serves:

- [Work over a library or a result page is set-based and bounded](requirements.md#20261221-101950-work-over-a-library-or-a-result-page-is-set-based-and-bounded)
- [Calibration is persisted state that can be regenerated, exported and cleared without rerunning inference](requirements.md#20261222-023508-calibration-is-persisted-state-that-can-be-regenerated-exported-and-clea)

Proven by:

- `tests/unit/components/ml/calibration/test_ml_calibration_comp.py`
- `tests/unit/components/ml/inference/test_head_thresholds.py`
- `tests/unit/persistence/database/test_calibration_repo.py`
- `tests/unit/workflows/calibration/test_generate_calibration_wf.py`
- `tests/unit/workflows/calibration/test_import_calibration_bundle_wf.py`

<a id="20261221-073411-clearing-all-calibration-data-resets-every-song-to-not-calibrated"></a>

## Clearing all calibration data resets every song to not-calibrated

Specification `20261221-073411-clearing-all-calibration-data-resets-every-song-to-not-calibrated`, version 4

Clearing all calibration data removes every calibration state and history snapshot and the stored calibration version and last-run values, moves every song to not-calibrated, and reports how many songs and bookkeeping values changed.

Serves:

- [Removing or clearing library data leaves nothing built from the removed songs](requirements.md#20261221-145102-removing-or-clearing-library-data-leaves-nothing-built-from-the-removed-)
- [Calibration is persisted state that can be regenerated, exported and cleared without rerunning inference](requirements.md#20261222-023508-calibration-is-persisted-state-that-can-be-regenerated-exported-and-clea)

Proven by:

- `tests/unit/components/ml/calibration/test_ml_calibration_state_comp.py`

<a id="20261222-024306-decoding-a-song-leaves-no-memory-behind-whatever-other-streams-the-file-"></a>

## Decoding a song leaves no memory behind, whatever other streams the file holds

Specification `20261222-024306-decoding-a-song-leaves-no-memory-behind-whatever-other-streams-the-file-`, version 1

Decoding an audio file through Nomarr's Essentia build frees every packet it reads, including packets of streams it skips (such as embedded cover art in an m4a), so repeated decodes of the same file do not grow the process's memory.

Serves:

- [Worker processes stay inside the host resource budget](requirements.md#20261222-023508-worker-processes-stay-inside-the-host-resource-budget)

Proven by:

- `tests/unit/components/ml/audio/test_ml_audio_comp_memory.py`

<a id="20261222-034755-each-backbone-s-embeddings-are-computed-once-per-song-and-shared-by-its-"></a>

## Each backbone's embeddings are computed once per song and shared by its heads

Intent `20261222-034755-each-backbone-s-embeddings-are-computed-once-per-song-and-shared-by-its-`, version 1

Embeddings are computed once per file, reused by every head of that backbone, and released before the next backbone runs.

Served by:

- [Nomarr inference uses the frozen Essentia-compatible log-mel model frontend](analysis.md#20261221-061018-nomarr-inference-uses-the-frozen-essentia-compatible-log-mel-model-front)
- [A failing fused graph falls back to the separate models for the same song](analysis.md#20261221-073411-a-failing-fused-graph-falls-back-to-the-separate-models-for-the-same-son)
- [A fused graph is validated against the sha256 of every source model file listed in its manifest](analysis.md#20261221-073411-a-fused-graph-is-valid-only-while-every-source-model-file-is-installed-a)
- [On the GPU a backbone runs through one fused graph, with its CUDA options and padding flag taken from the manifest](analysis.md#20261221-073411-on-the-gpu-a-backbone-runs-through-a-fused-graph-only-if-its-manifest-li)
- [One failing backbone or head does not stop the others](analysis.md#20261221-073411-one-failing-backbone-or-head-does-not-stop-the-others)
- [When every backbone rejects the audio all heads are reported skipped with no tags](analysis.md#20261221-073411-when-every-backbone-rejects-the-audio-all-heads-are-reported-skipped-wit)
- [A fused graph runs only with the exact model files and heads it was built from](analysis.md#20261222-034757-a-fused-graph-runs-only-with-the-exact-model-files-and-heads-it-was-buil)

Proven by:

- `tests/unit/components/ml/inference/test_ml_backbone_embed_comp.py`
- `tests/unit/components/ml/onnx/test_ml_pipeline.py`
- `tests/unit/components/ml/onnx/test_run_in_batches.py`

<a id="20261221-073411-each-shipped-head-s-output-labels-come-from-that-head-s-own-essentia-met"></a>

## Each shipped head's output labels come from that head's own Essentia metadata

Specification `20261221-073411-each-shipped-head-s-output-labels-come-from-that-head-s-own-essentia-met`, version 3

The table of shipped heads seeds the label of each output index from that head's own Essentia metadata ("classes"), not from prose lists: for example voice_instrumental 0 "Instrumental only"/1 "Has vocals", engagement_2c 0 "Atmospheric"/1 "Captivating", mood_party 0 "Not party-like"/1 "Party-like", relaxed and sad negative-first, mood_happy and mood_aggressive positive-first; tonal_atonal is not shipped.

Serves:

- [Only fully configured, registered ML heads tag songs](analysis.md#20261222-034755-only-fully-configured-registered-ml-heads-tag-songs)

Proven by:

- `tests/unit/components/ml/onnx/test_ml_known_models_comp.py`

<a id="20261222-034755-essentia-stays-behind-the-two-audio-modules"></a>

## Essentia stays behind the two audio modules

Intent `20261222-034755-essentia-stays-behind-the-two-audio-modules`, version 1

Only ml_audio_comp.py and ml_preprocess_comp.py import Essentia, because the development environment does not carry it.

Served by:

- [The production ML base image builds a minimal Essentia from pinned source and keeps build tooling out of the final image](analysis.md#20261221-061056-the-production-ml-base-image-builds-a-minimal-essentia-from-pinned-sourc)

Proven by:

- `tests/test_architecture_qc.py`

<a id="20261222-034755-every-shipped-fused-graph-states-its-licence-attribution-and-changes"></a>

## Every shipped fused graph states its licence, attribution and changes

Intent `20261222-034755-every-shipped-fused-graph-states-its-licence-attribution-and-changes`, version 1

Manifest and ONNX metadata both state CC BY-NC-SA 4.0, its URL, credit to the Music Technology Group with the non-commercial notice, modified true, and the exact changes made, and match how the graph was built.

Served by:

- [The image's mood-head weights are derived from its own heads and reproduce them](research.md#20261221-073411-the-shipped-mood-head-weights-reproduce-the-onnx-mood-heads)

Proven by:

- `tests/unit/components/ml/onnx/test_pipeline_model_license.py`

<a id="20261222-034800-gpu-health-is-probed-by-a-separate-process-and-supervised-by-the-info-se"></a>

## GPU health is probed by a separate process and supervised by the info service

Specification `20261222-034800-gpu-health-is-probed-by-a-separate-process-and-supervised-by-the-info-se`, version 1

A separate process runs a timed nvidia-smi check and publishes the result through database state. The info service restarts and re-registers the monitor when the health monitor reports it dead.

Serves:

- [GPU health probing runs apart from the application, so a hung probe leaves the application responsive](analysis.md#20261222-034755-gpu-health-probing-runs-apart-from-the-application-so-a-hung-probe-leave)

Proven by:

- `tests/unit/interfaces/web/test_info_if.py`
- `tests/unit/persistence/database/test_app_repo.py`
- `tests/unit/services/test_info_svc_gpu_restart.py`

<a id="20261222-034755-gpu-health-probing-runs-apart-from-the-application-so-a-hung-probe-leave"></a>

## GPU health probing runs apart from the application, so a hung probe leaves the application responsive

Intent `20261222-034755-gpu-health-probing-runs-apart-from-the-application-so-a-hung-probe-leave`, version 1

The application reads the latest published GPU snapshot. GPU state is unknown until a snapshot is published and once it goes stale.

Served by:

- [A process is GPU-capable only if nvidia-smi answers within the probe timeout](workers.md#20261221-073411-a-process-is-gpu-capable-only-if-nvidia-smi-answers-within-5-seconds)
- [GPU health is probed by a separate process and supervised by the info service](analysis.md#20261222-034800-gpu-health-is-probed-by-a-separate-process-and-supervised-by-the-info-se)

<a id="20261221-061057-ml-persistence-uses-canonical-output-and-embedding-stream-intents"></a>

## ML persistence uses canonical output and embedding stream intents

Specification `20261221-061057-ml-persistence-uses-canonical-output-and-embedding-stream-intents`, version 3

ML persistence represents output streams and embedding streams as canonical domain values and write commands. Routine ML callers use intent methods, including the atomic replacement of a song's output streams and vectors scoped to a backbone.

Serves:

- [Storage identifiers never leave persistence](requirements.md#20261221-101950-storage-identifiers-never-leave-persistence)
- [Callers speak domain entities; persistence internals stay hidden](requirements.md#20261222-023508-callers-speak-domain-entities-persistence-internals-stay-hidden)

Proven by:

- `tests/unit/components/ml/inference/test_ml_head_pipeline_comp.py`
- `tests/unit/persistence/api/test_ml_db.py`
- `tests/unit/services/test_discovery_worker_private_helpers.py`
- `tests/unit/workflows/processing/test_process_file_wf.py`

<a id="20261222-034800-ml-workers-admit-models-against-a-promised-measured-or-conservative-vram"></a>

## ML workers load a model on the GPU only after its memory is promised to them

Specification `20261222-034800-ml-workers-admit-models-against-a-promised-measured-or-conservative-vram`, version 3

Before a GPU session is created, the process promises the memory the model may take; the promise is granted while it fits into a fixed share of the GPU after what is used now, by any program, and what granted promises have not used yet. Check and promise are one step across processes. Each model starts with a limit measured for its largest input (constants in nomarr/helpers/constants) and runs such an input while it loads, so that its largest need is met first. When it runs out of its limit during a song, it is loaded again with the same limit and the input is tried again; the limit is raised, and promised anew, only when a newly loaded model runs out. A raised limit lasts as long as the process and is not stored. Running out is logged with the song. A model that does not fit, or cannot run on CUDA, runs on the CPU and its promise is released, as it is on unload.

Serves:

- [Model execution stays within the GPU memory measured or allowed for it](analysis.md#20261222-034755-model-execution-stays-within-the-gpu-memory-measured-or-allowed-for-it)

Proven by:

- `tests/integration/test_vram_concurrent_release.py`
- `tests/unit/components/ml/onnx/test_ml_base.py`
- `tests/unit/components/ml/resources/test_ml_vram_coordinator_comp.py`
- `tests/unit/components/ml/resources/test_ml_vram_oom_helper_comp.py`
- `tests/unit/persistence/api/test_app_db.py`
- `tests/unit/persistence/database/test_app_repo.py`

<a id="20261222-034755-model-execution-stays-within-the-gpu-memory-measured-or-allowed-for-it"></a>

## Model execution stays within the GPU memory measured or allowed for it

Intent `20261222-034755-model-execution-stays-within-the-gpu-memory-measured-or-allowed-for-it`, version 1

A GPU model load fits within the memory the fleet measured or conservatively allowed, after outstanding promises. A model that does not fit runs on CPU.

Served by:

- [A worker idle past the cache timeout drops its ONNX cache](workers.md#20261221-073411-a-worker-idle-for-more-than-40-seconds-drops-its-onnx-cache)
- [A worker that has too little RAM to load its models releases its song and backs off](workers.md#20261221-073411-a-worker-whose-vram-and-ram-headroom-checks-both-fail-releases-its-claim)
- [VRAM telemetry reads the GPU the models load on and reports an error string on failure](workers.md#20261221-073411-vram-telemetry-sums-all-gpus-and-reports-zero-with-an-error-string-on-fa)
- [ML workers load a model on the GPU only after its memory is promised to them](analysis.md#20261222-034800-ml-workers-admit-models-against-a-promised-measured-or-conservative-vram)
- [Models that went to the CPU for lack of GPU memory go back to the GPU when they fit](analysis.md#20261223-201016-models-that-went-to-the-cpu-for-lack-of-gpu-memory-go-back-to-the-gpu-wh)
- [Startup releases the GPU memory promise of a crashed vibe backfill](explore.md#20261224-111040-startup-releases-the-gpu-memory-promise-of-a-crashed-vibe-backfill)
- [The vibe backfill gives up its GPU memory promise only after its process has ended](explore.md#20261224-111124-the-vibe-backfill-gives-up-its-gpu-memory-promise-only-after-its-process)
- [Without memory use per process the lower estimate of free GPU memory counts](analysis.md#20261224-111124-without-memory-use-per-process-the-lower-estimate-of-free-gpu-memory-cou)

<a id="20261223-201016-models-that-went-to-the-cpu-for-lack-of-gpu-memory-go-back-to-the-gpu-wh"></a>

## Models that went to the CPU for lack of GPU memory go back to the GPU when they fit

Specification `20261223-201016-models-that-went-to-the-cpu-for-lack-of-gpu-memory-go-back-to-the-gpu-wh`, version 1

While it analyses songs, a worker checks at a fixed interval (constants in nomarr/helpers/constants) whether the GPU has room for the models it had to load on the CPU, and then loads its models again. Models on the CPU for another reason, such as a CUDA that does not work, stay there.

Serves:

- [Model execution stays within the GPU memory measured or allowed for it](analysis.md#20261222-034755-model-execution-stays-within-the-gpu-memory-measured-or-allowed-for-it)

Proven by:

- `tests/unit/components/ml/onnx/test_ml_cache_pipelines.py`
- `tests/unit/services/test_discovery_worker_private_helpers.py`

<a id="20261221-061018-nomarr-inference-uses-the-frozen-essentia-compatible-log-mel-model-front"></a>

## Nomarr inference uses the frozen Essentia-compatible log-mel model frontend

Specification `20261221-061018-nomarr-inference-uses-the-frozen-essentia-compatible-log-mel-model-front`, version 4

For each supported ONNX backbone, Nomarr must feed the shipped graph mono 16 kHz float32 audio through the fixed Essentia-compatible frontend and patching contract: Effnet and Musicnn use 96-bin Slaney mel power bands from 0–8 kHz with 512-sample frames, 256-sample hops, zero-phase windowing without padding, log10(10000*x+1) compression, and respectively 128-frame/93-frame-hop and 187-frame/128-frame-hop patches; VGGish and Yamnet use 64-bin HTK mel magnitude bands from 125–7500 Hz with 400-sample frames, 160-sample hops, 112-sample zero padding, log(mel+0.01) compression, and non-overlapping 96-frame patches. The resulting patch sequence and tensor shape must be preserved for the model. Audio too short to produce a patch yields no embedding, and the song's heads are reported skipped. These preprocessing values are frozen model compatibility behavior, not runtime tuning knobs.

Serves:

- [Each backbone's embeddings are computed once per song and shared by its heads](analysis.md#20261222-034755-each-backbone-s-embeddings-are-computed-once-per-song-and-shared-by-its-)

Proven by:

- `tests/unit/components/ml/audio/test_ml_mel_frontend_comp.py`
- `tests/unit/components/ml/audio/test_ml_preprocess_comp_mel.py`
- `tests/unit/components/ml/inference/test_embedding_stream_comp.py`
- `tests/unit/components/ml/onnx/test_ml_pipeline.py`

<a id="20261221-061056-nomarr-model-tag-keys-are-derived-from-head-metadata-in-a-stable-form-wi"></a>

## Nomarr model tag keys are derived from head metadata in a stable form, with calibration identity kept separate

Specification `20261221-061056-nomarr-model-tag-keys-are-derived-from-head-metadata-in-a-stable-form-wi`, version 4

Every generated model tag key must be built in one place from the head's label, its backbone and its head model stem, with calibration identity kept separate from the model tag key. Labels must be normalized consistently (including the non_/not_ form), and the same metadata-derived key must be used for persisted tags, tag reconstruction and downstream aggregation.

Serves:

- [Only fully configured, registered ML heads tag songs](analysis.md#20261222-034755-only-fully-configured-registered-ml-heads-tag-songs)

Proven by:

- `tests/unit/components/ml/inference/test_ml_head_pipeline_comp.py`
- `tests/unit/components/ml/inference/test_ml_heads_comp.py`
- `tests/unit/components/ml/onnx/test_ml_head.py`
- `tests/unit/components/tagging/test_file_tag_names_comp.py`

<a id="20261221-073411-on-the-gpu-a-backbone-runs-through-a-fused-graph-only-if-its-manifest-li"></a>

## On the GPU a backbone runs through one fused graph, with its CUDA options and padding flag taken from the manifest

Specification `20261221-073411-on-the-gpu-a-backbone-runs-through-a-fused-graph-only-if-its-manifest-li`, version 3

On the GPU a backbone may run through one fused graph (backbone, features and heads) instead of separate sessions; the cache then loads one session per backbone and keeps head metadata only. The CPU never uses fused graphs. A valid manifest carries its CUDA options and whether the last block is padded.

Serves:

- [Each backbone's embeddings are computed once per song and shared by its heads](analysis.md#20261222-034755-each-backbone-s-embeddings-are-computed-once-per-song-and-shared-by-its-)
- [A fused graph runs only with the exact model files and heads it was built from](analysis.md#20261222-034757-a-fused-graph-runs-only-with-the-exact-model-files-and-heads-it-was-buil)

Proven by:

- `tests/unit/components/ml/onnx/test_ml_cache_pipelines.py`

<a id="20261221-073411-one-failing-backbone-or-head-does-not-stop-the-others"></a>

## One failing backbone or head does not stop the others

Specification `20261221-073411-one-failing-backbone-or-head-does-not-stop-the-others`, version 3

When one backbone cannot compute embeddings its error text is recorded against that backbone and the other backbones still return theirs; when a head's prediction raises, that head's result has status error_processing with the error text and the exception does not escape.

Serves:

- [A failure is recorded against the song, backbone or head that failed, and the rest of the pipeline carries on](analysis.md#20261222-034755-a-failure-is-recorded-against-the-song-backbone-or-head-that-failed-and-)
- [Each backbone's embeddings are computed once per song and shared by its heads](analysis.md#20261222-034755-each-backbone-s-embeddings-are-computed-once-per-song-and-shared-by-its-)

Proven by:

- `tests/unit/components/ml/inference/test_ml_backbone_embed_comp.py`
- `tests/unit/components/ml/inference/test_ml_head_pipeline_comp.py`

<a id="20261222-034755-only-fully-configured-registered-ml-heads-tag-songs"></a>

## Only fully configured, registered ML heads tag songs

Intent `20261222-034755-only-fully-configured-registered-ml-heads-tag-songs`, version 1

A head runs only when every output is registered and labelled; removing a model file removes its registration.

Served by:

- [Nomarr model tag keys are derived from head metadata in a stable form, with calibration identity kept separate](analysis.md#20261221-061056-nomarr-model-tag-keys-are-derived-from-head-metadata-in-a-stable-form-wi)
- [Opposing mood labels are derived from the known-models table and the weaker side is suppressed](curate.md#20261221-073410-opposing-mood-labels-are-derived-from-the-known-models-table)
- [Each shipped head's output labels come from that head's own Essentia metadata](analysis.md#20261221-073411-each-shipped-head-s-output-labels-come-from-that-head-s-own-essentia-met)
- [Registering a model by path is idempotent and never overwrites configured state](analysis.md#20261221-073411-registering-a-model-by-path-is-idempotent-and-never-overwrites-configure)

Proven by:

- `tests/unit/components/ml/onnx/test_ml_discovery_heads.py`
- `tests/unit/components/ml/onnx/test_ml_known_models_comp.py`
- `tests/unit/components/ml/onnx/test_ml_model_registry_comp.py`
- `tests/unit/workflows/platform/test_register_ml_models_wf.py`

<a id="20261223-194624-reading-why-a-song-has-its-moods-leaves-the-song-unchanged"></a>

## Reading why a song has its moods leaves the song unchanged

Specification `20261223-194624-reading-why-a-song-has-its-moods-leaves-the-song-unchanged`, version 2

The mood explanation is a read: a song whose stored outputs are missing or no longer match the registered heads is answered as not available and keeps its state. Only calibration apply and tagging send a song back to analysis.

Serves:

- [Calibration is persisted state that can be regenerated, exported and cleared without rerunning inference](requirements.md#20261222-023508-calibration-is-persisted-state-that-can-be-regenerated-exported-and-clea)

Proven by:

- `tests/unit/workflows/calibration/test_explain_song_moods_wf.py`

<a id="20261221-061020-recalibration-updates-the-database-only-writing-to-audio-files-is-a-sepa"></a>

## Recalibration updates the database only; writing to audio files is a separate reconcile step

Specification `20261221-061020-recalibration-updates-the-database-only-writing-to-audio-files-is-a-sepa`, version 2

Recalibration changes derived mood tags and the calibration marker in the database in one transaction, then marks the file's tags as not fresh. Writing them into audio files is done later by the tag reconcile pipeline through the format-aware writer.

Serves:

- [Tag writeback SHALL be explicit, observable, and separate from tag computation](requirements.md#20261221-061019-tag-writeback-shall-be-explicit-observable-and-separate-from-tag-computa)
- [Mood tiers are derived from stored raw scores](requirements.md#20261221-101950-mood-tiers-and-shares-are-derived-from-stored-raw-scores)

Proven by:

- `tests/characterization/test_mood_owner_pg.py`
- `tests/unit/workflows/calibration/test_apply_calibration_wf.py`
- `tests/unit/workflows/calibration/test_write_calibrated_tags_wf.py`

<a id="20261221-073411-registering-a-model-by-path-is-idempotent-and-never-overwrites-configure"></a>

## Registering a model by path is idempotent and never overwrites configured state

Specification `20261221-073411-registering-a-model-by-path-is-idempotent-and-never-overwrites-configure`, version 3

Registering a model by path is idempotent: identity derives from the path, a repeat registration updates the descriptive fields (backbone, head type, stem, output count, source) but keeps the stored fully-configured and is-known flags and the original registration time, and re-registering outputs keeps an output's existing label and fully-labeled flag and only inserts missing outputs (unlabeled, not fully labeled). A model first registered starts not fully configured and not known.

Serves:

- [Only fully configured, registered ML heads tag songs](analysis.md#20261222-034755-only-fully-configured-registered-ml-heads-tag-songs)

Proven by:

- `tests/unit/components/ml/onnx/test_ml_model_registry_comp.py`
- `tests/unit/persistence/api/test_ml_db.py`

<a id="20261223-075510-running-heads-returns-each-head-s-raw-output-streams-grouped-by-model-pa"></a>

## Running heads returns each head's raw output streams grouped by model path, one stream per output in output-index order

Specification `20261223-075510-running-heads-returns-each-head-s-raw-output-streams-grouped-by-model-pa`, version 1

run_heads gathers, for every head that succeeded, one raw output stream per model output (output index, per-segment values) under that head's model path; these streams are what an inference save stores.

Proven by:

- `tests/unit/components/ml/inference/test_ml_head_pipeline_comp.py`

<a id="20261221-061019-ml-inference-persistence-atomically-replaces-canonical-output-streams-an"></a>

## Saving a song's inference result replaces it whole and touches only that backbone's vectors

Specification `20261221-061019-ml-inference-persistence-atomically-replaces-canonical-output-streams-an`, version 5

Saving one song's inference result replaces that song's raw output streams, its per-patch embedding streams and the vectors of that backbone only, all or nothing: a failed save leaves the earlier results unchanged, and processing one backbone never erases another backbone's vectors. A read whose stored streams cannot be matched to known outputs fails instead of guessing.

Serves:

- [Storage identifiers never leave persistence](requirements.md#20261221-101950-storage-identifiers-never-leave-persistence)
- [A song keeps one coherent set of tags and derived data through scans, edits and writes](requirements.md#20261222-034755-a-song-keeps-one-coherent-set-of-tags-and-derived-data-through-scans-edi)

Proven by:

- `tests/characterization/pg_schema/test_embedding_streams_pg.py`
- `tests/characterization/test_ml_write_typed_aggregate.py`
- `tests/unit/components/ml/inference/test_embedding_stream_comp.py`
- `tests/unit/components/ml/inference/test_ml_head_pipeline_comp.py`
- `tests/unit/components/ml/inference/test_ml_output_stream_store_comp.py`
- `tests/unit/persistence/database/test_ml_inference_repo_scope.py`
- `tests/unit/persistence/database/test_output_repo.py`
- `tests/unit/persistence/database/test_vector_repo.py`
- `tests/unit/services/test_discovery_worker_private_helpers.py`
- `tests/unit/workflows/processing/test_process_file_wf.py`

<a id="20261221-073411-setting-a-head-s-thresholds-sends-every-song-back-to-calibration-and-sta"></a>

## Setting a head's thresholds sends every song back to calibration and starts an apply

Specification `20261221-073411-setting-a-head-s-thresholds-sends-every-song-back-to-calibration-and-sta`, version 2

Setting a head's thresholds (None resets to defaults) stores them, sends every song back to not-calibrated and starts a calibration apply that re-decides tiers from stored head streams without rescanning, and reports whether the apply started; it is refused with nothing stored and no apply started for an unknown head (LookupError), invalid values (ValueError) or while calibration is being generated or applied (RuntimeError).

Serves:

- [Writes are idempotent and no failure is silent](requirements.md#20261221-101950-a-refused-or-failed-write-changes-nothing)
- [Mood tiers are derived from stored raw scores](requirements.md#20261221-101950-mood-tiers-and-shares-are-derived-from-stored-raw-scores)

Proven by:

- `tests/unit/facades/test_calibration_thresholds.py`

<a id="20261221-073411-starting-histogram-generation-returns-immediately-and-its-status-is-expo"></a>

## Starting histogram generation returns immediately and its status is exposed

Specification `20261221-073411-starting-histogram-generation-returns-immediately-and-its-status-is-expo`, version 3

Starting histogram generation returns immediately with a started message; the status endpoint exposes running, completed or error, the current head and index, total, completed and remaining heads, last_updated and a result when complete.

Serves:

- [Mood tiers are derived from stored raw scores](requirements.md#20261221-101950-mood-tiers-and-shares-are-derived-from-stored-raw-scores)
- [Calibration is persisted state that can be regenerated, exported and cleared without rerunning inference](requirements.md#20261222-023508-calibration-is-persisted-state-that-can-be-regenerated-exported-and-clea)

Proven by:

- `tests/unit/interfaces/web/test_calibration_if.py`
- `tests/unit/services/test_pipeline_job_endings.py`

<a id="20261223-075510-stored-output-streams-are-matched-to-a-head-and-label-through-the-model-"></a>

## Stored output streams are matched to a head and label through the model's output index

Specification `20261223-075510-stored-output-streams-are-matched-to-a-head-and-label-through-the-model-`, version 1

Each stored output stream is identified as a (head, label) pair by looking up its output id in the model's output index map and the head's label list; the lookup is built from the heads' labels and the stored index map, and a stream that matches none is not guessed.

Proven by:

- `tests/unit/components/ml/inference/test_ml_output_stream_store_comp.py`

<a id="20261221-073411-the-calibration-export-is-a-version-2-envelope-with-one-entry-per-state-"></a>

## The calibration export is a version 2 envelope with one entry per stored state

Specification `20261221-073411-the-calibration-export-is-a-version-2-envelope-with-one-entry-per-state-`, version 4

The exported calibration state is a version 2 "nomarr_calibration_state" envelope with one entry per stored state: backbone and embedder release date rather than a model id, head name, label, definition hash, histogram, p5, p95, sample count n, underflow and overflow counts and histogram bins.

Serves:

- [Calibration is persisted state that can be regenerated, exported and cleared without rerunning inference](requirements.md#20261222-023508-calibration-is-persisted-state-that-can-be-regenerated-exported-and-clea)

Proven by:

- `tests/unit/components/ml/calibration/test_ml_calibration_comp.py`
- `tests/unit/workflows/calibration/test_export_calibration_bundle_wf.py`

<a id="20261221-073411-the-calibration-reconciliation-report-lists-libraries-with-a-writable-mo"></a>

## The calibration reconciliation report lists libraries with a writable mode and outdated files

Specification `20261221-073411-the-calibration-reconciliation-report-lists-libraries-with-a-writable-mo`, version 3

After a calibration change the reconciliation report lists each library whose write mode is minimal or full and that has files calibrated against an older version, with name, outdated-file count and write mode; libraries with write mode none or no outdated files are not listed, and with no stored calibration version nothing needs reconciliation.

Serves:

- [Tag writeback SHALL be explicit, observable, and separate from tag computation](requirements.md#20261221-061019-tag-writeback-shall-be-explicit-observable-and-separate-from-tag-computa)
- [Calibration is persisted state that can be regenerated, exported and cleared without rerunning inference](requirements.md#20261222-023508-calibration-is-persisted-state-that-can-be-regenerated-exported-and-clea)

Proven by:

- `tests/unit/components/ml/calibration/test_ml_calibration_state_comp.py`

<a id="20261221-073411-the-histogram-api-returns-one-flat-item-per-calibration-state-without-st"></a>

## The histogram API returns one flat item per calibration state

Specification `20261221-073411-the-histogram-api-returns-one-flat-item-per-calibration-state-without-st`, version 2

Reading the histogram returns one flat item per calibration state, carrying the state's fields directly rather than nesting the domain state object. The field set is pinned by the committed API contract.

Serves:

- [ui/openapi.json is the committed API contract and matches the running API](api.md#20261221-073412-ui-openapi-json-is-the-committed-api-contract-and-matches-the-running-ap)
- [Mood tiers are derived from stored raw scores](requirements.md#20261221-101950-mood-tiers-and-shares-are-derived-from-stored-raw-scores)

Proven by:

- `tests/unit/interfaces/web/test_calibration_if.py`

<a id="20261221-073411-the-ml-worker-computes-a-chromaprint-only-for-a-song-with-no-stored-one"></a>

## The ML worker computes a chromaprint only for a song with no stored one

Specification `20261221-073411-the-ml-worker-computes-a-chromaprint-only-for-a-song-with-no-stored-one`, version 2

The ML worker computes a chromaprint only for a song with no stored one; the scan is the normal producer.

Serves:

- [A write changes only what differs](requirements.md#20261221-101950-a-write-changes-only-what-differs)

Proven by:

- `tests/unit/workflows/processing/test_process_file_wf.py`

<a id="20261223-201016-the-number-of-analysis-workers-is-as-many-as-fit-into-free-ram-gpu-memor"></a>

## The number of analysis workers is as many as fit into free RAM, GPU memory and CPU cores

Specification `20261223-201016-the-number-of-analysis-workers-is-as-many-as-fit-into-free-ram-gpu-memor`, version 3

Every running worker is counted with the memory one worker needs: the usual need, or more once a worker was measured to hold more or, for GPU memory, has settled at more, which means that its promises stayed the same for several checks (constants in nomarr/helpers/constants). It is never counted with less than the usual need, because a worker with models on the CPU promises less than it needs. Another worker fits while its need is still free, RAM also keeps a reserve, and there are enough CPU cores for each. The vibe backfill's memory counts as free, because it leaves when songs are waiting. One worker always runs, since models without room on the GPU run on the CPU; none starts while RAM is too short to load the models at all. When memory cannot be read, the pool keeps its size.

Serves:

- [Worker processes are supervised](requirements.md#20261221-101950-worker-processes-are-supervised)

Proven by:

- `tests/unit/components/ml/resources/test_ml_worker_pool_size_comp.py`
- `tests/unit/components/platform/test_resource_monitor_comp.py`
- `tests/unit/services/infrastructure/test_worker_pool_size_ops.py`

<a id="20261221-061056-the-production-ml-base-image-builds-a-minimal-essentia-from-pinned-sourc"></a>

## The production ML base image builds a minimal Essentia from pinned source and keeps build tooling out of the final image

Specification `20261221-061056-the-production-ml-base-image-builds-a-minimal-essentia-from-pinned-sourc`, version 3

Nomarr's production ML base image must provide the Essentia backend compiled from the repository's pinned source dependency, with only the algorithms required by Nomarr's audio-loading and feature paths and without TensorFlow, on a CUDA cuDNN runtime base so that the GPU ONNX runtime can use its CUDA provider. Compiler toolchain and development packages used for the build must be purged from the image after the build. The image build must run sanity checks before accepting the result: the GPU ONNX runtime reports the CUDA execution provider, Essentia imports and exposes its audio loader, and chromaprint works. The application image must use this base without requiring a PyPI Essentia substitute.

Serves:

- [The production image holds only what runs and is built from pinned sources](requirements.md#20261222-023508-the-production-image-holds-only-what-runs-and-is-built-from-pinned-sourc)
- [Essentia stays behind the two audio modules](analysis.md#20261222-034755-essentia-stays-behind-the-two-audio-modules)

<a id="20261224-111040-the-vibe-run-and-an-analysis-worker-can-store-the-same-song-s-vector-at-"></a>

## The vibe run and an analysis worker can store the same song's vector at once

Intent `20261224-111040-the-vibe-run-and-an-analysis-worker-can-store-the-same-song-s-vector-at-`, version 2

When both store the vibe vector of one song at the same time, both succeed and the later one stands.

Serves:

- [The application itself keeps the text-search vector of each song current, and the work can be seen, stopped and continued from the UI](requirements.md#20261223-055921-the-text-search-vector-of-each-song-is-kept-current-by-the-application-i)

Proven by:

- `tests/characterization/test_vibe_pipeline_pg.py`

<a id="20261221-073411-undecodable-audio-ends-as-a-retryable-crash-with-no-tags-and-the-song-ke"></a>

## Undecodable audio ends as a crash with no tags; the song is kept and marked errored until it changes or is retried

Specification `20261221-073411-undecodable-audio-ends-as-a-retryable-crash-with-no-tags-and-the-song-ke`, version 4

When a file cannot be decoded, processing writes no tags and keeps the song row and its stored data. The worker marks the song errored, which takes it out of the processing queue, instead of releasing it for an immediate re-claim. It is tried again when a scan finds the file changed on disk or when errored songs are retried.

Serves:

- [A failure is recorded against the song, backbone or head that failed, and the rest of the pipeline carries on](analysis.md#20261222-034755-a-failure-is-recorded-against-the-song-backbone-or-head-that-failed-and-)

Proven by:

- `tests/characterization/pg_schema/test_next_song_in_state_pg.py`
- `tests/unit/services/test_discovery_worker_private_helpers.py`
- `tests/unit/workflows/processing/test_process_file_wf.py`

<a id="20261221-073411-when-every-backbone-rejects-the-audio-all-heads-are-reported-skipped-wit"></a>

## When every backbone rejects the audio all heads are reported skipped with no tags

Specification `20261221-073411-when-every-backbone-rejects-the-audio-all-heads-are-reported-skipped-wit`, version 3

When every backbone rejects the audio (for example shorter than the minimum duration) all heads are reported skipped with the reason and no tags are produced.

Serves:

- [A failure is recorded against the song, backbone or head that failed, and the rest of the pipeline carries on](analysis.md#20261222-034755-a-failure-is-recorded-against-the-song-backbone-or-head-that-failed-and-)
- [Each backbone's embeddings are computed once per song and shared by its heads](analysis.md#20261222-034755-each-backbone-s-embeddings-are-computed-once-per-song-and-shared-by-its-)

Proven by:

- `tests/unit/components/ml/inference/test_ml_backbone_embed_comp.py`
- `tests/unit/workflows/processing/test_process_file_wf.py`

<a id="20261224-111124-without-memory-use-per-process-the-lower-estimate-of-free-gpu-memory-cou"></a>

## Without memory use per process the lower estimate of free GPU memory counts

Specification `20261224-111124-without-memory-use-per-process-the-lower-estimate-of-free-gpu-memory-cou`, version 1

When the driver does not say how much memory each process uses, free memory is the lower of two estimates: after what is used now, and after what is promised.

Serves:

- [Model execution stays within the GPU memory measured or allowed for it](analysis.md#20261222-034755-model-execution-stays-within-the-gpu-memory-measured-or-allowed-for-it)
- [A GPU that cannot be read gets no model](requirements.md#20261224-111040-a-gpu-that-cannot-be-read-gets-no-model)

Proven by:

- `tests/unit/components/ml/resources/test_ml_vram_coordinator_comp.py`
