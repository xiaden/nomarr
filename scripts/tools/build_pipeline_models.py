"""Build one ONNX graph per backbone: waveform -> embeddings, loudness and every head's scores.

Without them, analysis makes ~16 model calls per song with the data crossing between GPU and CPU in
between; on a busy host the GPU sat idle while the workers waited for CPU. Each graph here does, on
the GPU:

    waveform [samples]
      -> log-mel [frames, n_mels]                 (scripts/tools/build_mel_frontend.py)
      -> patches [P, patch_frames, n_mels]        (as ml_preprocess_comp.extract_patches)
      -> backbone -> embeddings [P, dim]          (output: kept, the stored embedding stream)
      -> each head -> scores [P, classes]         (output per head)
    and loudness_db [P]                           (as ml_embedding_stream_comp.patch_loudness_db)

Everything is converted to opset 13 (effnet ships at 11), and one-channel time convolutions are
rewritten as a matrix product (scripts/tools/onnx_rewrites.py; same results, 27% faster musicnn). The manifest records the SHA-256
of every model fused in, so the app uses a graph only while those exact files are installed.

The graphs are derived, so they are not committed: the image build's `pipelines` stage
(dockerfile) runs this script and prod copies the result into /app/models. The stage installs
the `build` dependency group (`onnx`, which is not an app dependency and is never in the runtime
image). In a checkout, with that group installed (`uv sync --locked --group build`):
    python scripts/tools/build_pipeline_models.py build_resources/models
(the output is gitignored). Add ``--restamp`` to write the licence into graphs already built,
without rebuilding them.

Each graph is an adaptation of the Essentia models (CC BY-NC-SA 4.0): its manifest and its
ONNX metadata carry the licence, the attribution and the changes made (pipeline_license).
"""

from __future__ import annotations

import glob
import hashlib
import json
import os
import sys
from pathlib import Path

import numpy as np
import onnx
from onnx import TensorProto, compose, helper, numpy_helper, version_converter
from onnxruntime.transformers.float16 import convert_float_to_float16

sys.path.insert(0, os.path.dirname(__file__))
from build_mel_frontend import mel_parts
from onnx_rewrites import is_time_conv, rewrite_time_convs, topological_sort

from nomarr.components.ml.audio.ml_preprocess_comp import get_params
from nomarr.components.ml.onnx.ml_pipeline_manifest import (
    MANIFEST_NAME,
    PIPELINE_DIR,
    head_output_name,
    pipeline_license,
)

OPSET = 13
BUILD_VERSION = 2  # part of the file name: bump when the build changes what a graph computes

# Per backbone, measured on a 46,000-song library (scripts/diagnostics/):
# - fp16: musicnn's backbone in FP16 changes per-patch embeddings by ~3x TF32's rounding
#   (p99 5.4e-3), flat across loudness, position and length, and runs ~40% faster
#   (fp16_patch_deltas.py). effnet's FP16 error is 11x TF32 at the median and
#   grows on quiet patches, so it stays float32 (it is cheap anyway).
# - cuda_options: TF32 off, so the in-graph DFT stays float32 exact; channels-last for the
#   FP16 musicnn (tensor cores).
# - pad_last_block: effnet pays ~16 ms the first time each block size runs (cuDNN algorithm
#   search for 81 convolutions); padding a song's last block to full size keeps one shape.
#   musicnn pays almost nothing, so it is not padded.
SETTINGS: dict[str, dict[str, object]] = {
    "effnet": {"fp16": False, "cuda_options": {"use_tf32": 0}, "pad_last_block": True},
    "musicnn": {"fp16": True, "cuda_options": {"use_tf32": 0, "prefer_nhwc": 1}, "pad_last_block": False},
}
IR_VERSION = 8
SILENCE_FLOOR_DB = -120.0
OPSETS = [helper.make_opsetid("", OPSET), helper.make_opsetid("ai.onnx.ml", 2)]


