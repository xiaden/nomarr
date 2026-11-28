"""Fused pipeline graph vs the current analysis path: same outputs? faster? Writes nothing.

The current path is what the app runs: GPU log-mel, extract_patches, the backbone session, each head session,
patch_loudness_db. The pipeline must give the same embeddings, loudness and head scores (to float32 rounding),
including for a song long enough to run in several blocks.

Run in the app image with the GPU and the built graphs:
    docker run --rm --device nvidia.com/gpu=all --entrypoint python3 -w /tmp \
        -e PYTHONPATH=/repo:/usr/local/lib/python3/dist-packages \
        -v $MUSIC:/music:ro -v $PWD:/repo:ro \
        -v $PWD/build_resources/models:/app/models:ro nomarr-dev:local \
        /repo/scripts/diagnostics/pipeline_equivalence.py [songs]
"""

from __future__ import annotations

import glob
import logging
import os
import random
import sys
import time

import numpy as np

from nomarr.components.ml.audio.ml_audio_comp import load_audio_mono
from nomarr.components.ml.audio.ml_mel_frontend_comp import gpu_mel_frontend
from nomarr.components.ml.audio.ml_preprocess_comp import extract_patches
from nomarr.components.ml.inference.ml_embedding_stream_comp import patch_loudness_db
from nomarr.components.ml.onnx.ml_cache import ONNXModelCache
from nomarr.components.ml.onnx.ml_pipeline import ONNXPipelineModel
from nomarr.components.ml.onnx.ml_pipeline_manifest import load_pipeline_manifest
from nomarr.services.config_svc import ConfigService

logging.basicConfig(level=logging.ERROR)


def main() -> int:
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    models_dir = ConfigService().make_processor_config().models_dir
    cache = ONNXModelCache.create(models_dir, "gpu")
    cache.warm = True
    files = sorted(glob.glob("/music/*/*/*.m4a"))
    rng = random.Random(31)
    picked = rng.sample(files, n)
    longest = max(rng.sample(files, 400), key=os.path.getsize)  # likely a long track: exercises blocks
    waves = {f: load_audio_mono(f).waveform for f in [*picked, longest]}
    print(f"{n} songs + the largest of 400 sampled files ({waves[longest].size / 16000 / 60:.1f} min)")

    # The current path first, for every backbone and song; then its models are unloaded so the
    # pipeline graphs get the GPU memory (onnxruntime's default arena keeps every peak).
    reference: dict[str, dict[str, tuple[np.ndarray, np.ndarray, dict[str, np.ndarray]]]] = {}
    t_cur: dict[str, list[float]] = {}
    for backbone, model in sorted(cache.backbones.items()):
        heads = {h.meta.model_stem: h for h in cache.heads.get(backbone, [])}
        frontend = gpu_mel_frontend(models_dir, model.preprocess_params)
        assert frontend is not None

        def current(w: np.ndarray) -> tuple[np.ndarray, np.ndarray, dict[str, np.ndarray]]:
            emb = model.run(frontend.log_mel(w))
            return emb, patch_loudness_db(w, backbone, emb.shape[0]), {s: h.run(emb) for s, h in heads.items()}

        current(next(iter(waves.values())))  # warm-up
        reference[backbone], t_cur[backbone] = {}, []
        for f, w in waves.items():
            t = time.perf_counter()
            reference[backbone][f] = current(w)
            t_cur[backbone].append((time.perf_counter() - t) * 1000)
    cache.warm = False

    for backbone in sorted(reference):
        manifest, why = load_pipeline_manifest(models_dir, backbone)
        assert manifest is not None, why
        pipeline = ONNXPipelineModel(manifest)
        pipeline.load("gpu")
        pipeline.run_song(next(iter(waves.values())))  # warm-up
        emb_d, loud_d, head_d, t_pipe = [], [], [], []
        for f, w in waves.items():
            emb, loud, scores = reference[backbone][f]
            t = time.perf_counter()
            out = pipeline.run_song(w)
            t_pipe.append((time.perf_counter() - t) * 1000)
            assert out is not None and out.embeddings.shape == emb.shape, (f, emb.shape)
            emb_d.append(float(np.max(np.abs(out.embeddings - emb)) / (np.max(np.abs(emb)) + 1e-12)))
            loud_d.append(float(np.max(np.abs(out.loudness_db - loud))))
            head_d.append(max(float(np.max(np.abs(out.head_scores[s] - scores[s]))) for s in scores))
            if f == longest:
                blocks = -(-emb.shape[0] // pipeline.block_patches)
                print(f"  {backbone} long track: {emb.shape[0]} patches in {blocks} blocks, emb diff {emb_d[-1]:.2e}")
        pipeline.unload()
        print(
            f"  {backbone}: per song current {np.median(t_cur[backbone]):.1f} ms, pipeline {np.median(t_pipe):.1f} ms"
            f" (median); embedding diff worst {max(emb_d):.2e} (relative), loudness worst {max(loud_d):.2e} dB,"
            f" head scores worst {max(head_d):.2e}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
