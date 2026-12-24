"""Every shipped fused graph states its licence, the attribution and the changes made.

The fused graphs carry the Essentia models' weights, changed, so they are adaptations under CC
BY-NC-SA 4.0: same licence, credit to the MTG, and an indication of the changes. The manifest and
the graph's own ONNX metadata both say so, and they must match how the graph was built.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import onnxruntime as ort
import pytest

from nomarr.components.ml.onnx.ml_pipeline_manifest import (
    MANIFEST_NAME,
    MODEL_LICENSE,
    PIPELINE_DIR,
    pipeline_license,
)

_ROOT = Path(__file__).resolve().parents[5]
# The checkout keeps the models in build_resources/models; the image ships them
# at /app/models, where the image's test stage runs these against what ships.
MODELS = next(p for p in (_ROOT / "build_resources" / "models", _ROOT / "models") if p.is_dir())
_BUILD_SCRIPT = _ROOT / "scripts" / "tools" / "build_pipeline_models.py"
BACKBONES = ["effnet", "musicnn"]
REWRITES_TIME_CONVS = {"effnet": False, "musicnn": True}  # effnet has none (counted 2026-11-28)


@pytest.fixture(scope="module")
def models_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Where the fused graphs are: the image's shipped ones, or freshly built in a checkout.

    The graphs are derived at image build and never committed. A checkout builds them (needs
    `onnx`, the `build` dependency group, and essentia, which importing the app's ML package needs) into a scratch tree that links the source models,
    and skips where onnx is absent.
    """
    if not _BUILD_SCRIPT.is_file():
        return MODELS  # the image: the pipelines build stage already made them
    # A subprocess, not an import: this tests directory is itself a package named `onnx`,
    # which shadows the real one inside pytest.
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(_ROOT), *filter(None, [os.environ.get("PYTHONPATH")])])}
    probe = subprocess.run(
        [sys.executable, "-c", "import onnx, essentia"], cwd=tmp_path_factory.getbasetemp(), env=env, check=False
    )
    if probe.returncode != 0:
        pytest.skip(
            "building the graphs needs onnx (the build dependency group) and essentia; the image test stage covers this"
        )
    out = tmp_path_factory.mktemp("models")
    for backbone in BACKBONES:
        (out / backbone).mkdir()
        for part in ("embeddings", "heads"):
            (out / backbone / part).symlink_to(MODELS / backbone / part)
    subprocess.run([sys.executable, str(_BUILD_SCRIPT), str(out)], cwd=_ROOT, env=env, check=True)
    return out


def _manifest(models_dir: Path, backbone: str) -> dict:
    return json.loads((models_dir / backbone / PIPELINE_DIR / MANIFEST_NAME).read_text())


@pytest.mark.spec("20261222-034755-every-shipped-fused-graph-states-its-licence-attribution-and-changes")
@pytest.mark.proves(
    "credit to the Music Technology Group with the non-commercial notice, that it is modified, and the exact changes made, matching how it was built"
)
@pytest.mark.unit
@pytest.mark.parametrize("backbone", BACKBONES)
def test_the_manifest_states_the_licence_and_exactly_the_changes_made(backbone: str, models_dir: Path) -> None:
    manifest = _manifest(models_dir, backbone)
    licence = manifest["license"]
    assert licence == pipeline_license(manifest["precision"], time_convs_rewritten=REWRITES_TIME_CONVS[backbone])
    assert licence["license"] == MODEL_LICENSE and licence["modified"] is True
    assert "Music Technology Group" in licence["attribution"] and "Non-commercial" in licence["attribution"]
    assert any("float16" in change for change in licence["changes"]) is (manifest["precision"] == "fp16")


@pytest.mark.spec("20261222-034755-every-shipped-fused-graph-states-its-licence-attribution-and-changes")
@pytest.mark.proves("Each fused graph and each file derived from them states that licence with its URL")
@pytest.mark.unit
@pytest.mark.parametrize("backbone", BACKBONES)
def test_the_graph_file_carries_the_same_licence_in_its_metadata(backbone: str, models_dir: Path) -> None:
    manifest = _manifest(models_dir, backbone)
    graph = models_dir / backbone / PIPELINE_DIR / manifest["file"]
    session = ort.InferenceSession(str(graph), providers=["CPUExecutionProvider"])
    meta = session.get_modelmeta().custom_metadata_map
    licence = manifest["license"]
    assert meta["license"] == licence["license"]
    assert meta["license_url"] == licence["license_url"]
    assert meta["attribution"] == licence["attribution"]
    assert meta["modified"] == "true"
    assert meta["changes"] == " ".join(licence["changes"])
