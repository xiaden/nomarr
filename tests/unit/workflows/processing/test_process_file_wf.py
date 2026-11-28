"""Tests for raw output stream packaging in process_file_workflow."""

from __future__ import annotations

import importlib
import logging
from concurrent.futures import Future
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import MagicMock, patch

import pytest

from nomarr.components.ml.audio.ml_audio_comp import AudioLoadCrashError
from nomarr.components.ml.inference.ml_backbone_embed_comp import BackboneEmbedding, BackboneEmbeddingResult
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.vector_dataclass import BackboneVectorWrite
from nomarr.helpers.dto.ml_dto import LoadAudioMonoResult, ProcessHeadPredictionsResult, RawOutputStream
from nomarr.helpers.dto.processing_dto import DeferredBackboneVectorWrite, DeferredOutputStreamWrite, ProcessorConfig
from nomarr.workflows.processing.process_file_wf import process_file_workflow


def _song() -> SongIdentity:
    return SongIdentity(
        library=LibraryIdentity(library_uuid="2621ebfb-71ff-5168-a812-5342ca310e8c", name="music", root_path="/music"),
        normalized_path="song.flac",
    )


@pytest.mark.unit
@pytest.mark.mocked
def test_process_file_workflow_packages_resolved_output_streams_and_skips_missing_indexes(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Registered output-index mappings become deferred writes; missing ones and unregistered paths are skipped.

    Only the single semantic registry association (``model_output_index_map``) is
    performed, and it attaches the registry-provided stable string ``output_id``
    to typed ``DeferredOutputStreamWrite`` commands. Missing output indexes and
    unregistered model paths are skipped with the existing warnings.
    """
    config = ProcessorConfig(
        models_dir="models",
        min_duration_s=30,
        allow_short=False,
        batch_size=4,
        namespace="nom",
        version_tag_key="tagger_version",
        tagger_version="v-test",
    )
    model_path = "models/heads/genre.onnx"
    unregistered_model_path = "models/heads/unregistered.onnx"
    head_model = cast("Any", SimpleNamespace(meta=SimpleNamespace(name="genre-head")))
    cache = cast(
        "Any",
        SimpleNamespace(
            warm=True,
            pipelines={},
            heads={"bb1": [head_model]},
            backbones={"bb1": SimpleNamespace(preprocess_params=SimpleNamespace(sample_rate=16000))},
        ),
    )
    mock_db = MagicMock()
    mock_db.ml.model_output_index_map.return_value = {
        model_path: {0: "ml_model_outputs/out-0", 2: "ml_model_outputs/out-2"}
    }
    library_path = MagicMock()
    library_path.is_valid.return_value = True
    library_path.absolute = Path("/music/song.flac")
    library_path.library_id = "libraries/lib1"
    embed_result = BackboneEmbeddingResult(
        embeddings=[BackboneEmbedding(backbone="bb1", heads=[head_model], embeddings=MagicMock())],
        errors={},
        timings={},
    )
    head_result = ProcessHeadPredictionsResult(
        heads_succeeded=1,
        head_results={"genre-head": {"status": "success"}},
        regression_heads=[],
        all_head_outputs=[],
        raw_output_streams_by_model_path={
            model_path: [
                RawOutputStream(output_index=0, values=[0.1, 0.9]),
                RawOutputStream(output_index=1, values=[0.4, 0.6]),
                RawOutputStream(output_index=2, values=[0.7, 0.3]),
            ],
            unregistered_model_path: [RawOutputStream(output_index=0, values=[0.5, 0.5])],
        },
        per_head_timings={},
    )

    with (
        caplog.at_level(logging.WARNING, logger="nomarr.workflows.processing.process_file_wf"),
        patch("nomarr.workflows.processing.process_file_wf.build_library_path_from_db", return_value=library_path),
        patch("nomarr.workflows.processing.process_file_wf.compute_model_suite_hash", return_value="suite-hash"),
        patch(
            "nomarr.workflows.processing.process_file_wf.load_audio_mono",
            return_value=LoadAudioMonoResult(waveform=MagicMock(), sample_rate=16000, duration=120.0),
        ),
        patch("nomarr.workflows.processing.process_file_wf.compute_chromaprint", return_value="fp"),
        patch("nomarr.workflows.processing.process_file_wf.compute_backbone_embeddings", return_value=embed_result),
        patch("nomarr.workflows.processing.process_file_wf.run_heads", return_value=head_result),
        patch(
            "nomarr.workflows.processing.process_file_wf.persist_backbone_vector",
            return_value=BackboneVectorWrite(
                vector=(0.25, 0.25),
                model_suite_hash="suite-hash",
                num_segments=3,
            ),
        ) as persist_vector_mock,
        patch("nomarr.workflows.processing.process_file_wf.collect_mood_outputs", return_value={}),
        patch("nomarr.workflows.processing.process_file_wf.build_timing_summary", return_value="timing-summary"),
    ):
        result = process_file_workflow(
            path="song.flac",
            config=config,
            cache=cache,
            db=mock_db,
            song=_song(),
        )

    mock_db.ml.model_output_index_map.assert_called_once_with()
    persist_vector_mock.assert_called_once()
    assert persist_vector_mock.call_args.args[0] == "bb1"
    assert persist_vector_mock.call_args.args[2] == "suite-hash"
    assert result.tags is not None
    assert result.tags.to_dict() == {"tagger_version": ("v-test",)}
    assert result.deferred_writes is not None
    assert result.deferred_writes.song == _song()
    assert result.deferred_writes.backbone_vectors == [
        DeferredBackboneVectorWrite(
            backbone="bb1",
            vectors=[
                BackboneVectorWrite(
                    vector=(0.25, 0.25),
                    model_suite_hash="suite-hash",
                    num_segments=3,
                )
            ],
        )
    ]
    assert result.deferred_writes.raw_output_streams == [
        DeferredOutputStreamWrite(output_id="ml_model_outputs/out-0", values=[0.1, 0.9], output_index=0),
        DeferredOutputStreamWrite(output_id="ml_model_outputs/out-2", values=[0.7, 0.3], output_index=2),
    ]
    # No storage-shaped keys / storage ids anywhere on the deferred payloads.
    assert not hasattr(result.deferred_writes, "file_id")
    vector_cmd = result.deferred_writes.backbone_vectors[0].vectors[0]
    assert isinstance(vector_cmd, BackboneVectorWrite)
    # Registry gating warnings are preserved: one for the unregistered model
    # path, one for the missing output index (index 1 on the registered path).
    warning_messages = [record.message for record in caplog.records if record.levelno == logging.WARNING]
    assert any("Missing output registry for models/heads/unregistered.onnx" in m for m in warning_messages)
    assert any(f"Missing output id for {model_path}[1]" in m for m in warning_messages)


@pytest.mark.unit
@pytest.mark.mocked
def test_audio_load_crash_returns_without_song_deletion() -> None:
    """Decoder crashes return a retryable result without deleting song data."""
    config = ProcessorConfig(
        models_dir="models",
        min_duration_s=30,
        allow_short=False,
        batch_size=4,
        namespace="nom",
        version_tag_key="tagger_version",
        tagger_version="v-test",
    )
    head = cast("Any", SimpleNamespace(meta=SimpleNamespace(name="genre-head")))
    cache = cast(
        "Any",
        SimpleNamespace(
            warm=True,
            pipelines={},
            heads={"bb1": [head]},
            backbones={"bb1": SimpleNamespace(preprocess_params=SimpleNamespace(sample_rate=16000))},
        ),
    )
    db = MagicMock()
    library_path = MagicMock()
    library_path.is_valid.return_value = True
    library_path.absolute = Path("/music/song.flac")

    with (
        patch("nomarr.workflows.processing.process_file_wf.build_library_path_from_db", return_value=library_path),
        patch("nomarr.workflows.processing.process_file_wf.compute_model_suite_hash", return_value="suite-hash"),
        patch(
            "nomarr.workflows.processing.process_file_wf.load_audio_mono",
            side_effect=AudioLoadCrashError("decoder unavailable"),
        ),
    ):
        result = process_file_workflow("song.flac", config, cache, db, song=_song())

    process_file_wf_module = importlib.import_module("nomarr.workflows.processing.process_file_wf")
    assert not hasattr(process_file_wf_module, "bulk_delete_songs")
    assert result.head_results == {"_crash": {"status": "crash", "reason": "decoder unavailable"}}
    assert result.tags is None


@pytest.mark.unit
@pytest.mark.mocked
def test_not_found_path_preserves_song_row() -> None:
    """A missing file on disk is reported and the song row is preserved."""
    config = ProcessorConfig(
        models_dir="models",
        min_duration_s=30,
        allow_short=False,
        batch_size=4,
        namespace="nom",
        version_tag_key="tagger_version",
        tagger_version="v-test",
    )
    cache = cast("Any", SimpleNamespace(warm=False))
    db = MagicMock()
    library = Library(name="music", root_path="C:/music")
    db.library.get_library_by_name.return_value = library
    library_path = MagicMock()
    library_path.is_valid.return_value = False
    library_path.status = "not_found"
    library_path.reason = "file missing on disk"
    library_path.library_id = "music"

    with (
        patch("nomarr.workflows.processing.process_file_wf.build_library_path_from_db", return_value=library_path),
    ):
        result = process_file_workflow("song.flac", config, cache, db, song=_song())

    db.library.remove_song_by_path.assert_not_called()
    process_file_wf_module = importlib.import_module("nomarr.workflows.processing.process_file_wf")
    assert not hasattr(process_file_wf_module, "bulk_delete_songs")
    assert result.tags is None
    assert result.head_results == {"_not_found": {"status": "not_found", "reason": "file missing on disk"}}


@pytest.mark.unit
@pytest.mark.mocked
def test_not_found_path_preserves_row_when_library_unresolved() -> None:
    """When the library no longer exists, the missing row remains preserved."""
    config = ProcessorConfig(
        models_dir="models",
        min_duration_s=30,
        allow_short=False,
        batch_size=4,
        namespace="nom",
        version_tag_key="tagger_version",
        tagger_version="v-test",
    )
    cache = cast("Any", SimpleNamespace(warm=False))
    db = MagicMock()
    db.library.get_library_by_name.return_value = None
    library_path = MagicMock()
    library_path.is_valid.return_value = False
    library_path.status = "not_found"
    library_path.reason = "file missing on disk"
    library_path.library_id = "music"

    with (
        patch("nomarr.workflows.processing.process_file_wf.build_library_path_from_db", return_value=library_path),
    ):
        result = process_file_workflow("song.flac", config, cache, db, song=_song())

    process_file_wf_module = importlib.import_module("nomarr.workflows.processing.process_file_wf")
    assert not hasattr(process_file_wf_module, "bulk_delete_songs")
    assert result.tags is None
    assert result.head_results == {"_not_found": {"status": "not_found", "reason": "file missing on disk"}}


@pytest.mark.unit
@pytest.mark.mocked
def test_all_heads_skipped_returns_tags_none() -> None:
    """When every head is skipped (e.g. short audio) the result carries ``tags=None``."""
    config = ProcessorConfig(
        models_dir="models",
        min_duration_s=30,
        allow_short=False,
        batch_size=4,
        namespace="nom",
        version_tag_key="tagger_version",
        tagger_version="v-test",
    )
    head = cast("Any", SimpleNamespace(meta=SimpleNamespace(name="genre-head")))
    cache = cast(
        "Any",
        SimpleNamespace(
            warm=True,
            pipelines={},
            heads={"bb1": [head]},
            backbones={"bb1": SimpleNamespace(preprocess_params=SimpleNamespace(sample_rate=16000))},
        ),
    )
    db = MagicMock()
    library_path = MagicMock()
    library_path.is_valid.return_value = True
    library_path.absolute = Path("/music/song.flac")
    library_path.library_id = "libraries/lib1"
    embed_result = BackboneEmbeddingResult(embeddings=[], errors={"bb1": "audio too short"}, timings={})

    with (
        patch("nomarr.workflows.processing.process_file_wf.build_library_path_from_db", return_value=library_path),
        patch("nomarr.workflows.processing.process_file_wf.compute_model_suite_hash", return_value="suite-hash"),
        patch(
            "nomarr.workflows.processing.process_file_wf.load_audio_mono",
            return_value=LoadAudioMonoResult(waveform=MagicMock(), sample_rate=16000, duration=5.0),
        ),
        patch("nomarr.workflows.processing.process_file_wf.compute_chromaprint", return_value="fp"),
        patch("nomarr.workflows.processing.process_file_wf.compute_backbone_embeddings", return_value=embed_result),
    ):
        result = process_file_workflow("song.flac", config, cache, db, song=_song())

    assert result.tags is None
    assert result.head_results == {"genre-head": {"status": "skipped", "reason": "audio too short"}}


@pytest.mark.unit
@pytest.mark.mocked
@pytest.mark.parametrize("status", ["invalid_config", "unknown"])
def test_invalid_resolution_status_raises_without_song_deletion(status: str) -> None:
    """Only ``not_found`` is report-only; every other invalid resolution raises and deletes nothing.

    The commit narrowed the invalid-resolution branch to a ``not_found`` carve-out: a
    config-invalid or unknown path must raise ``ValueError`` rather than being downgraded
    to a report-only result. No deletion surface is reachable on this path.
    """
    config = ProcessorConfig(
        models_dir="models",
        min_duration_s=30,
        allow_short=False,
        batch_size=4,
        namespace="nom",
        version_tag_key="tagger_version",
        tagger_version="v-test",
    )
    cache = cast("Any", SimpleNamespace(warm=False))
    db = MagicMock()
    library_path = MagicMock()
    library_path.is_valid.return_value = False
    library_path.status = status
    library_path.reason = "not a supported audio file format"
    library_path.library_id = "music"

    with (
        patch("nomarr.workflows.processing.process_file_wf.build_library_path_from_db", return_value=library_path),
        pytest.raises(ValueError, match=rf"Path validation failed \({status}\): not a supported audio file format"),
    ):
        process_file_workflow("song.flac", config, cache, db, song=_song())

    db.library.remove_song_by_path.assert_not_called()


# ---------------------------------------------------------------------------
# Audio decoded ahead of time by the worker (prefetch)
#
# Spec: the worker decodes the next song while the current one runs and hands the
# decode to process_file_workflow. The workflow must use that waveform as-is, fall
# back to decoding itself when the sample rate is not the backbones', and treat a
# failed prefetched decode exactly like a failed inline one (retryable crash, row kept).
# ---------------------------------------------------------------------------


def _skipping_setup() -> tuple[ProcessorConfig, Any, MagicMock, MagicMock, BackboneEmbeddingResult]:
    config = ProcessorConfig(
        models_dir="models",
        min_duration_s=30,
        allow_short=False,
        batch_size=4,
        namespace="nom",
        version_tag_key="tagger_version",
        tagger_version="v-test",
    )
    head = cast("Any", SimpleNamespace(meta=SimpleNamespace(name="genre-head")))
    cache = cast(
        "Any",
        SimpleNamespace(
            warm=True,
            pipelines={},
            heads={"bb1": [head]},
            backbones={"bb1": SimpleNamespace(preprocess_params=SimpleNamespace(sample_rate=16000))},
        ),
    )
    library_path = MagicMock()
    library_path.is_valid.return_value = True
    library_path.absolute = Path("/music/song.flac")
    library_path.library_id = "libraries/lib1"
    embed_result = BackboneEmbeddingResult(embeddings=[], errors={"bb1": "audio too short"}, timings={})
    return config, cache, MagicMock(), library_path, embed_result


def _future(result: LoadAudioMonoResult | None = None, error: Exception | None = None) -> Future[LoadAudioMonoResult]:
    future: Future[LoadAudioMonoResult] = Future()
    if error is not None:
        future.set_exception(error)
    else:
        assert result is not None
        future.set_result(result)
    return future


@pytest.mark.unit
@pytest.mark.mocked
def test_prefetched_audio_is_used_without_decoding_again() -> None:
    config, cache, db, library_path, embed_result = _skipping_setup()
    waveform = MagicMock()
    prefetched = _future(LoadAudioMonoResult(waveform=waveform, sample_rate=16000, duration=5.0))

    with (
        patch("nomarr.workflows.processing.process_file_wf.build_library_path_from_db", return_value=library_path),
        patch("nomarr.workflows.processing.process_file_wf.compute_model_suite_hash", return_value="suite-hash"),
        patch("nomarr.workflows.processing.process_file_wf.load_audio_mono") as load,
        patch("nomarr.workflows.processing.process_file_wf.compute_chromaprint", return_value="fp"),
        patch(
            "nomarr.workflows.processing.process_file_wf.compute_backbone_embeddings", return_value=embed_result
        ) as embed,
    ):
        result = process_file_workflow("song.flac", config, cache, db, song=_song(), audio=prefetched)

    load.assert_not_called()
    assert embed.call_args.args[2] is waveform
    assert result.duration == 5.0


@pytest.mark.unit
@pytest.mark.mocked
def test_prefetched_audio_at_another_sample_rate_is_decoded_again() -> None:
    config, cache, db, library_path, embed_result = _skipping_setup()
    prefetched = _future(LoadAudioMonoResult(waveform=MagicMock(), sample_rate=44100, duration=5.0))
    inline = LoadAudioMonoResult(waveform=MagicMock(), sample_rate=16000, duration=5.0)

    with (
        patch("nomarr.workflows.processing.process_file_wf.build_library_path_from_db", return_value=library_path),
        patch("nomarr.workflows.processing.process_file_wf.compute_model_suite_hash", return_value="suite-hash"),
        patch("nomarr.workflows.processing.process_file_wf.load_audio_mono", return_value=inline) as load,
        patch("nomarr.workflows.processing.process_file_wf.compute_chromaprint", return_value="fp"),
        patch(
            "nomarr.workflows.processing.process_file_wf.compute_backbone_embeddings", return_value=embed_result
        ) as embed,
    ):
        process_file_workflow("song.flac", config, cache, db, song=_song(), audio=prefetched)

    load.assert_called_once_with(library_path, target_sr=16000)
    assert embed.call_args.args[2] is inline.waveform


@pytest.mark.unit
@pytest.mark.mocked
def test_a_failed_prefetched_decode_is_a_retryable_crash() -> None:
    config, cache, db, library_path, _embed = _skipping_setup()
    prefetched = _future(error=AudioLoadCrashError("decoder unavailable"))

    with (
        patch("nomarr.workflows.processing.process_file_wf.build_library_path_from_db", return_value=library_path),
        patch("nomarr.workflows.processing.process_file_wf.compute_model_suite_hash", return_value="suite-hash"),
        patch("nomarr.workflows.processing.process_file_wf.load_audio_mono") as load,
    ):
        result = process_file_workflow("song.flac", config, cache, db, song=_song(), audio=prefetched)

    load.assert_not_called()
    assert result.head_results == {"_crash": {"status": "crash", "reason": "decoder unavailable"}}
    assert result.tags is None


@pytest.mark.unit
@pytest.mark.mocked
@pytest.mark.parametrize(("stored", "computed"), [("stored-fp", False), (None, True)])
def test_the_worker_fingerprints_only_songs_without_a_stored_fingerprint(stored: str | None, computed: bool) -> None:
    """The scan stores each new file's fingerprint; the worker computes one only when none is stored (a
    changed file whose fingerprint the rescan cleared).
    """
    config, cache, db, library_path, embed_result = _skipping_setup()
    prefetched = _future(LoadAudioMonoResult(waveform=MagicMock(), sample_rate=16000, duration=5.0))

    with (
        patch("nomarr.workflows.processing.process_file_wf.build_library_path_from_db", return_value=library_path),
        patch("nomarr.workflows.processing.process_file_wf.compute_model_suite_hash", return_value="suite-hash"),
        patch("nomarr.workflows.processing.process_file_wf.stored_chromaprint", return_value=stored),
        patch("nomarr.workflows.processing.process_file_wf.compute_chromaprint", return_value="fp") as fingerprint,
        patch("nomarr.workflows.processing.process_file_wf.compute_backbone_embeddings", return_value=embed_result),
    ):
        process_file_workflow("song.flac", config, cache, db, song=_song(), audio=prefetched)

    assert fingerprint.called is computed


def _fused_setup(run_song: Any) -> tuple[Any, Any, Any]:
    """A cache whose backbone ``bb1`` has a fused graph, and the head decisions' result."""
    import numpy as np

    from nomarr.components.ml.onnx.ml_pipeline import PipelineOutputs

    head = cast("Any", SimpleNamespace(meta=SimpleNamespace(name="genre-head", model_stem="genre-stem")))
    outputs = PipelineOutputs(
        embeddings=np.ones((3, 4), dtype=np.float32),
        loudness_db=np.array([-10.0, -20.0, -30.0], dtype=np.float32),
        head_scores={"genre-stem": np.full((3, 2), 0.5, dtype=np.float32)},
    )
    pipeline = SimpleNamespace(run_song=MagicMock(side_effect=run_song(outputs)))
    cache = SimpleNamespace(
        warm=True,
        pipelines={"bb1": pipeline},
        heads={"bb1": [head]},
        backbones={"bb1": SimpleNamespace(preprocess_params=SimpleNamespace(sample_rate=16000))},
        drop_pipeline=MagicMock(),
    )
    heads_result = ProcessHeadPredictionsResult(
        heads_succeeded=1,
        head_results={"genre-head": {"status": "success"}},
        regression_heads=[],
        all_head_outputs=[],
        raw_output_streams_by_model_path={},
        per_head_timings={},
    )
    return cache, outputs, heads_result


