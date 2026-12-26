"""Tests for raw output stream packaging in process_file_workflow."""

from __future__ import annotations

import logging
from concurrent.futures import Future
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import MagicMock, patch

import pytest

from nomarr.components.ml.audio.ml_audio_comp import AudioLoadCrashError
from nomarr.components.ml.inference.ml_backbone_embed_comp import BackboneEmbedding, BackboneEmbeddingResult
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


@pytest.mark.spec("20261223-075510-stored-output-streams-are-matched-to-a-head-and-label-through-the-model-")
@pytest.mark.proves("A stored output is tied to its label through the model's output index")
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
    head_model = cast("Any", SimpleNamespace(meta=SimpleNamespace(name="genre-head", model_path=model_path, labels=[])))
    cache = cast(
        "Any",
        SimpleNamespace(
            warm=True,
            vibe=None,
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
        patch("nomarr.workflows.processing.process_file_wf.build_library_path_for_song", return_value=library_path),
        # The suite hash is the startup tagger_version: a per-file rescan of the model tree must not happen.
        patch(
            "nomarr.components.ml.onnx.ml_discovery_comp.compute_model_suite_hash",
            side_effect=AssertionError("model tree rescanned per file"),
        ),
        patch(
            "nomarr.workflows.processing.process_file_wf.load_audio_mono_rates",
            return_value={16000: LoadAudioMonoResult(waveform=MagicMock(), sample_rate=16000, duration=120.0)},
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
        patch("nomarr.workflows.processing.process_file_wf.load_cutoffs", return_value={}),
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
    assert persist_vector_mock.call_args.args[2] == config.tagger_version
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


@pytest.mark.spec("20261222-034755-a-failure-is-recorded-against-the-song-backbone-or-head-that-failed-and-")
@pytest.mark.proves("the failure is recorded against what failed and the other backbones, heads and songs still run.")
@pytest.mark.unit
@pytest.mark.mocked
def test_a_failed_head_is_reported_while_the_other_heads_results_are_kept() -> None:
    """The song would otherwise count as analysed with a head missing and never be tried again."""
    config, cache, db, library_path, _too_short = _skipping_setup()
    good = SimpleNamespace(meta=SimpleNamespace(name="mood_happy", model_path="m/happy.onnx", labels=[]))
    bad = SimpleNamespace(meta=SimpleNamespace(name="mood_sad", model_path="m/sad.onnx", labels=[]))
    cache.heads = {"bb1": [good, bad]}
    embedded = BackboneEmbeddingResult(
        embeddings=[BackboneEmbedding(backbone="bb1", heads=[good, bad], embeddings=MagicMock())]
    )
    heads = ProcessHeadPredictionsResult(
        heads_succeeded=1,
        head_results={"mood_happy": {"status": "success"}, "mood_sad": {"status": "error", "error": "CUDA failure"}},
        raw_output_streams_by_model_path={},
        per_head_timings={},
    )
    with (
        patch("nomarr.workflows.processing.process_file_wf.build_library_path_for_song", return_value=library_path),
        patch("nomarr.workflows.processing.process_file_wf.compute_chromaprint", return_value="fp"),
        patch("nomarr.workflows.processing.process_file_wf.compute_backbone_embeddings", return_value=embedded),
        patch("nomarr.workflows.processing.process_file_wf.run_heads", return_value=heads),
        patch("nomarr.workflows.processing.process_file_wf.persist_backbone_vector", return_value=None),
        patch("nomarr.workflows.processing.process_file_wf.load_cutoffs", return_value={}),
        patch("nomarr.workflows.processing.process_file_wf.build_timing_summary", return_value=""),
    ):
        result = process_file_workflow(
            "song.flac",
            config,
            cache,
            db,
            song=_song(),
            audio=_future(LoadAudioMonoResult(waveform=MagicMock(), sample_rate=16000, duration=200.0)),
        )

    assert result.deferred_writes is not None
    assert result.deferred_writes.failed_heads == {"mood_sad": "CUDA failure"}
    assert result.deferred_writes.failed_backbones == {}


@pytest.mark.spec("20261222-034755-a-failure-is-recorded-against-the-song-backbone-or-head-that-failed-and-")
@pytest.mark.proves("The song stays in the library and is marked errored until its file changes or someone retries it.")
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
            vibe=None,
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
        patch("nomarr.workflows.processing.process_file_wf.build_library_path_for_song", return_value=library_path),
        patch(
            "nomarr.workflows.processing.process_file_wf.load_audio_mono_rates",
            side_effect=AudioLoadCrashError("decoder unavailable"),
        ),
    ):
        result = process_file_workflow("song.flac", config, cache, db, song=_song())

    db.library.remove_song_by_path.assert_not_called()
    db.library.remove_song.assert_not_called()
    assert result.head_results == {"_crash": {"status": "crash", "reason": "decoder unavailable"}}
    assert result.deferred_writes is None


@pytest.mark.spec("20261225-230613-a-song-too-short-for-one-patch-still-counts-as-analysed")
@pytest.mark.proves("Audio too short to produce a patch yields no embedding, the song's heads are reported skipped")
@pytest.mark.unit
@pytest.mark.mocked
def test_all_heads_skipped_returns_no_deferred_writes() -> None:
    """When every head is skipped (e.g. short audio) the result carries no deferred writes."""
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
            vibe=None,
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
    embed_result = BackboneEmbeddingResult(too_short={"bb1": "audio too short"})

    with (
        patch("nomarr.workflows.processing.process_file_wf.build_library_path_for_song", return_value=library_path),
        patch(
            "nomarr.workflows.processing.process_file_wf.load_audio_mono_rates",
            return_value={16000: LoadAudioMonoResult(waveform=MagicMock(), sample_rate=16000, duration=5.0)},
        ),
        patch("nomarr.workflows.processing.process_file_wf.compute_chromaprint", return_value="fp"),
        patch("nomarr.workflows.processing.process_file_wf.compute_backbone_embeddings", return_value=embed_result),
    ):
        result = process_file_workflow("song.flac", config, cache, db, song=_song())

    assert result.deferred_writes is None
    assert result.head_results == {"genre-head": {"status": "skipped", "reason": "audio too short"}}


@pytest.mark.spec("20261222-034755-only-a-scan-that-proves-a-file-absent-removes-its-library-record")
@pytest.mark.proves("Every other operation keeps the record when a file is missing or the result is inconclusive.")
@pytest.mark.unit
@pytest.mark.mocked
@pytest.mark.parametrize("status", ["invalid_config", "unknown"])
def test_invalid_resolution_status_raises_without_song_deletion(status: str) -> None:
    """An invalid resolution raises ``ValueError`` and deletes nothing."""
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
        patch("nomarr.workflows.processing.process_file_wf.build_library_path_for_song", return_value=library_path),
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
            vibe=None,
            pipelines={},
            heads={"bb1": [head]},
            backbones={"bb1": SimpleNamespace(preprocess_params=SimpleNamespace(sample_rate=16000))},
        ),
    )
    library_path = MagicMock()
    library_path.is_valid.return_value = True
    library_path.absolute = Path("/music/song.flac")
    library_path.library_id = "libraries/lib1"
    embed_result = BackboneEmbeddingResult(too_short={"bb1": "audio too short"})
    return config, cache, MagicMock(), library_path, embed_result


