"""Is the GPU log-mel a drop-in for the CPU one? Spectrograms, embeddings and timing. Writes nothing.

Embeddings and calibration of existing libraries were computed from the CPU spectrogram, so the GPU one may
replace it only if the embeddings it leads to differ from the CPU ones by no more than the backbone's own
run-to-run noise on the GPU (the same spectrogram, run twice).

Run in the app image with the GPU and the graph at /app/models/frontend:
    docker run --rm --device nvidia.com/gpu=all --entrypoint python3 -w /app \
        -v $MUSIC:/music:ro -v $PWD/scripts:/s:ro \
        -v $PWD/build_resources/models/frontend:/app/models/frontend:ro nomarr-dev:local \
        /s/diagnostics/gpu_mel_equivalence.py [songs]
"""

from __future__ import annotations

import glob
import logging
import random
import sys
import time

import numpy as np

from nomarr.components.ml.audio.ml_audio_comp import load_audio_mono
from nomarr.components.ml.audio.ml_mel_frontend_comp import gpu_mel_frontend
from nomarr.components.ml.audio.ml_preprocess_comp import compute_log_mel
from nomarr.components.ml.onnx.ml_cache import ONNXModelCache
from nomarr.services.config_svc import ConfigService

logging.basicConfig(level=logging.ERROR)


def main() -> int:
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    models_dir = ConfigService().make_processor_config().models_dir
    cache = ONNXModelCache.create(models_dir, "gpu")
    cache.warm = True
    files = sorted(glob.glob("/music/*/*/*.m4a"))
    random.Random(23).shuffle(files)
    waves = [load_audio_mono(f).waveform for f in files[:n]]

    params = next(iter(cache.backbones.values())).preprocess_params
    frontend = gpu_mel_frontend(models_dir, params)
    assert frontend is not None, "GPU frontend did not load"
    frontend.log_mel(waves[0])  # warm-up

    cpu_ms, gpu_ms, mel_diff, mel_range = [], [], [], []
    cpu_mels, gpu_mels = [], []
    for w in waves:
        t = time.perf_counter()
        a = compute_log_mel(w, params)
        cpu_ms.append((time.perf_counter() - t) * 1000)
        t = time.perf_counter()
        b = frontend.log_mel(w)
        gpu_ms.append((time.perf_counter() - t) * 1000)
        assert a.shape == b.shape, (a.shape, b.shape)
        mel_diff.append(float(np.max(np.abs(a - b))))
        mel_range.append(float(np.max(np.abs(a))))
        cpu_mels.append(a)
        gpu_mels.append(b)
    print(f"{n} songs, spectrogram per song: CPU {np.median(cpu_ms):.1f} ms, GPU {np.median(gpu_ms):.1f} ms (median)")
    print(f"  log-mel max abs diff: worst {max(mel_diff):.2e}, median {np.median(mel_diff):.2e} (values up to {max(mel_range):.2f})")

    # The yardstick: the same backbone on the CPU provider instead of the GPU. Songs analysed
    # on the CPU fallback already sit in the library next to GPU ones, so that gap is tolerated.
    cpu_cache = ONNXModelCache.create(models_dir, "cpu")
    cpu_cache.warm = True
    for name, model in sorted(cache.backbones.items()):
        provider_gap, change, head_shift = [], [], []
        for a, b in zip(cpu_mels[:8], gpu_mels[:8]):
            e1 = model.run(a)
            e_cpu = cpu_cache.backbones[name].run(a)
            e3 = model.run(b)
            scale = float(np.max(np.abs(e1))) + 1e-12
            provider_gap.append(float(np.max(np.abs(e_cpu - e1))) / scale)
            change.append(float(np.max(np.abs(e3 - e1))) / scale)
            for head in cache.heads.get(name, []):  # pooled head scores, in probability units
                p1 = np.asarray(head.run(e1), dtype=np.float64).mean(axis=0)
                p3 = np.asarray(head.run(e3), dtype=np.float64).mean(axis=0)
                head_shift.append(float(np.max(np.abs(p3 - p1))))
        print(
            f"  {name}: embedding change from GPU mel (relative to max |e|) worst {max(change):.2e},"
            f" median {np.median(change):.2e}; same mel on CPU vs GPU provider worst {max(provider_gap):.2e},"
            f" median {np.median(provider_gap):.2e}; pooled head scores move by at most {max(head_shift):.2e}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
