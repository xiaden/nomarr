"""Per-patch deltas between FP16 and float32 backbones: bounded, or growing somewhere? Writes nothing.

For every patch of a sample of songs, compares the FP16 (+ channels-last) backbone with the float32
one (TF32 off) on the same patches: embedding relative L2 and cosine distance, and the largest
head-score change. TF32-vs-float32 is reported the same way as the yardstick (the stored library was
computed with TF32). Deltas are broken down by patch loudness, position in the song and song length,
and the worst patches are listed, to see whether FP16's error stays bounded or grows somewhere.

Run in the app image with the GPU (needs `onnx` on PYTHONPATH for the musicnn rewrite):
    docker run --rm --device nvidia.com/gpu=all --entrypoint python3 -w /tmp \
        -e PYTHONPATH=/repo:/usr/local/lib/python3/dist-packages:/onnxpkg -v $ONNX:/onnxpkg:ro \
        -v $MUSIC:/music:ro -v $PWD:/repo:ro -v $PWD/build_resources/models:/app/models:ro \
        nomarr-dev:local /repo/scripts/diagnostics/fp16_patch_deltas.py [songs]
"""

from __future__ import annotations

import gc
import glob
import logging
import os
import random
import sys

import numpy as np
import onnx
import onnxruntime as ort
from onnxruntime.transformers.float16 import convert_float_to_float16

sys.path.insert(0, "/repo/scripts/tools")
from onnx_rewrites import rewrite_time_convs  # noqa: E402

from nomarr.components.ml.audio.ml_audio_comp import load_audio_mono  # noqa: E402
from nomarr.components.ml.audio.ml_preprocess_comp import compute_log_mel, extract_patches, get_params  # noqa: E402
from nomarr.components.ml.inference.ml_embedding_stream_comp import patch_loudness_db  # noqa: E402
from nomarr.components.ml.onnx.ml_session_comp import _BACKBONE_BATCH_SIZE  # noqa: E402

logging.basicConfig(level=logging.ERROR)
PCT = (50, 90, 99, 99.9, 100)


def session(model: onnx.ModelProto | str, cuda: dict[str, object]) -> ort.InferenceSession:
    options = ort.SessionOptions()
    options.log_severity_level = 3
    data = model if isinstance(model, str) else model.SerializeToString()
    return ort.InferenceSession(data, sess_options=options, providers=[("CUDAExecutionProvider", cuda)])


def embed(s: ort.InferenceSession, patches: np.ndarray) -> np.ndarray:
    b = _BACKBONE_BATCH_SIZE
    return np.concatenate([s.run(["embeddings"], {"melspectrogram": patches[i : i + b]})[0] for i in range(0, len(patches), b)])


def deltas(ref: np.ndarray, other: np.ndarray, heads: list[ort.InferenceSession]) -> dict[str, np.ndarray]:
    diff = other.astype(np.float64) - ref
    norm = np.linalg.norm(ref, axis=1) + 1e-12
    cos = np.sum(ref * other, axis=1) / (norm * (np.linalg.norm(other, axis=1) + 1e-12))
    head = np.zeros(len(ref))
    for h in heads:
        a = h.run(None, {"embeddings": ref.astype(np.float32)})[0]
        c = h.run(None, {"embeddings": other.astype(np.float32)})[0]
        head = np.maximum(head, np.max(np.abs(c - a), axis=1))
    return {"rel_l2": np.linalg.norm(diff, axis=1) / norm, "cos_dist": 1.0 - cos, "head": head}


def pct(values: np.ndarray) -> str:
    return "  ".join(f"p{p}={np.percentile(values, p):.2e}" for p in PCT)