@pytest.mark.spec("20261222-034755-a-failure-is-recorded-against-the-song-backbone-or-head-that-failed-and-")
@pytest.mark.proves("the failure is recorded against what failed and the other backbones, heads and songs still run.")
@pytest.mark.unit
@pytest.mark.mocked
def test_a_failed_backbone_is_an_error_and_never_an_empty_success() -> None:
    """A model that failed (no GPU memory, a broken session) must not look like a song too short to analyse:
    that song would be marked processed with nothing stored, and never tried again."""
    config, cache, db, library_path, _too_short = _skipping_setup()
    failed = BackboneEmbeddingResult(errors={"bb1": "CUDA error"})

    with (
        patch("nomarr.workflows.processing.process_file_wf.build_library_path_for_song", return_value=library_path),
        patch("nomarr.workflows.processing.process_file_wf.compute_chromaprint", return_value="fp"),
        patch("nomarr.workflows.processing.process_file_wf.compute_backbone_embeddings", return_value=failed),
        pytest.raises(RuntimeError, match="CUDA error"),
    ):
        process_file_workflow(
            "song.flac",
            config,
            cache,
            db,
            song=_song(),
            audio=_future(LoadAudioMonoResult(waveform=MagicMock(), sample_rate=16000, duration=200.0)),
        )


