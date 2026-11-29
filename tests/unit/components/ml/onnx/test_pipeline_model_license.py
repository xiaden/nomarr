"""Every committed fused graph states its licence, the attribution and the changes made.

The fused graphs carry the Essentia models' weights, changed, so they are adaptations under CC BY-NC-SA 4.0:
same licence, credit to the MTG, and an indication of the changes. The manifest and the graph's own ONNX
metadata both say so, and they must match how the graph was built.
"""

from __future__ import annotations

import json
from pathlib import Path

import onnxruntime as ort
import pytest

from nomarr.components.ml.onnx.ml_pipeline_manifest import (
    MANIFEST_NAME,
    MODEL_LICENSE,
    PIPELINE_DIR,
    pipeline_license,
)

MODELS = Path(__file__).resolve().parents[5] / "build_resources" / "models"
BACKBONES = ["effnet", "musicnn"]
REWRITES_TIME_CONVS = {"effnet": False, "musicnn": True}  # effnet has none (counted 2026-11-28)


def _manifest(backbone: str) -> dict:
    return json.loads((MODELS / backbone / PIPELINE_DIR / MANIFEST_NAME).read_text())


@pytest.mark.unit
@pytest.mark.parametrize("backbone", BACKBONES)
def test_the_manifest_states_the_licence_and_exactly_the_changes_made(backbone: str) -> None:
    manifest = _manifest(backbone)
    licence = manifest["license"]
    assert licence == pipeline_license(manifest["precision"], time_convs_rewritten=REWRITES_TIME_CONVS[backbone])
    assert licence["license"] == MODEL_LICENSE and licence["modified"] is True
    assert "Music Technology Group" in licence["attribution"] and "Non-commercial" in licence["attribution"]
    assert any("float16" in change for change in licence["changes"]) is (manifest["precision"] == "fp16")


@pytest.mark.unit
@pytest.mark.parametrize("backbone", BACKBONES)
def test_the_graph_file_carries_the_same_licence_in_its_metadata(backbone: str) -> None:
    manifest = _manifest(backbone)
    graph = MODELS / backbone / PIPELINE_DIR / manifest["file"]
    session = ort.InferenceSession(str(graph), providers=["CPUExecutionProvider"])
    meta = session.get_modelmeta().custom_metadata_map
    licence = manifest["license"]
    assert meta["license"] == licence["license"]
    assert meta["license_url"] == licence["license_url"]
    assert meta["attribution"] == licence["attribution"]
    assert meta["modified"] == "true"
    assert meta["changes"] == " ".join(licence["changes"])
