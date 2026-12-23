"""Backbone embedding computation with parallel/sequential dispatch.

Runs ONNX backbone inference across all backbones, parallelising when 2+
backbones are present (ONNX C++ kernels release the GIL).
"""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import numpy as np

from nomarr.components.ml.audio.ml_mel_frontend_comp import gpu_mel_frontend
from nomarr.components.ml.audio.ml_preprocess_comp import compute_log_mel
from nomarr.components.ml.onnx.ml_backbone import mel_key
from nomarr.helpers.exceptions import AudioTooShortError
from nomarr.helpers.time_helper import internal_ms

if TYPE_CHECKING:
    from nomarr.components.ml.audio.ml_preprocess_comp import BackbonePreprocessParams
    from nomarr.components.ml.onnx.ml_cache import ONNXModelCache
    from nomarr.components.ml.onnx.ml_head import ONNXHeadModel

logger = logging.getLogger(__name__)

_PARALLEL_THRESHOLD = 2  # Use ThreadPoolExecutor when at least this many backbones

# One long-lived pool. ONNX Runtime's CUDA provider keeps a per-thread context
# (cuBLAS/cuDNN handles and workspace) for every thread that calls a session;
# a fresh pool per song leaked one context per backbone thread per song
# (~1.2 GB of VRAM per song) until the GPU ran out.
_BACKBONE_POOL = ThreadPoolExecutor(max_workers=4, thread_name_prefix="backbone")


def shutdown_backbone_pool() -> None:
    """Shut down the backbone thread pool (worker cleanup; safe to call twice)."""
    _BACKBONE_POOL.shutdown(wait=True, cancel_futures=True)


@dataclass
class BackboneEmbedding:
    """Embeddings produced by one backbone model."""

    backbone: str
    heads: list[ONNXHeadModel]
    embeddings: np.ndarray


@dataclass
class BackboneEmbeddingResult:
    """Aggregated output from compute_backbone_embeddings."""

    embeddings: list[BackboneEmbedding] = field(default_factory=list)
    """Successfully computed embeddings, one entry per backbone."""

    errors: dict[str, str] = field(default_factory=dict)
    """Backbones that failed; value is the error message."""

    too_short: dict[str, str] = field(default_factory=dict)
    """Backbones the audio is too short for; value is the reason. Not a failure: a retry changes nothing."""

    timings: dict[str, float] = field(default_factory=dict)
    """Timing entries: ``emb_wall`` (parallel only) and ``emb_<backbone>`` per backbone."""


def _log_mel(cache: ONNXModelCache, wave: np.ndarray, params: BackbonePreprocessParams) -> np.ndarray:
    """The spectrogram on the GPU when its graph is available there, else on the CPU.

    The GPU graph matches the CPU path to float32 rounding; the embeddings it leads to
    differ from the CPU spectrogram's by less than running the same backbone on the CPU
    instead of the GPU does (scripts/diagnostics/gpu_mel_equivalence.py, 2026-11-27).
    """
    frontend = gpu_mel_frontend(cache.models_dir, params) if cache.device == "gpu" else None
    if frontend is not None:
        try:
            return frontend.log_mel(wave)
        except Exception:  # e.g. GPU memory taken by another process: the CPU path still works
            logger.warning("[embeddings] GPU log-mel failed; using the CPU spectrogram", exc_info=True)
    return compute_log_mel(wave, params)


def compute_backbone_embeddings(
    cache: ONNXModelCache,
    heads_by_backbone: dict[str, list[ONNXHeadModel]],
    waveform: np.ndarray,
) -> BackboneEmbeddingResult:
    """Compute embeddings for all backbones, parallelising when 2+ are present.

    Audio array is read-only numpy — safe to share across threads without copying.
    ONNX C++ kernels release the GIL, so ThreadPoolExecutor gives real parallelism.

    Args:
        cache: Warmed ONNXModelCache with loaded backbone sessions.
        heads_by_backbone: Mapping of backbone name to its head models.
        waveform: Mono float32 waveform array shared across all backbones.

    Returns:
        BackboneEmbeddingResult with embeddings, per-backbone errors, and timings.

    """
    wave_f32 = waveform.astype(np.float32)
    backbone_items = list(heads_by_backbone.items())
    result = BackboneEmbeddingResult()

    # Backbones that share mel settings (effnet and musicnn differ only in patch
    # size) share one spectrogram per song instead of each computing it.
    t_mel = internal_ms()
    mels: dict[tuple[object, ...], np.ndarray] = {}
    inputs: dict[str, np.ndarray] = {}
    for backbone, _ in backbone_items:
        model = cache.backbones.get(backbone)
        if model is None:
            continue
        key = mel_key(model.preprocess_params)
        if key not in mels:
            try:
                mels[key] = _log_mel(cache, wave_f32, model.preprocess_params)
            except (RuntimeError, ValueError) as e:
                # The backbone then runs from the waveform and reports its own error.
                logger.warning("[embeddings] Shared spectrogram failed for %s: %s", backbone, e)
                continue
        inputs[backbone] = mels[key]
    result.timings["mel"] = internal_ms().value - t_mel.value

    def _run_one(backbone: str, backbone_heads: list[ONNXHeadModel]) -> BackboneEmbedding:
        t0 = internal_ms()
        model = cache.backbones[backbone]
        embeddings_2d = model.run(inputs.get(backbone, wave_f32))
        result.timings[f"emb_{backbone}"] = internal_ms().value - t0.value
        return BackboneEmbedding(backbone=backbone, heads=backbone_heads, embeddings=embeddings_2d)

    if len(backbone_items) >= _PARALLEL_THRESHOLD:
        t_wall = internal_ms()
        logger.debug(
            "[embeddings] Computing %d backbones in parallel (ThreadPoolExecutor)",
            len(backbone_items),
        )
        future_to_backbone = {_BACKBONE_POOL.submit(_run_one, bb, heads): bb for bb, heads in backbone_items}
        for future in as_completed(future_to_backbone):
            bb = future_to_backbone[future]
            try:
                result.embeddings.append(future.result())
            except AudioTooShortError as e:
                result.too_short[bb] = str(e)
            except (RuntimeError, ValueError, KeyError) as e:
                logger.warning("[embeddings] Backbone %s failed: %s", bb, e)
                result.errors[bb] = str(e)
        wall_ms = internal_ms().value - t_wall.value
        sequential_ms = sum(v for k, v in result.timings.items() if k.startswith("emb_"))
        result.timings["emb_wall"] = wall_ms
        logger.debug(
            "[embeddings] Parallel done: wall=%dms, sum=%dms, speedup=%.2fx",
            wall_ms,
            sequential_ms,
            sequential_ms / max(wall_ms, 1),
        )
    else:
        for backbone, backbone_heads in backbone_items:
            try:
                result.embeddings.append(_run_one(backbone, backbone_heads))
            except AudioTooShortError as e:
                result.too_short[backbone] = str(e)
            except (RuntimeError, ValueError, KeyError) as e:
                logger.warning("[embeddings] Backbone %s failed: %s", backbone, e)
                result.errors[backbone] = str(e)

    return result