def _future(
    result: LoadAudioMonoResult | None = None, error: Exception | None = None
) -> Future[dict[int, LoadAudioMonoResult]]:
    future: Future[dict[int, LoadAudioMonoResult]] = Future()
    if error is not None:
        future.set_exception(error)
    else:
        assert result is not None
        future.set_result({result.sample_rate: result})
    return future


@pytest.mark.spec("20261222-034755-a-failure-is-recorded-against-the-song-backbone-or-head-that-failed-and-")
@pytest.mark.proves("The song stays in the library and is marked errored until its file changes or someone retries it.")
@pytest.mark.unit
@pytest.mark.mocked
def test_a_failed_prefetched_decode_is_a_retryable_crash() -> None:
    config, cache, db, library_path, _embed = _skipping_setup()
    prefetched = _future(error=AudioLoadCrashError("decoder unavailable"))

    with (
        patch("nomarr.workflows.processing.process_file_wf.build_library_path_for_song", return_value=library_path),
        patch("nomarr.workflows.processing.process_file_wf.load_audio_mono_rates") as load,
    ):
        result = process_file_workflow("song.flac", config, cache, db, song=_song(), audio=prefetched)

    load.assert_not_called()
    assert result.head_results == {"_crash": {"status": "crash", "reason": "decoder unavailable"}}
    assert result.deferred_writes is None


def _fused_setup(run_song: Any) -> tuple[Any, Any, Any]:
    """A cache whose backbone ``bb1`` has a fused graph, and the head decisions' result."""
    import numpy as np

    from nomarr.components.ml.onnx.ml_pipeline import PipelineOutputs

    head = cast(
        "Any",
        SimpleNamespace(
            meta=SimpleNamespace(name="genre-head", model_path="models/heads/genre.onnx", model_stem="genre-stem")
        ),
    )
    outputs = PipelineOutputs(
        embeddings=np.ones((3, 4), dtype=np.float32),
        loudness_db=np.array([-10.0, -20.0, -30.0], dtype=np.float32),
        head_scores={"genre-stem": np.full((3, 2), 0.5, dtype=np.float32)},
    )
    pipeline = SimpleNamespace(run_song=MagicMock(side_effect=run_song(outputs)))
    cache = SimpleNamespace(
        warm=True,
        vibe=None,
        pipelines={"bb1": pipeline},
        heads={"bb1": [head]},
        backbones={"bb1": SimpleNamespace(preprocess_params=SimpleNamespace(sample_rate=16000))},
        drop_pipeline=MagicMock(),
    )
    heads_result = ProcessHeadPredictionsResult(
        heads_succeeded=1,
        head_results={"genre-head": {"status": "success"}},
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
        patch(f"{wf}.build_library_path_for_song", return_value=library_path),
        patch(f"{wf}.stored_chromaprint", return_value="fp"),
        patch(f"{wf}.compute_backbone_embeddings", return_value=separate_result) as separate,
        patch(f"{wf}.run_heads", return_value=heads_result) as heads,
        patch(f"{wf}.persist_backbone_vector", return_value=None),
        patch(f"{wf}.build_embedding_stream") as stream,
        patch(f"{wf}.load_cutoffs", return_value={}),
        patch(f"{wf}.build_timing_summary", return_value="t"),
    ):
        process_file_workflow("song.flac", config, cache, MagicMock(), song=_song(), audio=audio)
    return {"separate": separate, "heads": heads, "stream": stream}


@pytest.mark.spec("20261221-073411-a-failing-fused-graph-falls-back-to-the-separate-models-for-the-same-son")
@pytest.mark.proves(
    "A fused graph that fails on a song is dropped, and that song runs again through the separate models"
)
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


