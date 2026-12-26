"""Audio file processing workflow.

Orchestrates the full ML tagging pipeline: path validation, embedding computation,
head prediction and the song's moods. The caller stores the result.

NOTE: Does not write tags to audio files — that is handled by write_file_tags_wf.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from nomarr.components.conversion.audio_probe_comp import ProbeError, probe_audio
from nomarr.components.conversion.conversion_record_comp import conversion_source
from nomarr.components.conversion.format_policy_comp import source_label
from nomarr.components.infrastructure.path_comp import build_library_path_for_song
from nomarr.components.library.library_song_query_comp import stored_chromaprint
from nomarr.components.ml.audio.ml_audio_comp import (
    AudioLoadCrashError,
    AudioLoadShutdownError,
    load_audio_mono_rates,
)
from nomarr.components.ml.audio.ml_chromaprint_comp import compute_chromaprint
from nomarr.components.ml.calibration.ml_calibration_state_comp import load_cutoffs
from nomarr.components.ml.inference.ml_backbone_embed_comp import (
    BackboneEmbedding,
    BackboneEmbeddingResult,
    compute_backbone_embeddings,
)
from nomarr.components.ml.inference.ml_embedding_stream_comp import build_embedding_stream
from nomarr.components.ml.inference.ml_head_pipeline_comp import run_heads
from nomarr.components.ml.inference.ml_output_stream_store_comp import cached_model_output_index_map
from nomarr.components.ml.resources.ml_timing_comp import build_timing_summary
from nomarr.components.ml.text_search.ml_vibe_embed_comp import embed_song_vibe
from nomarr.components.ml.vectors.ml_vector_persist_comp import persist_backbone_vector
from nomarr.components.tagging.tagging_reconstruction_comp import decide_song_moods
from nomarr.helpers.constants.text_search import VIBE_BACKBONE, VIBE_SAMPLE_RATE
from nomarr.helpers.dto.ml_dto import LoadedOutputStream
from nomarr.helpers.dto.processing_dto import (
    DeferredBackboneVectorWrite,
    DeferredFileWrites,
    DeferredOutputStreamWrite,
    ProcessFileResult,
    ProcessorConfig,
)
from nomarr.helpers.time_helper import internal_ms

logger = logging.getLogger(__name__)
if TYPE_CHECKING:
    from concurrent.futures import Future

    from nomarr.components.ml.onnx.ml_cache import ONNXModelCache
    from nomarr.components.ml.onnx.ml_pipeline import PipelineOutputs
    from nomarr.helpers.dataclasses.ml_embedding_stream_dataclass import EmbeddingStream
    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.helpers.dataclasses.song_tag_dataclass import SongMoods
    from nomarr.helpers.dataclasses.vector_dataclass import BackboneVectorWrite
    from nomarr.helpers.dto.ml_dto import LoadAudioMonoResult
    from nomarr.helpers.dto.path_dto import LibraryPath
    from nomarr.persistence.db import Database


def _vibe_model_usable(cache: ONNXModelCache) -> bool:
    """Whether the vibe model is loaded where this cache works: the CPU is no place for it on a GPU cache.

    ``BaseONNXModel.run`` moves a model to the CPU when the GPU is full; every song would then pay the
    CPU's cost for the vibe vector during tagging. On a CPU-only cache the CPU is where it belongs.
    """
    vibe = cache.vibe
    return vibe is not None and vibe.device is not None and (cache.device == "cpu" or vibe.device == "gpu")


def song_needs_vibe_vector(
    db: Database, song: SongIdentity | None, cache: ONNXModelCache, *, fingerprint_stored: bool
) -> bool:
    """Whether analysing this song makes it a new vibe vector (so its 32 kHz decode is wanted).

    False while the vibe model is not loaded (the GPU had no room for it, or it failed to load) or has moved
    itself to the CPU of a GPU worker: the background backfill makes the vector later. A stored fingerprint stands for the song's audio: a file
    with other audio is re-imported as a new song, and its old vectors go with the old one, so a vector
    of the installed model stays and costs no decode. A song without a stored fingerprint gets a new one.
    """
    if song is None or cache.vibe is None or not _vibe_model_usable(cache):
        return False
    return not (fingerprint_stored and db.ml.has_song_vector(VIBE_BACKBONE, song, cache.vibe.tag))


def song_needs_source_record(db: Database, song: SongIdentity | None) -> bool:
    """Whether the song has no source record yet, so the decode of its file also measures its sound."""
    return song is not None and conversion_source(db, song) is None


def _source_record(library_path: LibraryPath, cutoff_hz: int | None) -> str | None:
    """The source text of a file from its header and the lowpass measured while decoding; ``None`` when it cannot be probed."""
    try:
        return source_label(probe_audio(library_path.absolute), cutoff_hz)
    except ProbeError as exc:
        logger.warning(
            "[processor] Could not read the format of %s for its source record: %s", library_path.absolute, exc
        )
        return None


def process_file_workflow(
    path: str,
    config: ProcessorConfig,
    cache: ONNXModelCache,
    db: Database,
    song: SongIdentity | None = None,
    audio: Future[dict[int, LoadAudioMonoResult]] | None = None,
) -> ProcessFileResult:
    """Run the full ML tagging pipeline for one audio file.

    Validates the path, computes embeddings per backbone, runs all heads in parallel
    and decides the song's moods from their raw scores.

    Args:
        path: Path to the audio file.
        config: Processing configuration (models_dir, namespace, tagger_version, etc.).
        db: Database instance. Required for path resolution and metadata writes.
        song: Semantic identity of the song under processing. When provided, ML
            commands (typed backbone vectors + resolved output streams) are
            packaged into deferred writes carried on the result; the caller
            resolves the identity to the storage row only inside persistence.
        cache: ONNXModelCache instance. Required; auto-warmed if not already warm.
        audio: This file's decode by sample rate, already started elsewhere (the worker decodes
            the next song while the current one runs; it includes 32 kHz when the song needs a new
            vibe vector, decided by ``song_needs_vibe_vector``). Its errors are handled exactly
            like an inline decode; a rate it lacks is decoded here, together with the others missing.
            The 32 kHz entry is removed once used, so the waveform is not kept for the rest of the song.

    Returns:
        ProcessFileResult with elapsed time, head outcomes and the writes to make.

    Raises:
        ValueError: If path validation fails.
        RuntimeError: If no heads are found or all heads fail.

    """
    library_path = build_library_path_for_song(path, None if song is None else song.library, db)
    if not library_path.is_valid():
        error_message = f"Path validation failed ({library_path.status}): {library_path.reason}"
        logger.error(f"[process_file_workflow] {error_message} - {path}")
        raise ValueError(error_message)
    path = str(library_path.absolute)
    logger.debug(f"[process_file_workflow] Path validated for library_id={library_path.library_id}: {path}")
    start_all = internal_ms()
    timings: dict[str, float] = {}  # operation_name -> duration_ms
    # Ensure cache is warm before processing.
    if not cache.warm:
        cache.warm = True  # Blocking: loads all ONNX sessions via setter
    heads_by_backbone = cache.heads
    if not heads_by_backbone:
        msg = f"No head models found under {config.models_dir}"
        raise RuntimeError(msg)
    timings["model_discovery"] = internal_ms().value - start_all.value

    all_head_results: dict[str, Any] = {}
    total_heads_succeeded = 0
    all_raw_output_streams: dict[str, list[Any]] = {}
    # Backbone -> typed vector commands, persisted later via the deferred-
    # write aggregate (``db.ml.replace_song_inference_results``) scoped by backbone.
    backbone_vector_commands: dict[str, list[BackboneVectorWrite]] = {}
    # The suite hash is the startup-computed tagger_version (same function over the same
    # models_dir, see ConfigService.make_processor_config); never rescan the model tree per song.
    model_suite_hash = config.tagger_version

    # Load audio ONCE before the backbone loop (both backbones use same sample rate)
    # This eliminates redundant fork-isolated loads + chromaprint computations
    t_audio_load = internal_ms()
    first_backbone = next(iter(heads_by_backbone))
    target_sr = cache.backbones[first_backbone].preprocess_params.sample_rate
    # The scan stores each new file's fingerprint and keeps it when it re-reads a changed file's tags;
    # compute one only when it is missing (an older library, or a file the scan has not fingerprinted).
    fingerprint_stored = song is not None and bool(stored_chromaprint(db, song))
    try:
        decoded = audio.result() if audio is not None else {}
        # A prefetch decoded 32 kHz exactly when the worker found the song needs a vector.
        needs_vibe = (
            VIBE_SAMPLE_RATE in decoded
            if audio is not None
            else song_needs_vibe_vector(db, song, cache, fingerprint_stored=fingerprint_stored)
        )
        wanted = [target_sr, VIBE_SAMPLE_RATE] if needs_vibe else [target_sr]
        missing = [rate for rate in wanted if rate not in decoded]
        if missing:
            # A decode made here (no prefetch) measures the file's lowpass in the same pass, for a song with no source record.
            measure = audio is None and song_needs_source_record(db, song)
            decoded.update(load_audio_mono_rates(library_path, missing, measure_cutoff=measure))
        shared_audio = decoded[target_sr]
    except AudioLoadShutdownError:
        raise
    except AudioLoadCrashError as e:
        logger.error(f"[processor] Audio load crashed for {path}: {e}")
        # A decoder crash may be transient or recoverable. Preserve the song
        # row and its associated tags/state/vectors for a later retry.
        elapsed = round((internal_ms().value - start_all.value) / 1000, 2)
        return ProcessFileResult(
            file_path=path,
            elapsed=elapsed,
            duration=None,
            heads_processed=0,
            tags_written=0,
            head_results={"_crash": {"status": "crash", "reason": str(e)}},
        )
    source_text = (
        _source_record(library_path, shared_audio.source_cutoff_hz)
        if song is not None and shared_audio.source_cutoff_measured
        else None
    )
    shared_chromaprint = (
        None if fingerprint_stored else compute_chromaprint(shared_audio.waveform, shared_audio.sample_rate)
    )
    timings["audio_load"] = internal_ms().value - t_audio_load.value
    duration_final = float(shared_audio.duration)
    # A backbone with a fused graph (ml_pipeline) runs it once per song: embeddings, loudness
    # and every head's scores in one call. If it fails, the cache falls back to the separate
    # models and this song's backbone runs the usual way below.
    pipeline_outputs: dict[str, PipelineOutputs] = {}
    pipeline_too_short: dict[str, str] = {}
    for backbone in [bb for bb in cache.pipelines if bb in heads_by_backbone]:
        t_pipeline = internal_ms()
        try:
            outputs = cache.pipelines[backbone].run_song(shared_audio.waveform)
        except Exception:
            logger.warning("[processor] Fused graph failed for %s on %s", backbone, path, exc_info=True)
            cache.drop_pipeline(backbone)
            continue
        timings[f"pipeline_{backbone}"] = internal_ms().value - t_pipeline.value
        if outputs is None:
            pipeline_too_short[backbone] = f"No patches produced for backbone {backbone!r} — audio may be too short"
        else:
            pipeline_outputs[backbone] = outputs
    separate = {
        bb: heads
        for bb, heads in heads_by_backbone.items()
        if bb not in pipeline_outputs and bb not in pipeline_too_short
    }
    embed_result = (
        compute_backbone_embeddings(cache, separate, shared_audio.waveform) if separate else BackboneEmbeddingResult()
    )
    timings.update(embed_result.timings)
    embed_result.too_short.update(pipeline_too_short)
    embed_result.embeddings.extend(
        BackboneEmbedding(backbone=bb, heads=heads_by_backbone[bb], embeddings=out.embeddings)
        for bb, out in pipeline_outputs.items()
    )

    # Too short for a backbone: its heads are skipped. A backbone that failed: its heads are errors, never "skipped",
    # or the song would count as analysed and nobody would try it again.
    for status, reasons in (("skipped", embed_result.too_short), ("error", embed_result.errors)):
        for bb, reason in reasons.items():
            for head in heads_by_backbone[bb]:
                all_head_results[head.meta.name] = {"status": status, "reason": reason}

    # Process head predictions sequentially (cheap, mutates shared state)
    embedding_streams: dict[str, EmbeddingStream] = {}
    failed_heads: dict[str, str] = {}
    for item in embed_result.embeddings:
        backbone, backbone_heads, embeddings_2d = item.backbone, item.heads, item.embeddings
        t_heads_start = internal_ms()
        fused = pipeline_outputs.get(backbone)
        result = run_heads(
            backbone_heads,
            embeddings_2d,
            precomputed=fused.head_scores if fused is not None else None,
        )
        timings[f"heads_{backbone}"] = internal_ms().value - t_heads_start.value
        # Store per-head timings
        for head_name, head_time_ms in result.per_head_timings.items():
            timings[f"head_{head_name}"] = head_time_ms
        total_heads_succeeded += result.heads_succeeded
        all_head_results.update(result.head_results)
        failed_heads.update(
            {
                name: str(head.get("error"))
                for name, head in result.head_results.items()
                if head.get("status") == "error"
            }
        )
        all_raw_output_streams.update(result.raw_output_streams_by_model_path)
        # Derive pooled track-level embedding command for this backbone. The
        # DB write is deferred: the typed command is carried to the worker, which
        # persists it through the aggregate scoped to (song, backbone) so other
        # backbones' vectors are never erased.
        if song is not None:
            assert library_path.library_id is not None  # validated above
            vector_command = persist_backbone_vector(backbone, embeddings_2d, model_suite_hash, path)
            if vector_command is not None:
                backbone_vector_commands.setdefault(backbone, []).append(vector_command)
            # ADR-038: keep the whole per-patch stream (with per-patch loudness) so
            # segmentation and pooling can change later without re-running models.
            if embeddings_2d.ndim == 2 and embeddings_2d.shape[0] > 0:
                embedding_streams[backbone] = build_embedding_stream(
                    backbone,
                    embeddings_2d,
                    shared_audio.waveform,
                    loudness_db=fused.loudness_db if fused is not None else None,
                )
        del embeddings_2d
        logger.debug(f"[processor] Released {backbone} embeddings from memory")
    if total_heads_succeeded == 0:
        # Check if all heads were skipped (vs failed)
        all_skipped = all(result.get("status") == "skipped" for result in all_head_results.values())
        if all_skipped:
            # All heads skipped due to short audio or other valid reasons
            # Return early with skipped result instead of raising error
            elapsed = round((internal_ms().value - start_all.value) / 1000, 2)
            logger.info(f"[processor] All heads skipped for {path} (e.g., audio too short) - returning empty result")
            return ProcessFileResult(
                file_path=path,
                elapsed=elapsed,
                duration=duration_final,
                heads_processed=0,
                tags_written=0,
                head_results=all_head_results,
            )
        # Some heads failed (not skipped) - this is an error
        msg = "No heads produced decisions; refusing to write tags"
        if embed_result.errors:
            msg += f" (failed backbones: {embed_result.errors})"
        raise RuntimeError(msg)
    # Text search's vector of the song: the 32 kHz decode made above (the heads' backbones read 16 kHz).
    # Best effort: whatever goes wrong here, the song's tags are still written.
    vibe_write: BackboneVectorWrite | None = None
    vibe_audio = decoded.pop(VIBE_SAMPLE_RATE, None)
    # Asked again: the model may have moved to the CPU during this song or the one before it (the decode was
    # started ahead). The song in hand finishes; the vectors it skips are made by the background run.
    if needs_vibe and vibe_audio is not None and cache.vibe is not None and _vibe_model_usable(cache):
        t_vibe = internal_ms()
        try:
            vibe_write = embed_song_vibe(cache.vibe, vibe_audio.waveform, path)
        except Exception:
            logger.warning("[processor] Vibe vector failed for %s", path, exc_info=True)
        timings["vibe"] = internal_ms().value - t_vibe.value
    del vibe_audio, decoded
    if vibe_write is not None:
        backbone_vector_commands[VIBE_BACKBONE] = [vibe_write]
    elif song is not None and not fingerprint_stored:
        # Nothing shows that an old vibe vector was made from this audio, and it would count as current.
        # An empty vibe part deletes it in the same write, so the backfill makes a new one.
        backbone_vector_commands[VIBE_BACKBONE] = []
    resolved_output_streams: list[DeferredOutputStreamWrite] = []
    loaded_streams: list[LoadedOutputStream] = []
    head_by_path = {str(head.meta.model_path): head.meta for heads in heads_by_backbone.values() for head in heads}
    if all_raw_output_streams:
        output_index_map = cached_model_output_index_map(db)
        for model_path, output_streams in all_raw_output_streams.items():
            output_ids_by_index = output_index_map.get(model_path)
            if output_ids_by_index is None:
                logger.warning(
                    "[process_file_workflow] Missing output registry for %s; skipping %d canonical streams",
                    model_path,
                    len(output_streams),
                )
                continue
            for output_stream in output_streams:
                output_id = output_ids_by_index.get(output_stream.output_index)
                if output_id is None:
                    logger.warning(
                        "[process_file_workflow] Missing output id for %s[%d]; skipping canonical stream",
                        model_path,
                        output_stream.output_index,
                    )
                    continue
                resolved_output_streams.append(
                    DeferredOutputStreamWrite(
                        output_id=output_id,
                        values=output_stream.values,
                        output_index=output_stream.output_index,
                    )
                )
                meta = head_by_path.get(str(model_path))
                if meta is not None and output_stream.output_index < len(meta.labels):
                    loaded_streams.append(
                        LoadedOutputStream(
                            head_name=meta.name,
                            output_id=output_id,
                            output_index=output_stream.output_index,
                            label=meta.labels[output_stream.output_index],
                            values=output_stream.values,
                        )
                    )

    t_mood = internal_ms()
    cutoffs = load_cutoffs(db)
    moods: SongMoods | None = None
    try:
        moods = decide_song_moods(loaded_streams, list(head_by_path.values()), cutoffs)
    except Exception:
        # The scores are kept, and the song waits for its moods; it is not analysed again for them.
        logger.warning("[processor] Could not decide the moods of %s", path, exc_info=True)
    timings["mood_aggregation"] = internal_ms().value - t_mood.value

    # Build deferred DB writes (executed synchronously by worker)
    deferred: DeferredFileWrites | None = None
    if song is not None:
        deferred = DeferredFileWrites(
            song=song,
            path=path,
            namespace=config.namespace,
            tagger_version=config.tagger_version,
            chromaprint=shared_chromaprint,
            raw_output_streams=resolved_output_streams,
            backbone_vectors=[
                DeferredBackboneVectorWrite(
                    backbone=backbone,
                    vectors=backbone_vector_commands.get(backbone, []),
                    embedding_stream=embedding_streams.get(backbone),
                )
                for backbone in sorted(set(backbone_vector_commands) | set(embedding_streams))
            ],
            failed_backbones=dict(embed_result.errors),
            failed_heads=failed_heads,
            moods=moods,
            cutoffs=cutoffs,
            conversion_source=source_text,
        )
    elapsed_ms = internal_ms().value - start_all.value
    elapsed = round(elapsed_ms / 1000, 2)

    # Build timing summary string (attached to result, logged by worker)
    timing_summary = build_timing_summary(timings, elapsed_ms, heads_by_backbone)
    return ProcessFileResult(
        file_path=path,
        elapsed=elapsed,
        duration=duration_final,
        heads_processed=total_heads_succeeded,
        tags_written=len(moods.head_scores) if moods is not None else 0,
        head_results=all_head_results,
        timing_summary=timing_summary,
        deferred_writes=deferred,
    )
