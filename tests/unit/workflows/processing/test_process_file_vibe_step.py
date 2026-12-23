"""The vibe step of ``process_file_workflow``: when it decodes, when it keeps a stored vector, and what a stop does."""

from __future__ import annotations

from concurrent.futures import Future
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import MagicMock, patch

import pytest

from nomarr.components.ml.audio.ml_audio_comp import AudioLoadShutdownError
from nomarr.components.ml.inference.ml_backbone_embed_comp import BackboneEmbedding, BackboneEmbeddingResult
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.vector_dataclass import BackboneVectorWrite
from nomarr.helpers.dto.ml_dto import LoadAudioMonoResult, ProcessHeadPredictionsResult
from nomarr.helpers.dto.processing_dto import ProcessFileResult, ProcessorConfig
from nomarr.workflows.processing.process_file_wf import process_file_workflow

_SPEC = "20261223-060106-every-newly-analysed-song-gets-a-vibe-vector-in-its-analysis-and-a-vibe-"
_VIBE_COMMAND = BackboneVectorWrite(vector=(0.5, 0.5), model_suite_hash="vibe:t", num_segments=2)


def _run(
    *,
    fingerprint: str | None,
    has_vector: bool = False,
    shutdown_on_decode: bool = False,
    vibe_fails: bool = False,
    prefetched: dict[int, LoadAudioMonoResult] | None = None,
    cache_device: str = "cpu",
    vibe_device: str = "cpu",
) -> tuple[ProcessFileResult, list[list[int]], MagicMock]:
    """Analyse one song with the vibe model loaded; returns the result, the rate lists decoded here, and the db."""
    config = ProcessorConfig(
        models_dir="models",
        min_duration_s=30,
        allow_short=False,
        batch_size=4,
        namespace="nom",
        version_tag_key="tagger_version",
        tagger_version="v-test",
    )
    head_model = cast("Any", SimpleNamespace(meta=SimpleNamespace(name="genre-head")))
    cache = cast(
        "Any",
        SimpleNamespace(
            warm=True,
            device=cache_device,
            vibe=SimpleNamespace(tag="vibe:t", device=vibe_device),
            heads={"bb1": [head_model]},
            backbones={"bb1": SimpleNamespace(preprocess_params=SimpleNamespace(sample_rate=16000))},
            pipelines={},
        ),
    )
    db = MagicMock()
    db.ml.model_output_index_map.return_value = {}
    db.ml.has_song_vector.return_value = has_vector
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
        raw_output_streams_by_model_path={},
        per_head_timings={},
    )
    decodes: list[list[int]] = []

    def load(_path: object, rates: list[int]) -> dict[int, LoadAudioMonoResult]:
        decodes.append(list(rates))
        if shutdown_on_decode:
            raise AudioLoadShutdownError("stop requested")
        return {r: LoadAudioMonoResult(waveform=MagicMock(), sample_rate=r, duration=120.0) for r in rates}

    audio: Future[dict[int, LoadAudioMonoResult]] | None = None
    if prefetched is not None:
        audio = Future()
        audio.set_result(prefetched)

    song = SongIdentity(
        library=LibraryIdentity(library_uuid="2621ebfb-71ff-5168-a812-5342ca310e8c", name="music", root_path="/music"),
        normalized_path="song.flac",
    )
    with (
        patch("nomarr.workflows.processing.process_file_wf.build_library_path_for_song", return_value=library_path),
        patch("nomarr.workflows.processing.process_file_wf.load_audio_mono_rates", side_effect=load),
        patch("nomarr.workflows.processing.process_file_wf.stored_chromaprint", return_value=fingerprint),
        patch("nomarr.workflows.processing.process_file_wf.compute_chromaprint", return_value="fp"),
        patch("nomarr.workflows.processing.process_file_wf.compute_backbone_embeddings", return_value=embed_result),
        patch("nomarr.workflows.processing.process_file_wf.run_heads", return_value=head_result),
        patch(
            "nomarr.workflows.processing.process_file_wf.persist_backbone_vector",
            return_value=BackboneVectorWrite(vector=(0.25, 0.25), model_suite_hash="suite-hash", num_segments=3),
        ),
        patch("nomarr.workflows.processing.process_file_wf.collect_mood_outputs", return_value={}),
        patch("nomarr.workflows.processing.process_file_wf.build_timing_summary", return_value="timing-summary"),
        patch(
            "nomarr.workflows.processing.process_file_wf.embed_song_vibe",
            side_effect=RuntimeError("vibe broke") if vibe_fails else None,
            return_value=_VIBE_COMMAND,
        ),
    ):
        result = process_file_workflow(path="song.flac", config=config, cache=cache, db=db, song=song, audio=audio)
    return result, decodes, db


def _parts(result: ProcessFileResult) -> dict[str, Any]:
    assert result.deferred_writes is not None
    return {part.backbone: part for part in result.deferred_writes.backbone_vectors}


