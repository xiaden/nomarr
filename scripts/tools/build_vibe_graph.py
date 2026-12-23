#!/usr/bin/env python3
"""Rewrite text search's audio graph so it runs on the GPU: the STFT node becomes a Conv.

Usage: build_vibe_graph.py <models-dir>      (rewrites <models-dir>/vibe/audio_encoder.onnx in place)

Run it after ``fetch_vibe_model.py`` (the dockerfile's ``vibe-graph`` stage does; in a checkout, run fetch,
then this). The published graph's STFT node has no CUDA kernel, so ONNX Runtime ran it on one CPU thread
and the rest of the graph waited for it. The same transform written as a Conv (the windowed DFT as a
fixed convolution kernel, then re + im squared) runs on the GPU, and as fast as the original on the CPU,
so one graph serves both.

What it does, in order, and why a stop at any point is safe:
  1. Finds the block ``Unsqueeze, STFT, Transpose, Gather, Pow, Gather, Pow, Add`` by its structure
     (the ops, how they are wired, nothing else reading the block's inner tensors) and fails with a
     message if the graph is not that one. The DFT weights are computed in float64, then cast.
  2. Drops the initializers nothing uses any more.
  3. Runs the original and the rewritten graph on the CPU over synthetic audio (noise, a tone mix, near
     silence, a loud clipped signal; a batch of 8 full windows and single windows of 1.5, 2, 5 and 9 s)
     and fails if any vector differs (cosine below 0.99999) or is not finite. Nothing is written then.
  4. Writes the graph atomically (``.part`` file, then rename), and only then adds
     ``"audio_graph": {"rewrite": "stft-as-conv", "version": 1}`` to ``manifest.json`` (also atomically).

``manifest.json`` keeps the SHA-256 of the file as downloaded, never of the rewritten one, so the model's
version tag (``vibe_model_tag``) follows the published model, plus the ``audio_graph`` entry.

Running it again is a no-op. A stop between the graph and the manifest leaves a rewritten graph without an
entry, which the next run recognises (no STFT, the DFT kernel is there) and completes by writing the
entry; a manifest never claims a rewrite that did not happen, and one that does is refused.

A folder that has been through this script is final: ``fetch_vibe_model.py`` leaves it alone when its
manifest has the entry and still matches the pinned files, and downloads afresh (undoing the rewrite)
when it does not, for instance after the pin moved. To start over, delete the folder.

Needs ``onnx``, ``onnxruntime`` and ``numpy`` (the image's ``pipelines`` stage installs onnx from the
project's ``build`` group; the base image has the other two).
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import numpy as np
    import onnx

AUDIO_FILE = "audio_encoder.onnx"
MANIFEST = "manifest.json"
AUDIO_GRAPH = {"rewrite": "stft-as-conv", "version": 1}

#: Structure of the block that is replaced, in graph order.
BLOCK_OPS = ("Unsqueeze", "STFT", "Transpose", "Gather", "Pow", "Gather", "Pow", "Add")
DFT_WEIGHT = "dft.weight"
MIN_COSINE = 0.99999
SAMPLE_RATE = 32_000
WINDOW_SAMPLES = 10 * SAMPLE_RATE
BATCH = 8


def _fail(message: str) -> None:
    raise SystemExit(f"build_vibe_graph: {message}")


def _is_rewritten(model: onnx.ModelProto) -> bool:
    """True when the graph has no STFT and carries the DFT kernel this script adds."""
    graph = model.graph
    return all(n.op_type != "STFT" for n in graph.node) and any(i.name == DFT_WEIGHT for i in graph.initializer)


def _find_block(graph: onnx.GraphProto) -> int:
    """Index of the block's first node (its Unsqueeze), or exit with a message if the graph is not the expected one."""
    stft = [k for k, n in enumerate(graph.node) if n.op_type == "STFT"]
    if len(stft) != 1:
        _fail(f"expected exactly one STFT node, found {len(stft)}")
    start = stft[0] - 1
    block = list(graph.node[start : start + len(BLOCK_OPS)]) if start >= 0 else []
    if tuple(n.op_type for n in block) != BLOCK_OPS:
        _fail(f"the STFT is not inside the expected block {'/'.join(BLOCK_OPS)}")
    unsqueeze, stft_node, transpose, g_re, pow_re, g_im, pow_im, add = block
    wired = (
        stft_node.input[0] == unsqueeze.output[0]
        and transpose.input[0] == stft_node.output[0]
        and g_re.input[0] == transpose.output[0]
        and g_im.input[0] == transpose.output[0]
        and pow_re.input[0] == g_re.output[0]
        and pow_im.input[0] == g_im.output[0]
        and list(add.input) == [pow_re.output[0], pow_im.output[0]]
        and len(stft_node.input) == 4
        and len(stft_node.output) == 1
    )
    if not wired:
        _fail("the STFT block is not wired as expected (STFT -> Transpose -> two Gather/Pow -> Add)")
    inner = {t for n in block[:-1] for t in n.output}
    block_ids = {id(n) for n in block}
    for n in graph.node:
        if id(n) not in block_ids and inner.intersection(n.input):
            _fail(f"{n.op_type} reads a tensor inside the STFT block, which would be lost")
    if inner.intersection(o.name for o in graph.output):
        _fail("a graph output is inside the STFT block")
    if any(a.type in (a.GRAPH, a.GRAPHS) for n in graph.node for a in n.attribute):
        _fail("the graph has sub-graphs, which this script does not handle")
    return start


