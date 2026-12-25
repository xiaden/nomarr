"""The log-mel spectrogram on the GPU, from a graph built by scripts/tools/build_mel_frontend.py.

On the CPU the log-mel took 93 ms of a song's 296 ms of analysis. The graph computes the same chain
as :func:`~nomarr.components.ml.audio.ml_preprocess_comp.compute_log_mel` with the same Essentia
window and filterbank; this runs it on the GPU in blocks of frames (so a long track cannot exhaust
GPU memory) and returns the same ``[frames, n_mels]`` float32 array.

TF32 is turned off for this session: its 10-bit mantissa would move the spectrogram by
about 1e-3 relative, and the stored embeddings and calibration were computed from the
float32 CPU spectrogram. When there is no GPU, no graph file, or the graph fails, callers
use the CPU path; nothing here is required for correctness.
"""

from __future__ import annotations

import functools
import logging
import os
from typing import TYPE_CHECKING

import numpy as np

from nomarr.components.ml.audio.ml_preprocess_comp import mel_frontend_name

if TYPE_CHECKING:
    from nomarr.components.ml.audio.ml_preprocess_comp import BackbonePreprocessParams

logger = logging.getLogger(__name__)

BLOCK_FRAMES = 16384  # ~70 MB of intermediates per block at n_fft 512
FRONTEND_DIR = "frontend"


class MelFrontend:
    """One GPU session computing log-mel frames for one set of spectrogram settings."""

    def __init__(self, path: str, params: BackbonePreprocessParams, *, require_gpu: bool = True) -> None:
        import onnxruntime as ort

        options = ort.SessionOptions()
        options.log_severity_level = 3
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        self._session = ort.InferenceSession(
            path,
            sess_options=options,
            providers=[("CUDAExecutionProvider", {"use_tf32": 0}), "CPUExecutionProvider"],
        )
        # A failing GPU must raise, so that the caller takes the CPU spectrogram and logs it.
        self._session.disable_fallback()
        if require_gpu and "CUDAExecutionProvider" not in self._session.get_providers():
            raise RuntimeError("CUDA is not available for the log-mel graph")
        self._params = params

    def log_mel(self, waveform: np.ndarray) -> np.ndarray:
        """``compute_log_mel(waveform, params)``, computed on the GPU."""
        params = self._params
        audio = np.ascontiguousarray(waveform, dtype=np.float32).reshape(-1)
        if len(audio) < params.n_fft:
            return np.empty((0, params.n_mels), dtype=np.float32)
        frames = (len(audio) - params.n_fft) // params.hop_length + 1
        parts = []
        for start in range(0, frames, BLOCK_FRAMES):
            count = min(BLOCK_FRAMES, frames - start)
            first = start * params.hop_length
            segment = audio[first : first + (count - 1) * params.hop_length + params.n_fft]
            parts.append(self._session.run(["log_mel"], {"waveform": segment})[0])
        return np.concatenate(parts) if len(parts) > 1 else parts[0]


@functools.cache
def gpu_mel_frontend(models_dir: str, params: BackbonePreprocessParams) -> MelFrontend | None:
    """The GPU frontend for *params*, or ``None`` when it can't be used (the CPU path applies)."""
    path = os.path.join(models_dir, FRONTEND_DIR, mel_frontend_name(params))
    if not os.path.exists(path):
        logger.info("[mel] No GPU log-mel graph at %s; using the CPU spectrogram", path)
        return None
    try:
        frontend = MelFrontend(path, params)
    except Exception as error:  # GPU missing or the graph won't load: the CPU path still works
        logger.warning("[mel] GPU log-mel unavailable (%s); using the CPU spectrogram", error)
        return None
    logger.info("[mel] Log-mel spectrogram runs on the GPU (%s)", os.path.basename(path))
    return frontend
