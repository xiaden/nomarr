"""Shipped (Conv -> MatMul patched) musicnn vs Essentia's original ONNX, on this GPU.

scripts/tools/patch_musicnn_conv.py replaced conv2d_3 with a Gather + MatMul decomposition because cuDNN had
no engine for that Conv on Turing (SM 7.5). The batch benchmark found musicnn flat at ~17 songs/s at every
batch size and out of memory at 256 (a 2.3 GB buffer), the decomposition's window copy. This times both models
on the same real patches and compares the embedding Nomarr stores, so the original can only replace the
patched one if the stored embeddings stay valid.

Writes nothing. Run in the app image with the GPU:
    docker run --rm --device nvidia.com/gpu=all --entrypoint python3 -w /app \
        -v $MUSIC:/music:ro -v $PWD/scripts:/s:ro -v $ORIGINAL_DIR:/orig:ro nomarr-dev:local \
        /s/diagnostics/musicnn_conv_check.py /orig/msd-musicnn-1.onnx
"""

from __future__ import annotations

import glob
import logging
import random
import statistics
import sys
import time

import numpy as np
import onnxruntime as ort

from nomarr.components.ml.audio.ml_audio_comp import load_audio_mono
from nomarr.components.ml.audio.ml_preprocess_comp import compute_log_mel, extract_patches
from nomarr.components.ml.onnx.ml_cache import ONNXModelCache
from nomarr.services.config_svc import ConfigService

logging.basicConfig(level=logging.ERROR)
BATCHES = (8, 32, 128, 256, 512)
PROVIDERS = ["CUDAExecutionProvider", "CPUExecutionProvider"]


def main() -> int:
    original_path = sys.argv[1]
    cache = ONNXModelCache.create(ConfigService().make_processor_config().models_dir, "gpu")
    shipped = cache.backbones["musicnn"]
    params = shipped.preprocess_params
    files = sorted(glob.glob("/music/*/*/*.m4a"))
    random.Random(5).shuffle(files)
    patches = np.concatenate(
        [extract_patches(compute_log_mel(load_audio_mono(f).waveform, params), params.patch_frames, params.patch_hop) for f in files[:8]]
    ).astype(np.float32)
    per_song = patches.shape[0] / 8
    print(f"{patches.shape[0]} patches ({per_song:.0f} per song), input {patches.shape[1:]}; Nomarr reads {shipped.output_node!r}")

    # Only the models asked for (argv[2]: "both", "shipped" or "original"): each CUDA session
    # keeps a memory pool, so testing one per process keeps them from starving each other.
    which = sys.argv[2] if len(sys.argv) > 2 else "both"
    sessions = {}
    if which in ("both", "shipped"):
        sessions["shipped (patched)"] = ort.InferenceSession(shipped._path, providers=PROVIDERS)
    if which in ("both", "original"):
        sessions["original (Essentia)"] = ort.InferenceSession(original_path, providers=PROVIDERS)
    outputs: dict[str, np.ndarray] = {}
    for label, session in sessions.items():
        input_name = session.get_inputs()[0].name
        names = [o.name for o in session.get_outputs()]
        output = shipped.output_node if shipped.output_node in names else names[0]
        print(f"\n{label}: providers {session.get_providers()[:1]}, input {input_name} {session.get_inputs()[0].shape}, output {output}")
        print(f"  {'batch':>5}  {'patches/s (median, min-max)':>30}  {'songs/s':>8}")
        for size in BATCHES:
            def one_pass() -> tuple[float, np.ndarray]:
                start = time.perf_counter()
                parts = [
                    session.run([output], {input_name: patches[i : i + size]})[0]
                    for i in range(0, patches.shape[0], size)
                ]
                return patches.shape[0] / (time.perf_counter() - start), np.concatenate(parts)

            try:
                _, result = one_pass()
                rates = [one_pass()[0] for _ in range(5)]
            except Exception as error:
                print(f"  {size:>5}  failed: {type(error).__name__}: {str(error)[:90]}")
                continue
            outputs.setdefault(label, result)
            median = statistics.median(rates)
            print(f"  {size:>5}  {median:>12.0f} ({min(rates):.0f}-{max(rates):.0f}){'':>8}  {median / per_song:>8.1f}")

    np.save(f"/out/musicnn-{which}.npy", next(iter(outputs.values()))) if which != "both" else None
    if len(outputs) < 2:
        return 0
    a, b = outputs["shipped (patched)"], outputs["original (Essentia)"]
    cos = np.sum(a * b, axis=1) / (np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1) + 1e-12)
    print(
        f"\nembeddings, shipped vs original: max abs diff {np.max(np.abs(a - b)):.2e}"
        f" (values up to {np.max(np.abs(a)):.1f}), cosine min {cos.min():.6f}, mean {cos.mean():.6f}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