def sha256(path: str) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def front(backbone: str) -> onnx.ModelProto:
    """waveform -> patches [P, patch_frames, n_mels] and loudness_db [P]."""
    params = get_params(backbone)
    nodes, inits = mel_parts(backbone)
    consts = {
        "patch_hop": np.array(params.patch_hop, dtype=np.int64),
        "patch_frames_1d": np.array([params.patch_frames], dtype=np.int64),
        "patch_offsets": np.arange(params.patch_frames, dtype=np.int64)[None, :],
        "patch_samples_hop": np.array(params.patch_hop * params.hop_length, dtype=np.int64),
        "span_offsets": np.arange(params.patch_frames * params.hop_length, dtype=np.int64)[None, :],
        "floor_db": np.array(SILENCE_FLOOR_DB, dtype=np.float32),
        "ten": np.array(10.0, dtype=np.float32),
        "zero_i": np.array(0, dtype=np.int64),
        "one_i": np.array(1, dtype=np.int64),
        "one_1d": np.array([1], dtype=np.int64),
        "axes_last": np.array([1], dtype=np.int64),
    }
    nodes += [
        # P = (frames - patch_frames) // patch_hop + 1 (the caller only sends audio with >= 1 patch)
        helper.make_node("Shape", ["log_mel"], ["mel_shape"]),
        helper.make_node("Slice", ["mel_shape", "zero_1d_start", "one_1d"], ["n_frames"]),
        helper.make_node("Sub", ["n_frames", "patch_frames_1d"], ["patch_span"]),
        helper.make_node("Div", ["patch_span", "patch_hop"], ["patch_steps"]),
        helper.make_node("Add", ["patch_steps", "one_1d"], ["p1"]),
        helper.make_node("Squeeze", ["p1"], ["p"]),
        helper.make_node("Range", ["zero_i", "p", "one_i"], ["patch_no"]),
        # patches: Gather frames [P, patch_frames] from log_mel
        helper.make_node("Mul", ["patch_no", "patch_hop"], ["patch_start"]),
        helper.make_node("Unsqueeze", ["patch_start", "axes_last"], ["patch_start_col"]),
        helper.make_node("Add", ["patch_start_col", "patch_offsets"], ["patch_index"]),
        helper.make_node("Gather", ["log_mel", "patch_index"], ["patches"], axis=0),
        # loudness: RMS over patch_frames * hop_length samples from the patch's first sample, in dB
        helper.make_node("Mul", ["patch_no", "patch_samples_hop"], ["sample_start"]),
        helper.make_node("Unsqueeze", ["sample_start", "axes_last"], ["sample_start_col"]),
        helper.make_node("Add", ["sample_start_col", "span_offsets"], ["sample_index"]),
        helper.make_node("Gather", ["waveform", "sample_index"], ["patch_samples"], axis=0),
        helper.make_node("Mul", ["patch_samples", "patch_samples"], ["squares"]),
        helper.make_node("ReduceMean", ["squares"], ["mean_square"], axes=[1], keepdims=0),
        helper.make_node("Log", ["mean_square"], ["ln_ms"]),
        helper.make_node("Div", ["ln_ms", "ln10"], ["log10_ms"]),
        helper.make_node("Mul", ["log10_ms", "ten"], ["db_raw"]),  # 10 log10(ms) = 20 log10(rms)
        helper.make_node("Max", ["db_raw", "floor_db"], ["loudness_db"]),  # log(0) = -inf -> floor
    ]
    inits += [numpy_helper.from_array(v, k) for k, v in consts.items()]
    inits += [
        numpy_helper.from_array(np.array([0], dtype=np.int64), "zero_1d_start"),
        numpy_helper.from_array(np.array(np.log(10.0), dtype=np.float32), "ln10"),
    ]
    graph = helper.make_graph(
        nodes,
        f"front_{backbone}",
        [helper.make_tensor_value_info("waveform", TensorProto.FLOAT, ["samples"])],
        [
            helper.make_tensor_value_info("patches", TensorProto.FLOAT, ["P", params.patch_frames, params.n_mels]),
            helper.make_tensor_value_info("loudness_db", TensorProto.FLOAT, ["P"]),
        ],
        inits,
    )
    return _normalise(helper.make_model(graph, opset_imports=OPSETS))


def _normalise(model: onnx.ModelProto) -> onnx.ModelProto:
    """Same IR version and opset imports everywhere, as compose.merge_models requires."""
    current = {o.domain or "": o.version for o in model.opset_import}
    if current.get("", OPSET) < OPSET:
        model = version_converter.convert_version(model, OPSET)
    del model.opset_import[:]
    model.opset_import.extend(OPSETS)
    model.ir_version = IR_VERSION
    return model


