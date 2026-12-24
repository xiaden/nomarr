"""The vibe model's audio side: a song's waveform in, one 512-number vector out.

The graph (``vibe/audio_encoder.onnx``, EfficientAT mn20) takes 32 kHz mono audio and computes the
mel spectrogram itself, so what goes in is the decoded waveform. A song is cut into non-overlapping
10 s windows, every window is embedded, and the window vectors are averaged and normalised, as the
model was trained.

Two choices keep the shared GPU steady (the CUDA provider caches workspace per input shape):
full windows always run in a batch of ``VIBE_AUDIO_BATCH`` (a short final batch repeats its last
row, the repeats are dropped), and the last window, when it is shorter than 10 s but at least
2 s, is cut down to whole seconds, so there are eight window shapes in all, not one per song.
"""

from __future__ import annotations

import hashlib
import json
from typing import TYPE_CHECKING, Any, ClassVar, cast

import numpy as np

from nomarr.components.ml.onnx.ml_base import BaseONNXModel
from nomarr.helpers.constants.resource_limits import ONNX_INTRA_OP_THREADS, VIBE_GPU_MB
from nomarr.helpers.constants.text_search import (
    VIBE_AUDIO_BATCH,
    VIBE_MIN_LAST_WINDOW_SAMPLES,
    VIBE_SAMPLE_RATE,
    VIBE_VECTOR_VERSION,
    VIBE_WINDOW_SAMPLES,
)

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path


def vibe_model_tag(config_path: Path, manifest_path: Path) -> str:
    """Names the model version a stored vector belongs to: a hash of ``config.json``, the manifest and ``VIBE_VECTOR_VERSION``.

    The manifest lists the SHA-256 of every model file as downloaded (the fetch script writes it after
    checking them), so replacing the audio or text graph changes the tag even when ``config.json`` stays
    the same. The graph build adds an ``audio_graph`` entry to the manifest, so it is part of the tag too.
    A model that was fetched but never built has no such entry: it still gives the same vectors (to
    float rounding), only slower on a GPU, so it stays usable, but its tag differs from the built one's.

    Raises:
        OSError: A file cannot be read.
        ValueError: A file is not valid JSON, or the manifest does not list its files.
    """
    config = json.loads(config_path.read_text(encoding="utf-8"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(manifest, dict) or not isinstance(manifest.get("files"), dict) or not manifest["files"]:
        msg = f"{manifest_path} does not list the model's files"
        raise ValueError(msg)
    canonical = json.dumps(
        {"config": config, "manifest": manifest, "vector_version": VIBE_VECTOR_VERSION}, sort_keys=True
    )
    return "vibe:" + hashlib.md5(canonical.encode(), usedforsecurity=False).hexdigest()[:12]


def split_windows(waveform: np.ndarray) -> list[np.ndarray]:
    """The song's windows: full 10 s ones, then a shorter last one (whole seconds) if it is at least 2 s.

    A song shorter than 2 s gives its whole self as one window, so it still gets a vector;
    a waveform with no samples gives none.
    """
    total = int(waveform.size)
    windows = [
        waveform[start : start + VIBE_WINDOW_SAMPLES]
        for start in range(0, total - VIBE_WINDOW_SAMPLES + 1, VIBE_WINDOW_SAMPLES)
    ]
    rest = total - len(windows) * VIBE_WINDOW_SAMPLES
    if rest >= VIBE_MIN_LAST_WINDOW_SAMPLES:
        whole = rest - rest % VIBE_SAMPLE_RATE
        start = len(windows) * VIBE_WINDOW_SAMPLES
        windows.append(waveform[start : start + whole])
    elif not windows and rest > 0:
        windows.append(waveform)
    return windows


def normalise(vectors: np.ndarray) -> np.ndarray:
    """Scale each row to length 1."""
    vectors = np.asarray(vectors, dtype=np.float32)
    return cast("np.ndarray", vectors / np.maximum(np.linalg.norm(vectors, axis=-1, keepdims=True), 1e-12))


class VibeAudioModel(BaseONNXModel):
    """The audio graph, with the same GPU admission and out-of-memory recovery as every other model."""

    # Pick the convolution algorithm by heuristic: the first batch takes 0.33 s, a search takes 3 s.
    cuda_options: ClassVar[Mapping[str, object]] = {"cudnn_conv_algo_search": "HEURISTIC"}

    def __init__(self, path: str, tag: str, intra_op_threads: int = ONNX_INTRA_OP_THREADS) -> None:
        super().__init__(path)
        self.tag = tag
        """The model version its vectors belong to (``vibe_model_tag``)."""
        self._intra_op_threads = intra_op_threads

    def _session_options(self) -> dict[str, Any]:
        return {**super()._session_options(), "intra_op_threads": self._intra_op_threads}

    def _start_limit_mb(self) -> int:
        return VIBE_GPU_MB

    def _full_block(self) -> np.ndarray:
        return np.zeros((VIBE_AUDIO_BATCH, VIBE_WINDOW_SAMPLES), dtype=np.float32)

    def _run(self, inputs: np.ndarray) -> np.ndarray:
        if self._session is None:
            msg = "VibeAudioModel is not loaded: call load() first"
            raise RuntimeError(msg)
        name = self._session.get_inputs()[0].name
        return cast("np.ndarray", self._session.run(None, {name: np.ascontiguousarray(inputs, dtype=np.float32)})[0])

    def embed_song(self, waveform: np.ndarray) -> tuple[np.ndarray, int] | None:
        """The song's 512-number vector and its window count, or ``None`` when there is no audio."""
        windows = split_windows(np.asarray(waveform, dtype=np.float32).reshape(-1))
        if not windows:
            return None
        full = [w for w in windows if w.size == VIBE_WINDOW_SAMPLES]
        parts: list[np.ndarray] = []
        for first in range(0, len(full), VIBE_AUDIO_BATCH):
            batch = np.stack(full[first : first + VIBE_AUDIO_BATCH])
            real = batch.shape[0]
            if real < VIBE_AUDIO_BATCH:
                batch = np.concatenate([batch, np.repeat(batch[-1:], VIBE_AUDIO_BATCH - real, axis=0)])
            parts.append(np.asarray(self.run(batch), dtype=np.float32)[:real])
        parts.extend(np.asarray(self.run(w[None]), dtype=np.float32) for w in windows if w.size != VIBE_WINDOW_SAMPLES)
        mean = normalise(np.concatenate(parts)).mean(axis=0)
        return normalise(mean), len(windows)