def _run_fused(cache: Any, heads_result: Any, separate_result: Any) -> dict[str, Any]:
    config = ProcessorConfig(
        models_dir="models",
        min_duration_s=30,
        allow_short=False,
        batch_size=4,
        namespace="nom",
        version_tag_key="tagger_version",
        tagger_version="v-test",
    )
    library_path = MagicMock()
    library_path.is_valid.return_value = True
    library_path.absolute = Path("/music/song.flac")
    library_path.library_id = "libraries/lib1"
    audio = _future(LoadAudioMonoResult(waveform=MagicMock(), sample_rate=16000, duration=120.0))
    wf = "nomarr.workflows.processing.process_file_wf"
    with (
        patch(f"{wf}.build_library_path_from_db", return_value=library_path),
        patch(f"{wf}.compute_model_suite_hash", return_value="suite-hash"),
        patch(f"{wf}.stored_chromaprint", return_value="fp"),
        patch(f"{wf}.compute_backbone_embeddings", return_value=separate_result) as separate,
        patch(f"{wf}.run_heads", return_value=heads_result) as heads,
        patch(f"{wf}.persist_backbone_vector", return_value=None),
        patch(f"{wf}.build_embedding_stream") as stream,
        patch(f"{wf}.collect_mood_outputs", return_value={}),
        patch(f"{wf}.build_timing_summary", return_value="t"),
    ):
        process_file_workflow("song.flac", config, cache, MagicMock(), song=_song(), audio=audio)
    return {"separate": separate, "heads": heads, "stream": stream}