def build(models_dir: str, backbone: str) -> tuple[onnx.ModelProto, dict[str, object]]:
    (backbone_path,) = glob.glob(os.path.join(models_dir, backbone, "embeddings", "*.onnx"))
    head_paths = sorted(glob.glob(os.path.join(models_dir, backbone, "heads", "*", "*.onnx")))
    model = front(backbone)
    # One-channel, time-only convolutions as gathered windows x one matrix: musicnn 21.4 ->
    # 15.7 ms per 32-patch call, bit-identical in float32 (scripts/tools/onnx_rewrites.py).
    trunk_model, rewritten = rewrite_time_convs(_normalise(onnx.load(backbone_path)))
    if rewritten:
        print(f"{backbone}: rewrote {', '.join(rewritten)}")
    settings = SETTINGS[backbone]
    if settings["fp16"]:
        # Inputs and outputs stay float32 (casts at the edges); the heads stay float32.
        trunk_model = _normalise(topological_sort(convert_float_to_float16(trunk_model, keep_io_types=True)))
        print(f"{backbone}: backbone in FP16")
    trunk = compose.add_prefix(trunk_model, "bb/")
    model = compose.merge_models(
        model, trunk, io_map=[("patches", "bb/melspectrogram")], outputs=["loudness_db", "bb/embeddings"]
    )
    outputs = ["loudness_db", "bb/embeddings"]
    heads: dict[str, str] = {}
    for index, head_path in enumerate(head_paths):
        stem = Path(head_path).stem
        prefix = f"h{index}/"
        head = compose.add_prefix(_normalise(onnx.load(head_path)), prefix)
        (head_out,) = [o.name for o in head.graph.output]
        outputs = [*outputs, head_out]
        model = compose.merge_models(model, head, io_map=[("bb/embeddings", f"{prefix}embeddings")], outputs=outputs)
        heads[stem] = head_out
    # Clean output names: embeddings, loudness_db, head:<stem>
    renames = {"bb/embeddings": "embeddings", **{out: head_output_name(stem) for stem, out in heads.items()}}
    for old, new in renames.items():
        model.graph.node.append(helper.make_node("Identity", [old], [new]))
    final = [o for o in model.graph.output if o.name == "loudness_db"]
    for old, new in renames.items():
        (info,) = [o for o in model.graph.output if o.name == old]
        clone = onnx.ValueInfoProto()
        clone.CopyFrom(info)
        clone.name = new
        final.append(clone)
    del model.graph.output[:]
    model.graph.output.extend(final)
    onnx.checker.check_model(model)
    manifest = {
        "backbone": backbone,
        "sources": {os.path.relpath(p, models_dir): sha256(p) for p in [backbone_path, *head_paths]},
        "heads": sorted(heads),
        "build_version": BUILD_VERSION,
        "precision": "fp16" if settings["fp16"] else "fp32",
        "cuda_options": settings["cuda_options"],
        "pad_last_block": settings["pad_last_block"],
    }
    return model, manifest


def stamp_license(model: onnx.ModelProto, licence: dict[str, object]) -> None:
    """Write the licence, attribution and changes into the graph's ONNX metadata."""
    entries = {
        "license": str(licence["license"]),
        "license_url": str(licence["license_url"]),
        "attribution": str(licence["attribution"]),
        "modified": "true",
        "changes": " ".join(str(c) for c in licence["changes"]),  # type: ignore[union-attr]
    }
    kept = [p for p in model.metadata_props if p.key not in entries]
    del model.metadata_props[:]
    model.metadata_props.extend(kept)
    for key, value in entries.items():
        model.metadata_props.add(key=key, value=value)


def licence_for(models_dir: str, manifest: dict[str, object]) -> dict[str, object]:
    """The graph's licence block; whether convolutions were rewritten is read from its backbone."""
    sources: dict[str, str] = manifest["sources"]  # type: ignore[assignment]
    trunk = next(rel for rel in sources if "/embeddings/" in rel)
    source = onnx.load(os.path.join(models_dir, trunk))
    inits = {i.name: numpy_helper.to_array(i) for i in source.graph.initializer}
    rewritten = any(is_time_conv(node, inits) for node in source.graph.node)
    return pipeline_license(str(manifest["precision"]), time_convs_rewritten=rewritten)


def write_manifest(out: Path, manifest: dict[str, object], name: str, licence: dict[str, object]) -> None:
    """The manifest plus the graph's file name and licence (neither is part of the digest)."""
    full = {**manifest, "file": name, "license": licence}
    (out / MANIFEST_NAME).write_text(json.dumps(full, indent=1, sort_keys=True) + "\n")


def restamp(models_dir: str) -> None:
    """Add the licence to graphs already built, without rebuilding them (same names)."""
    for backbone in ("effnet", "musicnn"):
        out = Path(models_dir) / backbone / PIPELINE_DIR
        data = json.loads((out / MANIFEST_NAME).read_text())
        name = data.pop("file")
        data.pop("license", None)
        licence = licence_for(models_dir, data)
        model = onnx.load(out / name)
        stamp_license(model, licence)
        onnx.save(model, out / name)
        write_manifest(out, data, name, licence)
        print(f"{backbone}: licence written to {out / name} and {out / MANIFEST_NAME}")


def main() -> int:
    models_dir = sys.argv[1]
    if "--restamp" in sys.argv[2:]:
        restamp(models_dir)
        return 0
    for backbone in ("effnet", "musicnn"):
        model, manifest = build(models_dir, backbone)
        out = Path(models_dir) / backbone / PIPELINE_DIR
        out.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()[:10]
        name = f"pipeline-{digest}.onnx"
        for old in out.glob("pipeline-*.onnx"):
            old.unlink()
        licence = licence_for(models_dir, manifest)
        stamp_license(model, licence)
        onnx.save(model, out / name)
        write_manifest(out, manifest, name, licence)
        print(f"{backbone}: {out / name} ({len(manifest['heads'])} heads, {(out / name).stat().st_size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
