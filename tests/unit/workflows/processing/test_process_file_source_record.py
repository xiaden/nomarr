"""Analysis measures the sound of a file that has no source record, and carries the record out with its results."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import MagicMock, patch

import pytest

from nomarr.components.conversion.format_policy_comp import SourceAudio
from nomarr.components.ml.inference.ml_backbone_embed_comp import BackboneEmbedding, BackboneEmbeddingResult
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dto.ml_dto import LoadAudioMonoResult, ProcessHeadPredictionsResult
from nomarr.helpers.dto.processing_dto import ProcessorConfig
from nomarr.workflows.processing.process_file_wf import process_file_workflow

_MODULE = "nomarr.workflows.processing.process_file_wf"


def _song() -> SongIdentity:
    return SongIdentity(
        library=LibraryIdentity(library_uuid="2621ebfb-71ff-5168-a812-5342ca310e8c", name="music", root_path="/music"),
        normalized_path="song.flac",
    )


def _analyse(*, recorded: tuple[str, str | None] | None, cutoff_hz: int | None = 16000) -> tuple[Any, list[bool]]:
    asked: list[bool] = []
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
    cache = cast(
        "Any",
        SimpleNamespace(
            warm=True,
            device="cpu",
            vibe=None,
            heads={"bb1": [head_model]},
            backbones={"bb1": SimpleNamespace(preprocess_params=SimpleNamespace(sample_rate=16000))},
            pipelines={},
        ),
    )
    db = MagicMock()
    db.ml.model_output_index_map.return_value = {}
    db.library.get_conversion.return_value = recorded
    library_path = MagicMock()
    library_path.is_valid.return_value = True
    library_path.absolute = Path("/music/song.mp3")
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

    def load(_path: object, rates: list[int], *, measure_cutoff: bool = False) -> dict[int, LoadAudioMonoResult]:
        asked.append(measure_cutoff)
        return {
            r: LoadAudioMonoResult(
                waveform=MagicMock(),
                sample_rate=r,
                duration=120.0,
                source_cutoff_measured=measure_cutoff,
                source_cutoff_hz=cutoff_hz if measure_cutoff else None,
            )
            for r in rates
        }

    header = SourceAudio(codec="mp3", bitrate_kbps=128, sample_rate=44100, channels=2)
    with (
        patch(f"{_MODULE}.build_library_path_for_song", return_value=library_path),
        patch(f"{_MODULE}.load_audio_mono_rates", side_effect=load),
        patch(f"{_MODULE}.probe_audio", return_value=header),
        patch(f"{_MODULE}.stored_chromaprint", return_value=None),
        patch(f"{_MODULE}.compute_chromaprint", return_value="fp"),
        patch(f"{_MODULE}.compute_backbone_embeddings", return_value=embed_result),
        patch(f"{_MODULE}.run_heads", return_value=head_result),
        patch(f"{_MODULE}.persist_backbone_vector", return_value=None),
        patch(f"{_MODULE}.load_cutoffs", return_value={}),
        patch(f"{_MODULE}.build_timing_summary", return_value="timing-summary"),
    ):
        result = process_file_workflow(path="song.mp3", config=config, cache=cache, db=db, song=_song())
    return result, asked


@pytest.mark.spec("20261226-024250-analysis-measures-the-sound-of-every-file-that-has-no-source-record")
@pytest.mark.proves("the measurement uses that audio and does not open the file again.")
@pytest.mark.unit
@pytest.mark.mocked
def test_a_song_without_a_source_record_is_measured_in_the_decode_it_already_makes() -> None:
    result, asked = _analyse(recorded=None)

    assert asked == [True]  # one decode, asked to measure
    assert result.deferred_writes is not None
    assert result.deferred_writes.conversion_source == "mp3 128k 44.1kHz, lowpass 16.0kHz"


@pytest.mark.spec("20261226-024250-analysis-measures-the-sound-of-every-file-that-has-no-source-record")
@pytest.mark.proves("Files that are never converted would otherwise never be checked.")
@pytest.mark.unit
@pytest.mark.mocked
@pytest.mark.parametrize("recorded", [("mp3 128k 44.1kHz", "mp3 under 224k"), ("mp3 320k 44.1kHz; dismissed", None)])
def test_a_song_that_has_a_source_record_is_not_measured_again(recorded: tuple[str, str | None]) -> None:
    result, asked = _analyse(recorded=recorded)

    assert asked == [False]
    assert result.deferred_writes is not None
    assert result.deferred_writes.conversion_source is None
