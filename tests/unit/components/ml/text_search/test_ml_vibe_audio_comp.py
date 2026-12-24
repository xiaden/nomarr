"""The vibe audio side: windows, pooling, and the model version tag."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import numpy as np
import pytest

from nomarr.components.ml.text_search.ml_vibe_audio_comp import VibeAudioModel, normalise, split_windows, vibe_model_tag
from nomarr.helpers.constants.text_search import VIBE_AUDIO_BATCH, VIBE_SAMPLE_RATE, VIBE_WINDOW_SAMPLES

if TYPE_CHECKING:
    from pathlib import Path

SECOND = VIBE_SAMPLE_RATE


@pytest.mark.spec("20261223-060105-a-song-s-vibe-vector-is-the-normalised-mean-of-its-10-s-windows-normalis")
@pytest.mark.unit
@pytest.mark.parametrize(
    ("seconds", "lengths"),
    [
        (0.0, []),
        (1.5, [1.5]),
        (2.0, [2.0]),
        (10.0, [10.0]),
        (11.9, [10.0]),
        (12.0, [10.0, 2.0]),
        (25.7, [10.0, 10.0, 5.0]),
        (30.0, [10.0, 10.0, 10.0]),
    ],
)
@pytest.mark.proves("a last window shorter than 10 s is kept when it is at least 2 s and is cut to whole seconds")
def test_windows_are_ten_seconds_with_a_last_one_in_whole_seconds(seconds: float, lengths: list[float]) -> None:
    """A last window under 2 s is dropped (unless it is the whole song); a longer one is cut to whole seconds."""
    wave = np.zeros(int(seconds * SECOND), dtype=np.float32)
    assert [w.size / SECOND for w in split_windows(wave)] == lengths


class _FakeSession:
    """Returns, per window, a vector that depends on the window's first sample, and records every call's shape."""

    def __init__(self) -> None:
        self.shapes: list[tuple[int, ...]] = []

    def get_inputs(self) -> list[object]:
        return [type("Input", (), {"name": "audio_32k"})()]

    def run(self, _names: object, feeds: dict[str, np.ndarray]) -> list[np.ndarray]:
        batch = feeds["audio_32k"]
        self.shapes.append(batch.shape)
        out = np.zeros((batch.shape[0], 4), dtype=np.float32)
        out[:, 0] = 1.0
        out[:, 1] = batch[:, 0]
        return [out * 3.0]  # not normalised: the model code must do it


@pytest.mark.spec("20261223-060105-a-song-s-vibe-vector-is-the-normalised-mean-of-its-10-s-windows-normalis")
@pytest.mark.unit
@pytest.mark.proves("Each window vector is normalised, the mean is normalised again, and the result has 512 numbers.")
def test_song_vector_is_the_normalised_mean_of_normalised_window_vectors_in_fixed_shapes() -> None:
    """Window vectors are normalised, averaged, normalised; full windows run in batches of 8, repeats dropped."""
    model = VibeAudioModel("unused.onnx", "vibe:test")
    session = _FakeSession()
    model._session = session  # type: ignore[assignment]
    model._device = "cpu"
    wave = np.zeros(VIBE_WINDOW_SAMPLES * 2 + 5 * SECOND + 1000, dtype=np.float32)
    wave[0] = 1.0  # first window's first sample: its vector is (1, 1, 0, 0) / sqrt(2)
    result = model.embed_song(wave)
    assert result is not None
    vector, windows = result
    assert windows == 3
    assert vector.shape == (4,)
    assert float(np.linalg.norm(vector)) == pytest.approx(1.0, abs=1e-6)
    first = normalise(np.array([1.0, 1.0, 0.0, 0.0]))
    plain = np.array([1.0, 0.0, 0.0, 0.0])
    expected = normalise((first + plain + plain) / 3)
    assert vector == pytest.approx(expected, abs=1e-6)
    # Two full windows padded to a batch of 8, then the 5 s window alone: three distinct run shapes at most.
    assert session.shapes == [(VIBE_AUDIO_BATCH, VIBE_WINDOW_SAMPLES), (1, 5 * SECOND)]


@pytest.mark.spec("20261224-111040-any-change-to-the-vibe-model-gives-it-a-new-version")
@pytest.mark.proves("The version of the vibe model changes whenever any of its files or its configuration changes.")
@pytest.mark.unit
def test_model_tag_changes_with_the_model_config(tmp_path: Path) -> None:
    """The tag that marks a stored vector's model version follows config.json, not the file's path or order."""
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"files": {"a.onnx": "1"}}), encoding="utf-8")
    one, two = tmp_path / "one.json", tmp_path / "two.json"
    one.write_text(json.dumps({"a": 1, "b": 2}), encoding="utf-8")
    two.write_text(json.dumps({"b": 2, "a": 1}), encoding="utf-8")
    assert vibe_model_tag(one, manifest) == vibe_model_tag(two, manifest)
    two.write_text(json.dumps({"a": 1, "b": 3}), encoding="utf-8")
    assert vibe_model_tag(one, manifest) != vibe_model_tag(two, manifest)
    assert vibe_model_tag(one, manifest).startswith("vibe:")
