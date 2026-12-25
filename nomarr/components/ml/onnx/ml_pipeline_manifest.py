"""Where a backbone's fused pipeline graph lives, and when it may be used.

Shared by scripts/tools/build_pipeline_models.py (which writes the graph and its manifest)
and the model cache (which loads it). A pipeline is used only while every model it was
built from is installed unchanged and no head was added or removed: the manifest records
each source file's SHA-256, and this check compares them with the files on disk.
"""

from __future__ import annotations

import glob
import hashlib
import json
import os
from dataclasses import dataclass, field
from pathlib import Path

PIPELINE_DIR = "pipeline"
MANIFEST_NAME = "pipeline.json"

# A fused graph carries the Essentia models' weights, changed (fused, converted, and for musicnn
# FP16 with rewritten convolutions), so it is an adaptation under CC BY-NC-SA 4.0: same licence,
# attribution, and a statement of the changes. Written into each manifest and each graph's ONNX
# metadata by scripts/tools/build_pipeline_models.py.
MODEL_LICENSE = "CC-BY-NC-SA-4.0"
MODEL_LICENSE_URL = "https://creativecommons.org/licenses/by-nc-sa/4.0/"
MODEL_ATTRIBUTION = (
    "Essentia models by the Music Technology Group, Universitat Pompeu Fabra "
    "(https://essentia.upf.edu/models.html), licensed CC BY-NC-SA 4.0. Non-commercial use only."
)


def pipeline_license(precision: str, *, time_convs_rewritten: bool) -> dict[str, object]:
    """Licence, attribution and the changes made, for a fused graph built this way."""
    changes = [
        "The backbone and every head are fused into one ONNX graph (opset 13).",
        "The log-mel spectrogram, patch cutting and per-patch loudness are computed inside the graph.",
    ]
    if time_convs_rewritten:
        changes.append("The backbone's one-channel time convolutions are rewritten as an equivalent matrix product.")
    if precision == "fp16":
        changes.append("The backbone's weights and arithmetic are converted to float16.")
    return {
        "license": MODEL_LICENSE,
        "license_url": MODEL_LICENSE_URL,
        "attribution": MODEL_ATTRIBUTION,
        "modified": True,
        "changes": changes,
    }


def mood_head_weights_license() -> dict[str, object]:
    """Licence, attribution and the changes made, for the mood-head weights file derived from the mood heads."""
    return {
        "license": MODEL_LICENSE,
        "license_url": MODEL_LICENSE_URL,
        "attribution": MODEL_ATTRIBUTION,
        "modified": True,
        "changes": [
            "The dense-layer weights and biases of five musicnn mood heads are copied out of their ONNX graphs "
            "into one NumPy file; their values are unchanged.",
        ],
    }


def head_output_name(stem: str) -> str:
    """Graph output name carrying the per-patch scores of the head with this model stem."""
    return f"head:{stem}"


@dataclass(frozen=True)
class PipelineManifest:
    backbone: str
    path: str  # the .onnx graph
    heads: tuple[str, ...]  # head model stems, in output order
    cuda_options: dict[str, object] = field(default_factory=dict)  # session settings it was measured with
    pad_last_block: bool = False  # run a song's last block at full size (one input shape)


def _sha256(path: str) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_pipeline_manifest(models_dir: str, backbone: str) -> tuple[PipelineManifest | None, str]:
    """The backbone's pipeline if it matches the installed models, else ``None`` and why."""
    folder = os.path.join(models_dir, backbone, PIPELINE_DIR)
    manifest_path = os.path.join(folder, MANIFEST_NAME)
    if not os.path.exists(manifest_path):
        return None, "no pipeline built"
    try:
        data = json.loads(Path(manifest_path).read_text())
        graph = os.path.join(folder, data["file"])
        sources: dict[str, str] = data["sources"]
        heads = tuple(data["heads"])
        cuda_options = dict(data.get("cuda_options", {}))
        pad_last_block = bool(data.get("pad_last_block", False))
    except (OSError, ValueError, KeyError, TypeError) as error:
        return None, f"unreadable manifest ({error})"
    if not os.path.exists(graph):
        return None, "graph file missing"
    installed = [
        *glob.glob(os.path.join(models_dir, backbone, "embeddings", "*.onnx")),
        *glob.glob(os.path.join(models_dir, backbone, "heads", "*", "*.onnx")),
    ]
    installed_rel = {os.path.relpath(p, models_dir) for p in installed}
    if installed_rel != set(sources):
        return None, "the installed models differ from the ones it was built from"
    for rel, digest in sources.items():
        if _sha256(os.path.join(models_dir, rel)) != digest:
            return None, f"{rel} changed since it was built"
    return (
        PipelineManifest(
            backbone=backbone, path=graph, heads=heads, cuda_options=cuda_options, pad_last_block=pad_last_block
        ),
        "ok",
    )
