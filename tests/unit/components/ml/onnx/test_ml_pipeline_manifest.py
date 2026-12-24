"""A fused graph is used only while every model it was built from is installed unchanged.

A fused graph bakes in the backbone and every head. Removing a head or changing any model file must
make the app run the separate models instead of a stale graph.
"""

from __future__ import annotations

import hashlib
import json
from typing import TYPE_CHECKING

import pytest

from nomarr.components.ml.onnx.ml_pipeline_manifest import MANIFEST_NAME, PIPELINE_DIR, load_pipeline_manifest

if TYPE_CHECKING:
    from pathlib import Path


def _models(tmp_path: Path) -> Path:
    """A models tree with one backbone, two heads and a matching pipeline manifest."""
    files = {
        "bb/embeddings/trunk.onnx": b"trunk",
        "bb/heads/softmax/happy.onnx": b"happy",
        "bb/heads/softmax/sad.onnx": b"sad",
    }
    for rel, data in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_bytes(data)
    pipeline = tmp_path / "bb" / PIPELINE_DIR
    pipeline.mkdir()
    (pipeline / "pipeline-x.onnx").write_bytes(b"graph")
    manifest = {
        "file": "pipeline-x.onnx",
        "heads": ["happy", "sad"],
        "sources": {rel: hashlib.sha256(data).hexdigest() for rel, data in files.items()},
        "cuda_options": {"use_tf32": 0},
        "pad_last_block": True,
    }
    (pipeline / MANIFEST_NAME).write_text(json.dumps(manifest))
    return tmp_path


@pytest.mark.spec("20261221-073411-a-fused-graph-is-valid-only-while-every-source-model-file-is-installed-a")
@pytest.mark.unit
@pytest.mark.proves(
    "a changed, removed or added head or backbone file, a missing graph file or a missing manifest retires it"
)
def test_a_graph_matching_the_installed_models_is_used_with_its_settings(tmp_path: Path) -> None:
    manifest, why = load_pipeline_manifest(str(_models(tmp_path)), "bb")
    assert why == "ok" and manifest is not None
    assert manifest.heads == ("happy", "sad")
    assert manifest.cuda_options == {"use_tf32": 0} and manifest.pad_last_block


@pytest.mark.spec("20261221-073411-a-fused-graph-is-valid-only-while-every-source-model-file-is-installed-a")
@pytest.mark.unit
@pytest.mark.proves(
    "a changed, removed or added head or backbone file, a missing graph file or a missing manifest retires it"
)
def test_a_changed_model_file_retires_the_graph(tmp_path: Path) -> None:
    models = _models(tmp_path)
    (models / "bb/heads/softmax/sad.onnx").write_bytes(b"retrained")
    manifest, why = load_pipeline_manifest(str(models), "bb")
    assert manifest is None and "changed since it was built" in why


@pytest.mark.spec("20261221-073411-a-fused-graph-is-valid-only-while-every-source-model-file-is-installed-a")
@pytest.mark.unit
@pytest.mark.parametrize("change", ["removed", "added"])
@pytest.mark.proves(
    "a changed, removed or added head or backbone file, a missing graph file or a missing manifest retires it"
)
def test_a_removed_or_added_head_retires_the_graph(tmp_path: Path, change: str) -> None:
    models = _models(tmp_path)
    if change == "removed":
        (models / "bb/heads/softmax/sad.onnx").unlink()
    else:
        (models / "bb/heads/softmax/party.onnx").write_bytes(b"party")
    manifest, why = load_pipeline_manifest(str(models), "bb")
    assert manifest is None and "differ" in why


@pytest.mark.spec("20261221-073411-a-fused-graph-is-valid-only-while-every-source-model-file-is-installed-a")
@pytest.mark.unit
@pytest.mark.proves("a missing graph file or a missing manifest retires it")
def test_no_manifest_or_no_graph_file_means_separate_models(tmp_path: Path) -> None:
    models = _models(tmp_path)
    (models / "bb" / PIPELINE_DIR / "pipeline-x.onnx").unlink()
    assert load_pipeline_manifest(str(models), "bb") == (None, "graph file missing")
    assert load_pipeline_manifest(str(models), "other") == (None, "no pipeline built")
