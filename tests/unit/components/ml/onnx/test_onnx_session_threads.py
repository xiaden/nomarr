"""How many intra-op threads each ONNX session gets: the backfill's vibe session 1, every other session 2."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from nomarr.components.ml.onnx import ml_session_comp
from nomarr.components.ml.onnx.ml_base import BaseONNXModel
from nomarr.components.ml.text_search.ml_vibe_audio_comp import VibeAudioModel
from nomarr.helpers.constants.text_search import VIBE_BACKFILL_ONNX_THREADS

SPEC = "20261223-060106-a-background-backfill-makes-the-vibe-vector-of-every-song-that-lacks-a-c"
TINY_MODEL = str(Path(__file__).parents[5] / "nomarr/components/ml/resources/ml_cuda_warmup.onnx")


class _Other(BaseONNXModel):
    def _run(self, inputs: Any) -> Any:
        return inputs


def _threads_of_session_made_by(model: Any) -> int:
    """Load *model* on CPU with the session class replaced by a recorder and return the intra-op threads asked for."""
    with patch.object(ml_session_comp, "_ort") as ort:
        ort.SessionOptions = MagicMock(side_effect=lambda: MagicMock())
        ort.InferenceSession = MagicMock()
        ort.InferenceSession.return_value.get_providers.return_value = ["CPUExecutionProvider"]
        model.load("cpu")
        return int(ort.InferenceSession.call_args.kwargs["sess_options"].intra_op_num_threads)


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_the_backfills_vibe_session_gets_one_thread() -> None:
    assert VIBE_BACKFILL_ONNX_THREADS == 1
    assert _threads_of_session_made_by(VibeAudioModel(TINY_MODEL, "vibe:t", VIBE_BACKFILL_ONNX_THREADS)) == 1


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_a_workers_vibe_session_keeps_two_threads() -> None:
    assert _threads_of_session_made_by(VibeAudioModel(TINY_MODEL, "vibe:t")) == 2


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_any_other_models_session_keeps_two_threads() -> None:
    other: Any = _Other(TINY_MODEL)
    assert _threads_of_session_made_by(other) == 2