@pytest.mark.unit
@pytest.mark.mocked
def test_a_fused_graph_feeds_the_head_decisions_and_the_stored_stream() -> None:
    """A backbone with a fused graph runs it once: its embeddings, loudness and head scores go to the same
    head decisions and embedding stream the separate models fed; the separate path is not run.
    """
    cache, outputs, heads_result = _fused_setup(lambda out: [out])
    calls = _run_fused(cache, heads_result, BackboneEmbeddingResult())

    calls["separate"].assert_not_called()
    (heads_call,) = calls["heads"].call_args_list
    assert heads_call.args[1] is outputs.embeddings
    assert heads_call.kwargs["precomputed"] is outputs.head_scores
    (stream_call,) = calls["stream"].call_args_list
    assert stream_call.args[1] is outputs.embeddings
    assert stream_call.kwargs["loudness_db"] is outputs.loudness_db
    cache.drop_pipeline.assert_not_called()


@pytest.mark.unit
@pytest.mark.mocked
def test_a_failing_fused_graph_falls_back_to_the_separate_models_for_the_same_song() -> None:
    import numpy as np

    cache, _outputs, heads_result = _fused_setup(lambda _out: RuntimeError("CUDA failure"))
    embeddings = np.zeros((3, 4), dtype=np.float32)
    separate_result = BackboneEmbeddingResult(
        embeddings=[BackboneEmbedding(backbone="bb1", heads=cache.heads["bb1"], embeddings=embeddings)]
    )
    calls = _run_fused(cache, heads_result, separate_result)

    cache.drop_pipeline.assert_called_once_with("bb1")
    assert set(calls["separate"].call_args.args[1]) == {"bb1"}
    assert calls["heads"].call_args.kwargs["precomputed"] is None
    assert calls["stream"].call_args.kwargs["loudness_db"] is None