def rewrite_graph(model: onnx.ModelProto) -> None:
    """Replace the STFT block by a Conv, in place."""
    import numpy as np
    from onnx import helper, numpy_helper

    graph = model.graph
    start = _find_block(graph)
    nodes = list(graph.node)
    block = nodes[start : start + len(BLOCK_OPS)]
    stft = block[1]
    init = {x.name: numpy_helper.to_array(x) for x in graph.initializer}
    for name in stft.input[1:]:
        if name not in init:
            _fail(f"STFT input {name!r} is not a constant")
    hop, window, frame = (init[stft.input[1]], init[stft.input[2]], init[stft.input[3]])
    if hop.size != 1 or frame.size != 1 or window.ndim != 1:
        _fail("the STFT's hop, frame length or window has an unexpected shape")
    hop_n, frame_n = int(hop), int(frame)
    if window.shape[0] != frame_n:
        _fail(f"the STFT window has {window.shape[0]} samples, the frame {frame_n}")
    onesided = next((a.i for a in stft.attribute if a.name == "onesided"), 1)
    if onesided != 1:
        _fail("the STFT is not one-sided")

    # DFT of each frame as a Conv kernel: bins x frame, cos rows first, then -sin rows. Angles use the
    # exact product modulo the frame length, in float64, before the cast.
    win = window.astype(np.float64)
    angle = 2 * np.pi * ((np.arange(frame_n // 2 + 1)[:, None] * np.arange(frame_n)[None]) % frame_n) / frame_n
    kernel = np.concatenate([np.cos(angle) * win, -np.sin(angle) * win]).astype(np.float32)[:, None, :]
    axis = f"{DFT_WEIGHT}.axis"
    graph.initializer.extend(
        [numpy_helper.from_array(kernel, DFT_WEIGHT), numpy_helper.from_array(np.array([1], np.int64), axis)]
    )
    new = [
        helper.make_node("Unsqueeze", [block[0].input[0], axis], ["dft.in"]),
        helper.make_node("Conv", ["dft.in", DFT_WEIGHT], ["dft.out"], strides=[hop_n], kernel_shape=[frame_n]),
        helper.make_node("Split", ["dft.out"], ["dft.re", "dft.im"], axis=1, num_outputs=2),
        helper.make_node("Mul", ["dft.re", "dft.re"], ["dft.re2"]),
        helper.make_node("Mul", ["dft.im", "dft.im"], ["dft.im2"]),
        helper.make_node("Add", ["dft.re2", "dft.im2"], [block[-1].output[0]]),
    ]
    del graph.node[:]
    graph.node.extend(nodes[:start] + new + nodes[start + len(BLOCK_OPS) :])
    del graph.value_info[:]
    used = {t for n in graph.node for t in n.input} | {o.name for o in graph.output}
    keep = [x for x in graph.initializer if x.name in used]
    del graph.initializer[:]
    graph.initializer.extend(keep)


def _test_signals() -> list[np.ndarray]:
    """Deterministic float32 inputs, shaped [batch, samples]."""
    import numpy as np

    rng = np.random.default_rng(20261223)

    def one(kind: int, samples: int) -> np.ndarray:
        t = np.arange(samples) / SAMPLE_RATE
        if kind == 0:  # noise
            return rng.normal(0.0, 0.1, samples)
        if kind == 1:  # tone mix
            return sum(a * np.sin(2 * np.pi * f * t) for f, a in ((110, 0.3), (440, 0.2), (3000, 0.1), (11000, 0.05)))
        if kind == 2:  # near silence
            return rng.normal(0.0, 1e-5, samples)
        return np.clip(3.0 * np.sin(2 * np.pi * 220 * t) + rng.normal(0.0, 0.2, samples), -1.0, 1.0)  # loud, clipped

    batch = np.stack([one(k % 4, WINDOW_SAMPLES) for k in range(BATCH)]).astype(np.float32)
    singles = [one(k, int(seconds * SAMPLE_RATE))[None].astype(np.float32) for k, seconds in enumerate((1.5, 2, 5, 9))]
    return [batch, *singles]


def verify(original: bytes, rewritten: bytes) -> str:
    """Run both graphs on the CPU over the test signals; return a one-line report, or exit if they differ."""
    import numpy as np
    import onnxruntime as ort

    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    old = ort.InferenceSession(original, options, providers=["CPUExecutionProvider"])
    new = ort.InferenceSession(rewritten, options, providers=["CPUExecutionProvider"])
    worst = 1.0
    for audio in _test_signals():
        a = old.run(None, {"audio_32k": audio})[0].astype(np.float64)
        b = new.run(None, {"audio_32k": audio})[0].astype(np.float64)
        if a.shape != b.shape or not (np.isfinite(a).all() and np.isfinite(b).all()):
            _fail(f"for input {audio.shape} the outputs differ in shape or are not finite")
        cosine = (a * b).sum(axis=1) / (np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1))
        worst = min(worst, float(cosine.min()))
        if not float(cosine.min()) >= MIN_COSINE:
            _fail(f"for input {audio.shape} the rewritten graph differs: cosine {float(cosine.min()):.7f}")
    return f"lowest cosine {worst:.8f} over 8 + 4 inputs"


def _load(data: bytes) -> onnx.ModelProto:
    import onnx

    return onnx.load_from_string(data)


def _check(model: onnx.ModelProto) -> None:
    import onnx

    onnx.checker.check_model(model)


def _write_atomically(path: Path, data: bytes) -> None:
    part = path.with_suffix(path.suffix + ".part")
    try:
        part.write_bytes(data)
        part.replace(path)
    except BaseException:
        part.unlink(missing_ok=True)
        raise


def _read_manifest(path: Path) -> dict[str, Any]:
    if not path.is_file():
        _fail(f"{path} is missing: run fetch_vibe_model.py first")
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(manifest, dict) or not isinstance(manifest.get("files", {}).get(AUDIO_FILE), str):
        _fail(f"{path} does not list {AUDIO_FILE}")
    return manifest


def _record(path: Path, manifest: dict[str, Any]) -> None:
    manifest["audio_graph"] = dict(AUDIO_GRAPH)
    _write_atomically(path, (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8"))


def main(argv: list[str]) -> None:
    if len(argv) != 2:
        raise SystemExit(__doc__)
    folder = Path(argv[1]) / "vibe"
    audio_path, manifest_path = folder / AUDIO_FILE, folder / MANIFEST
    manifest = _read_manifest(manifest_path)
    if not audio_path.is_file():
        _fail(f"{audio_path} is missing: run fetch_vibe_model.py first")
    data = audio_path.read_bytes()
    as_downloaded = hashlib.sha256(data).hexdigest() == manifest["files"][AUDIO_FILE]

    if not as_downloaded:
        if not _is_rewritten(_load(data)):
            _fail(f"{audio_path} is neither the downloaded file nor a rewritten one: delete the folder, fetch again")
        if manifest.get("audio_graph") == AUDIO_GRAPH:
            print("audio graph already rewritten")
        else:
            _record(manifest_path, manifest)
            print("audio graph was rewritten; manifest entry written")
        return
    if "audio_graph" in manifest:
        _fail(
            f"{manifest_path} says the graph is rewritten, but {AUDIO_FILE} is the downloaded file: delete the folder"
        )

    model = _load(data)
    rewrite_graph(model)
    _check(model)
    rewritten = model.SerializeToString()
    print(verify(data, rewritten), flush=True)
    _write_atomically(audio_path, rewritten)
    _record(manifest_path, manifest)
    print("audio graph rewritten")


if __name__ == "__main__":
    main(sys.argv)
