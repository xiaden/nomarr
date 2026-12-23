"""The vibe audio side: windows, pooling, and the model version tag."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import numpy as np
import pytest

from nomarr.components.ml.text_search import ml_vibe_audio_comp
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


@pytest.mark.spec("20261223-060105-a-song-s-vibe-vector-is-the-normalised-mean-of-its-10-s-windows-normalis")
@pytest.mark.unit
def test_a_song_with_no_audio_has_no_vector() -> None:
    """No samples, no vector (the caller then skips the song)."""
    model = VibeAudioModel("unused.onnx", "vibe:test")
    assert model.embed_song(np.zeros(0, dtype=np.float32)) is None


@pytest.mark.spec("20261223-060105-a-song-s-vibe-vector-is-the-normalised-mean-of-its-10-s-windows-normalis")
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


@pytest.mark.spec("20261223-060105-a-song-s-vibe-vector-is-the-normalised-mean-of-its-10-s-windows-normalis")
@pytest.mark.unit
def test_model_tag_follows_the_graph_build_and_the_vector_version(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A fetched-only model and a built one have different tags, and so does a new way of making vectors."""
    config = tmp_path / "config.json"
    config.write_text("{}", encoding="utf-8")
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"files": {"a.onnx": "1"}}), encoding="utf-8")
    fetched = vibe_model_tag(config, manifest)
    manifest.write_text(
        json.dumps({"files": {"a.onnx": "1"}, "audio_graph": {"rewrite": "stft-as-conv", "version": 1}}),
        encoding="utf-8",
    )
    built = vibe_model_tag(config, manifest)
    assert built != fetched
    monkeypatch.setattr(ml_vibe_audio_comp, "VIBE_VECTOR_VERSION", 2)
    assert vibe_model_tag(config, manifest) != built


@pytest.mark.spec("20261223-060106-a-background-backfill-makes-the-vibe-vector-of-every-song-that-lacks-a-c")
@pytest.mark.unit
def test_the_vibe_session_picks_its_convolutions_by_heuristic_and_keeps_its_thread_option() -> None:
    """A cuDNN algorithm search costs 3 s on the first batch, the heuristic 0.33 s; the override must not drop it."""
    options = VibeAudioModel("x.onnx", "vibe:t", intra_op_threads=3)._session_options()
    assert options["cuda_options"] == {"cudnn_conv_algo_search": "HEURISTIC"}
    assert options["intra_op_threads"] == 3
