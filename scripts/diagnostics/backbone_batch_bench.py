"""Backbone throughput by batch size: would one worker with a bigger pipe match several?

Workers run each backbone 32 patches per call (ml_session_comp._BACKBONE_BATCH_SIZE). This times the
same real patches through the same ONNX sessions at several batch sizes, to see whether one worker
with larger batches matches several workers. Batching across songs is the same as a larger batch
here: patches are independent.

Writes nothing. Run in the app image with the GPU and a music folder at /music:
    docker run --rm --device nvidia.com/gpu=all --entrypoint python3 -w /app \
        -v $MUSIC:/music:ro -v $PWD/scripts:/s:ro nomarr-dev:local \
        /s/diagnostics/backbone_batch_bench.py [--device gpu] [--songs 8] [--repeats 5]
Other GPU users (Ollama, benchmarks) share the card: compare the spread, not one number.
"""

from __future__ import annotations

import argparse
import glob
import logging
import random
import statistics
import time

import numpy as np

from nomarr.components.ml.audio.ml_audio_comp import load_audio_mono
from nomarr.components.ml.audio.ml_preprocess_comp import compute_log_mel, extract_patches
from nomarr.components.ml.onnx.ml_cache import ONNXModelCache
from nomarr.services.config_svc import ConfigService

logging.basicConfig(level=logging.ERROR)
BATCHES = (8, 32, 64, 128, 256, 512)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--device", default="gpu", choices=("gpu", "cpu"))
    parser.add_argument("--songs", type=int, default=8)
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--batches", default=",".join(map(str, BATCHES)))
    args = parser.parse_args()
    batches = [int(b) for b in args.batches.split(",")]

    files = sorted(glob.glob("/music/*/*/*.m4a"))
    random.Random(5).shuffle(files)
    waves = [load_audio_mono(f).waveform for f in files[: args.songs]]

    cache = ONNXModelCache.create(ConfigService().make_processor_config().models_dir, args.device)
    cache.warm = True
    for name, model in sorted(cache.backbones.items()):
        params = model.preprocess_params
        per_song = [extract_patches(compute_log_mel(w, params), params.patch_frames, params.patch_hop) for w in waves]
        patches = np.concatenate(per_song).astype(np.float32)
        model.run(compute_log_mel(waves[0], params))  # loads the session
        session = model._session
        assert session is not None
        print(f"\n{name}: {patches.shape[0]} patches from {len(waves)} songs ({patches.shape[0] / len(waves):.0f} per song)")
        print(f"  {'batch':>5}  {'patches/s (median, min-max over runs)':>40}  {'songs/s':>8}")
        for size in batches:
            def one_pass() -> float:
                start = time.perf_counter()
                for i in range(0, patches.shape[0], size):
                    session.run([model.output_node], {model.input_node: patches[i : i + size]})
                return patches.shape[0] / (time.perf_counter() - start)

            try:
                one_pass()  # warm-up: lets the provider pick kernels for this shape
                rates = [one_pass() for _ in range(args.repeats)]
            except Exception as error:  # e.g. out of GPU memory at a large batch
                print(f"  {size:>5}  failed: {type(error).__name__}: {str(error)[:80]}")
                continue
            median = statistics.median(rates)
            print(
                f"  {size:>5}  {median:>14.0f} ({min(rates):.0f}-{max(rates):.0f}){'':>14}"
                f"  {median / (patches.shape[0] / len(waves)):>8.1f}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