@pytest.mark.spec("20261225-230714-analysis-has-priority-over-the-vibe-vector-run")
@pytest.mark.proves("when the vibe model has no room or fails, the song is analysed and tagged as before")
@pytest.mark.unit
@pytest.mark.mocked
@pytest.mark.parametrize("mode", ["ok", "fails", "unloaded"])
def test_a_new_song_gets_a_vibe_vector_and_a_vibe_failure_never_fails_the_analysis(
    mode: str, caplog: pytest.LogCaptureFixture
) -> None:
    """The vibe vector rides in the same deferred write as the song's other results; none is written (and any old one is deleted) when it fails.

    A vibe model that is not loaded (no room on the GPU) is skipped with no second decode and no warning.
    """
    vibe_fails = mode == "fails"
    config = ProcessorConfig(
        models_dir="models",
        min_duration_s=30,
        allow_short=False,
        batch_size=4,
        namespace="nom",
        version_tag_key="tagger_version",
        tagger_version="v-test",
    )
    head_model = cast(
        "Any", SimpleNamespace(meta=SimpleNamespace(name="genre-head", model_path="models/heads/genre.onnx"))
    )
    vibe_model = SimpleNamespace(tag="vibe:t", device=None if mode == "unloaded" else "cpu")
    cache = cast(
        "Any",
        SimpleNamespace(
            warm=True,
            device="cpu",
            vibe=vibe_model,
            heads={"bb1": [head_model]},
            backbones={"bb1": SimpleNamespace(preprocess_params=SimpleNamespace(sample_rate=16000))},
            pipelines={},
        ),
    )
    mock_db = MagicMock()
    mock_db.ml.model_output_index_map.return_value = {}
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
        raw_output_streams_by_model_path={},
        per_head_timings={},
    )
    vibe_command = BackboneVectorWrite(vector=(0.5, 0.5), model_suite_hash="vibe:t", num_segments=2)
    sample_rates: list[int] = []

    def load(_path: object, rates: list[int], *, measure_cutoff: bool = False) -> dict[int, LoadAudioMonoResult]:
        sample_rates.extend(rates)
        return {r: LoadAudioMonoResult(waveform=MagicMock(), sample_rate=r, duration=120.0) for r in rates}

    with (
        patch("nomarr.workflows.processing.process_file_wf.build_library_path_for_song", return_value=library_path),
        patch("nomarr.workflows.processing.process_file_wf.load_audio_mono_rates", side_effect=load),
        patch("nomarr.workflows.processing.process_file_wf.stored_chromaprint", return_value=None),  # a new song
        patch("nomarr.workflows.processing.process_file_wf.compute_chromaprint", return_value="fp"),
        patch("nomarr.workflows.processing.process_file_wf.compute_backbone_embeddings", return_value=embed_result),
        patch("nomarr.workflows.processing.process_file_wf.run_heads", return_value=head_result),
        patch(
            "nomarr.workflows.processing.process_file_wf.persist_backbone_vector",
            return_value=BackboneVectorWrite(vector=(0.25, 0.25), model_suite_hash="suite-hash", num_segments=3),
        ),
        patch("nomarr.workflows.processing.process_file_wf.load_cutoffs", return_value={}),
        patch("nomarr.workflows.processing.process_file_wf.build_timing_summary", return_value="timing-summary"),
        patch(
            "nomarr.workflows.processing.process_file_wf.embed_song_vibe",
            side_effect=RuntimeError("vibe broke") if vibe_fails else None,
            return_value=vibe_command,
        ),
    ):
        result = process_file_workflow(path="song.flac", config=config, cache=cache, db=mock_db, song=_song())

    assert result.deferred_writes is not None  # the song is analysed whatever the vibe model does
    assert result.deferred_writes is not None
    parts = {part.backbone: part for part in result.deferred_writes.backbone_vectors}
    assert "bb1" in parts
    if mode == "unloaded":
        assert sample_rates == [16000]
        assert parts["vibe"].vectors == []  # a new song's old vector (if any) is deleted in the same write
        assert not [r for r in caplog.records if r.levelname == "WARNING"]
        return
    assert sample_rates == [16000, 32000]  # the vibe model reads its own 32 kHz decode
    if vibe_fails:
        assert parts["vibe"].vectors == []
    else:
        assert parts["vibe"].vectors == [vibe_command]
