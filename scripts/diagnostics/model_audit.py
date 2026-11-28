"""Audit the shipped backbones: what operations they run, what onnxruntime makes of them, and
which CUDA execution settings run them fastest. Writes nothing (except /tmp copies).

Checks that the models run optimal operations and that nothing in them can be simplified.

For each backbone:
- op counts in the file, and after onnxruntime's full graph optimisation (what it fused);
- layout churn: Transpose/Reshape nodes left after optimisation;
- steady-state time per 32-patch call (Nomarr's _BACKBONE_BATCH_SIZE) under CUDA settings:
  default, prefer_nhwc, cudnn_conv_algo_search HEURISTIC/EXHAUSTIVE, max workspace off.

Run in the app image with the GPU:
    docker run --rm --device nvidia.com/gpu=all --entrypoint python3 -w /tmp \
        -e PYTHONPATH=/repo:/usr/local/lib/python3/dist-packages \
        -v $PWD:/repo:ro -v $PWD/build_resources/models:/app/models:ro nomarr-dev:local \
        /repo/scripts/diagnostics/model_audit.py
"""

from __future__ import annotations

import collections
import glob
import logging
import statistics
import time

import numpy as np
import onnxruntime as ort

from nomarr.components.ml.audio.ml_preprocess_comp import get_params
from nomarr.components.ml.onnx.ml_session_comp import _BACKBONE_BATCH_SIZE

logging.basicConfig(level=logging.ERROR)

SETTINGS = {
    "default": {},
    "prefer_nhwc": {"prefer_nhwc": 1},
    "algo HEURISTIC": {"cudnn_conv_algo_search": "HEURISTIC"},
    "max workspace off": {"cudnn_conv_use_max_workspace": 0},
    "nhwc + no tf32": {"prefer_nhwc": 1, "use_tf32": 0},
    "no tf32": {"use_tf32": 0},
}


def op_counts(path: str) -> collections.Counter[str]:
    import onnx  # only needed for the inventory; skipped when unavailable

    return collections.Counter(n.op_type for n in onnx.load(path).graph.node)


def optimised_counts(path: str, out: str) -> collections.Counter[str] | None:
    options = ort.SessionOptions()
    options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    options.optimized_model_filepath = out
    options.log_severity_level = 3
    ort.InferenceSession(path, sess_options=options, providers=["CUDAExecutionProvider"])
    try:
        return op_counts(out)
    except ImportError:
        return None


def time_setting(path: str, cuda: dict[str, object], batch: np.ndarray, name: str) -> float:
    options = ort.SessionOptions()
    options.log_severity_level = 3
    options.intra_op_num_threads = 2
    session = ort.InferenceSession(path, sess_options=options, providers=[("CUDAExecutionProvider", cuda)])
    for _ in range(5):  # kernel selection for this shape
        session.run([name], {"melspectrogram": batch})
    times = []
    for _ in range(30):
        t = time.perf_counter()
        session.run([name], {"melspectrogram": batch})
        times.append((time.perf_counter() - t) * 1000)
    return statistics.median(times)


def main() -> int:
    rng = np.random.default_rng(0)
    for backbone in ("effnet", "musicnn"):
        (path,) = glob.glob(f"/app/models/{backbone}/embeddings/*.onnx")
        params = get_params(backbone)
        batch = rng.standard_normal((_BACKBONE_BATCH_SIZE, params.patch_frames, params.n_mels)).astype(np.float32)
        print(f"\n== {backbone}: {path.split('/')[-1]}")
        try:
            before = op_counts(path)
            print(f"  ops in file ({sum(before.values())}): {dict(before.most_common(12))}")
        except ImportError:
            before = None
        after = optimised_counts(path, f"/tmp/{backbone}-opt.onnx")
        if after is not None:
            print(f"  after onnxruntime optimisation ({sum(after.values())}): {dict(after.most_common(12))}")
            churn = {k: after[k] for k in ("Transpose", "Reshape", "Identity", "Cast", "Squeeze", "Unsqueeze") if after[k]}
            print(f"  layout/no-op nodes left: {churn}")
        for label, cuda in SETTINGS.items():
            try:
                ms = time_setting(path, cuda, batch, "embeddings")
                print(f"  {label:20s} {ms:7.2f} ms per {_BACKBONE_BATCH_SIZE}-patch call")
            except Exception as error:
                print(f"  {label:20s} failed: {str(error)[:100]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
