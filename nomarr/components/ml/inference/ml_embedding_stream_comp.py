"""Build and read per-patch embedding streams (ADR-038: the stream is the source of truth).

Embeddings are stored as float16 (the 2026-08-30 storage research chose uniform
FP16 for the stream). Loudness is stored per patch so silence can be decided
later, at segmentation time, instead of being baked into analysis.
"""

from __future__ import annotations

import numpy as np

from nomarr.components.ml.audio.ml_preprocess_comp import get_params
from nomarr.helpers.dataclasses.ml_embedding_stream_dataclass import EmbeddingStream

_LE_FLOAT16 = np.dtype("<f2")
_SILENCE_FLOOR_DB = -120.0


def patch_timing(backbone: str) -> tuple[float, float]:
    """``(patch_seconds, hop_seconds)`` for a backbone's patches."""
    params = get_params(backbone)
    frame_seconds = params.hop_length / params.sample_rate
    return params.patch_frames * frame_seconds, params.patch_hop * frame_seconds


def patch_loudness_db(waveform: np.ndarray, backbone: str, n_patches: int) -> np.ndarray:
    """RMS level in dBFS of the audio under each of the backbone's ``n_patches`` patches.

    Patch ``i`` starts at mel frame ``i * patch_hop`` and spans ``patch_frames``
    frames of ``hop_length`` samples, matching ``extract_patches``. Silence
    reads as the floor (-120 dBFS).
    """
    params = get_params(backbone)
    samples = np.asarray(waveform, dtype=np.float32).reshape(-1)
    span = params.patch_frames * params.hop_length
    levels = np.full(n_patches, _SILENCE_FLOOR_DB, dtype=np.float32)
    for index in range(n_patches):
        start = index * params.patch_hop * params.hop_length
        window = samples[start : start + span]
        if window.size:
            rms = float(np.sqrt(np.mean(np.square(window, dtype=np.float64))))
            levels[index] = max(_SILENCE_FLOOR_DB, 20.0 * np.log10(rms)) if rms > 0 else _SILENCE_FLOOR_DB
    return levels


def build_embedding_stream(
    backbone: str, embeddings_2d: np.ndarray, waveform: np.ndarray, loudness_db: np.ndarray | None = None
) -> EmbeddingStream:
    """Encode one backbone's per-patch embeddings, with per-patch loudness, for storage.

    ``loudness_db`` is used when already computed (a fused pipeline graph outputs it, equal to
    :func:`patch_loudness_db` to float32 rounding); otherwise it is computed from the waveform.
    """
    matrix = np.asarray(embeddings_2d, dtype=np.float32)
    if matrix.ndim != 2 or matrix.shape[0] < 1:
        msg = f"embeddings must be [n_patches, embed_dim], got {matrix.shape}"
        raise ValueError(msg)
    n_patches, embed_dim = matrix.shape
    patch_seconds, hop_seconds = patch_timing(backbone)
    return EmbeddingStream(
        backbone=backbone,
        n_patches=int(n_patches),
        embed_dim=int(embed_dim),
        patch_seconds=float(patch_seconds),
        hop_seconds=float(hop_seconds),
        embeddings=np.ascontiguousarray(matrix, dtype=_LE_FLOAT16).tobytes(),
        loudness_db=(loudness_db if loudness_db is not None else patch_loudness_db(waveform, backbone, int(n_patches)))
        .astype(_LE_FLOAT16)
        .tobytes(),
    )


def stream_embeddings(stream: EmbeddingStream) -> np.ndarray:
    """The stream's embeddings as float32 ``[n_patches, embed_dim]``."""
    return (
        np.frombuffer(stream.embeddings, dtype=_LE_FLOAT16)
        .reshape(stream.n_patches, stream.embed_dim)
        .astype(np.float32)
    )


def stream_loudness_db(stream: EmbeddingStream) -> np.ndarray:
    """The stream's per-patch loudness in dBFS as float32 ``[n_patches]``."""
    return np.frombuffer(stream.loudness_db, dtype=_LE_FLOAT16).astype(np.float32)
