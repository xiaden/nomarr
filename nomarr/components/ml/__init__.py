"""ML components — audio loading, ONNX inference, calibration, and vectors.

Top-level ML package re-exports the most commonly-used symbols from sub-packages:
audio loading, minmax calibration and VRAM coordination.
"""

from .audio.ml_audio_comp import (
    AudioLoadCrashError,
    AudioLoadShutdownError,
    load_audio_mono,
    set_stop_event,
)
from .calibration.ml_calibration_comp import apply_minmax_calibration
from .onnx.ml_discovery_comp import compute_model_suite_hash
from .resources.ml_vram_oom_helper_comp import (
    parse_oom_requested_bytes,
    update_model_vram_from_oom,
)

__all__ = [
    "AudioLoadCrashError",
    "AudioLoadShutdownError",
    "apply_minmax_calibration",
    "compute_model_suite_hash",
    "load_audio_mono",
    "parse_oom_requested_bytes",
    "set_stop_event",
    "update_model_vram_from_oom",
]