@pytest.mark.spec(_SPEC)
@pytest.mark.unit
@pytest.mark.mocked
def test_a_song_that_needs_a_vector_is_decoded_once_for_both_rates() -> None:
    """Without a prefetch the workflow decodes 16 and 32 kHz in one call, not in two."""
    result, decodes, _ = _run(fingerprint=None)
    assert decodes == [[16000, 32000]]
    assert _parts(result)["vibe"].vectors == [_VIBE_COMMAND]


@pytest.mark.spec(_SPEC)
@pytest.mark.unit
@pytest.mark.mocked
def test_a_prefetched_decode_with_both_rates_is_used_without_decoding_or_asking_again() -> None:
    """The worker decided and decoded ahead: the workflow decodes nothing and does not ask the database again."""
    waves = {r: LoadAudioMonoResult(waveform=MagicMock(), sample_rate=r, duration=120.0) for r in (16000, 32000)}
    result, decodes, db = _run(fingerprint="fp", has_vector=True, prefetched=waves)
    assert decodes == []
    assert _parts(result)["vibe"].vectors == [_VIBE_COMMAND]
    db.ml.has_song_vector.assert_not_called()
    assert 32000 not in waves  # the waveform is not kept for the rest of the song


@pytest.mark.spec(_SPEC)
@pytest.mark.unit
@pytest.mark.mocked
def test_a_prefetched_decode_without_32_khz_makes_no_vector_and_decodes_nothing() -> None:
    """The worker found the vector current (or the model not loaded): no 32 kHz decode follows."""
    waves = {16000: LoadAudioMonoResult(waveform=MagicMock(), sample_rate=16000, duration=120.0)}
    result, decodes, _ = _run(fingerprint="fp", has_vector=False, prefetched=waves)
    assert decodes == []
    assert "vibe" not in _parts(result)


@pytest.mark.spec(_SPEC)
@pytest.mark.unit
@pytest.mark.mocked
def test_a_vibe_failure_never_fails_the_analysis() -> None:
    """When the model cannot embed the song its tags are still written, with no vector (and an old one deleted)."""
    result, _, _ = _run(fingerprint=None, vibe_fails=True)
    assert result.tags is not None
    assert "bb1" in _parts(result)
    assert _parts(result)["vibe"].vectors == []


@pytest.mark.spec(_SPEC)
@pytest.mark.unit
@pytest.mark.mocked
def test_a_model_that_moved_to_the_cpu_of_a_gpu_cache_during_the_previous_song_is_skipped_for_this_one() -> None:
    """The decode was started ahead with 32 kHz; the model has moved since: tags are written, no vibe vector is made."""
    waves = {r: LoadAudioMonoResult(waveform=MagicMock(), sample_rate=r, duration=120.0) for r in (16000, 32000)}
    result, _, _ = _run(fingerprint="fp", prefetched=waves, cache_device="gpu", vibe_device="cpu")
    assert "bb1" in _parts(result)
    assert "vibe" not in _parts(result)


@pytest.mark.spec(_SPEC)
@pytest.mark.unit
@pytest.mark.mocked
def test_a_stop_during_the_decode_still_stops_the_song() -> None:
    """A stop request in the decode is not turned into a result: the worker releases the song."""
    with pytest.raises(AudioLoadShutdownError):
        _run(fingerprint=None, shutdown_on_decode=True)


@pytest.mark.spec(_SPEC)
@pytest.mark.unit
@pytest.mark.mocked
def test_a_song_with_a_stored_fingerprint_and_a_current_vector_is_not_decoded_again() -> None:
    """Re-analysis after a tagging-model change keeps the vibe vector: no 32 kHz decode, no vibe part in the write."""
    result, decodes, db = _run(fingerprint="fp", has_vector=True)
    assert decodes == [[16000]]
    assert "vibe" not in _parts(result)
    db.ml.has_song_vector.assert_called_once()
    assert db.ml.has_song_vector.call_args.args[0] == "vibe"
    assert db.ml.has_song_vector.call_args.args[2] == "vibe:t"


@pytest.mark.spec(_SPEC)
@pytest.mark.unit
@pytest.mark.mocked
def test_a_song_with_a_stored_fingerprint_and_no_current_vector_gets_one() -> None:
    """The stored fingerprint alone does not skip the step: a missing or other-model vector is made."""
    result, decodes, _ = _run(fingerprint="fp", has_vector=False)
    assert decodes == [[16000, 32000]]
    assert _parts(result)["vibe"].vectors == [_VIBE_COMMAND]


@pytest.mark.spec(_SPEC)
@pytest.mark.unit
@pytest.mark.mocked
def test_a_song_without_a_stored_fingerprint_is_decoded_even_if_a_vector_exists() -> None:
    """No stored fingerprint means new or changed audio: the old vector is never trusted, a new one replaces it."""
    result, decodes, db = _run(fingerprint=None, has_vector=True)
    assert decodes == [[16000, 32000]]
    assert _parts(result)["vibe"].vectors == [_VIBE_COMMAND]
    db.ml.has_song_vector.assert_not_called()