def main() -> int:
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 60
    files = sorted(glob.glob("/music/*/*/*.m4a"))
    rng = random.Random(71)
    picked = rng.sample(files, n) + [max(rng.sample(files, 400), key=os.path.getsize)]
    waves = [load_audio_mono(f).waveform for f in picked]
    # One backbone per process keeps GPU memory free: argv[2] = "effnet" or "musicnn" (default both).
    backbones = [sys.argv[2]] if len(sys.argv) > 2 else ["effnet", "musicnn"]
    for backbone in backbones:
        params = get_params(backbone)
        (path,) = glob.glob(f"/app/models/{backbone}/embeddings/*.onnx")
        base, _ = rewrite_time_convs(onnx.load(path))
        half = convert_float_to_float16(onnx.load_from_string(base.SerializeToString()), keep_io_types=True)
        variants = {"f32": (base, {"use_tf32": 0}), "fp16": (half, {"prefer_nhwc": 1}), "tf32": (base, {})}
        heads = [session(h, {"use_tf32": 0}) for h in sorted(glob.glob(f"/app/models/{backbone}/heads/*/*.onnx"))]
        all_patches = [
            extract_patches(compute_log_mel(w, params), params.patch_frames, params.patch_hop).astype(np.float32)
            for w in waves
        ]
        keep = [i for i, pt in enumerate(all_patches) if len(pt)]
        # One variant's session at a time: each reserves a large cuDNN workspace on its first call.
        embeddings: dict[str, list[np.ndarray]] = {}
        for label, (model, cuda) in variants.items():
            s = session(model, cuda)
            embeddings[label] = [embed(s, all_patches[i]) for i in keep]
            del s
            gc.collect()
        rows: dict[str, dict[str, list[np.ndarray]]] = {"fp16": {}, "tf32": {}}
        loud, pos, length = [], [], []
        for j, i in enumerate(keep):
            ref = embeddings["f32"][j]
            for label in ("fp16", "tf32"):
                for k, v in deltas(ref, embeddings[label][j], heads).items():
                    rows[label].setdefault(k, []).append(v)
            n_p = len(all_patches[i])
            loud.append(patch_loudness_db(waves[i], backbone, n_p))
            pos.append(np.linspace(0, 1, n_p))
            length.append(np.full(n_p, len(waves[i]) / params.sample_rate / 60))
        data = {lab: {k: np.concatenate(v) for k, v in d.items()} for lab, d in rows.items()}
        loud_a, pos_a, len_a = np.concatenate(loud), np.concatenate(pos), np.concatenate(length)
        print(f"\n== {backbone}: {len(loud_a)} patches from {len(waves)} songs (FP16 vs float32; TF32 vs float32 as yardstick)")
        for k in ("rel_l2", "cos_dist", "head"):
            print(f"  {k:8s} fp16 {pct(data['fp16'][k])}")
            print(f"  {'':8s} tf32 {pct(data['tf32'][k])}")
        print("  fp16 rel_l2 by patch loudness (dBFS): ", end="")
        for lo, hi in ((-200, -60), (-60, -40), (-40, -25), (-25, -15), (-15, 1)):
            sel = (loud_a >= lo) & (loud_a < hi)
            if sel.any():
                print(f"[{lo},{hi}) n={sel.sum()} p99={np.percentile(data['fp16']['rel_l2'][sel], 99):.1e} max={data['fp16']['rel_l2'][sel].max():.1e}; ", end="")
        print("\n  fp16 rel_l2 by position in song: ", end="")
        for lo, hi in ((0, 0.1), (0.1, 0.9), (0.9, 1.01)):
            sel = (pos_a >= lo) & (pos_a < hi)
            print(f"[{lo},{hi}) p99={np.percentile(data['fp16']['rel_l2'][sel], 99):.1e} max={data['fp16']['rel_l2'][sel].max():.1e}; ", end="")
        print("\n  fp16 rel_l2 by song length (min): ", end="")
        for lo, hi in ((0, 3), (3, 5), (5, 8), (8, 1e9)):
            sel = (len_a >= lo) & (len_a < hi)
            if sel.any():
                print(f"[{lo},{hi}) n={sel.sum()} p99={np.percentile(data['fp16']['rel_l2'][sel], 99):.1e}; ", end="")
        worst = np.argsort(data["fp16"]["rel_l2"])[-5:][::-1]
        print("\n  worst fp16 patches: " + "; ".join(
            f"rel_l2 {data['fp16']['rel_l2'][i]:.1e} head {data['fp16']['head'][i]:.1e} loud {loud_a[i]:.0f} dB pos {pos_a[i]:.2f}"
            for i in worst))
        ratio = data["fp16"]["rel_l2"] / (data["tf32"]["rel_l2"] + 1e-12)
        print(f"  fp16/tf32 per-patch ratio: median {np.median(ratio):.1f}x, p99 {np.percentile(ratio, 99):.1f}x")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
