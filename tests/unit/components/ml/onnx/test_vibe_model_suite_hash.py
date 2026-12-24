"""The vibe model is not part of the model suite hash, and its backbone is promoted like the others."""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import MagicMock

import pytest

from nomarr.components.ml.onnx.ml_discovery_comp import compute_model_suite_hash, discover_vector_backbones
from nomarr.components.ml.vectors.ml_vector_idle_promotion_comp import list_hot_vector_targets

if TYPE_CHECKING:
    from pathlib import Path


def _install_vibe(models: Path) -> None:
    root = models / "vibe"
    root.mkdir()
    for name in ("audio_encoder.onnx", "text_encoder_int8.onnx", "tokenizer.json", "text_encoder_int8.onnx.data"):
        (root / name).write_bytes(b"xx")
    (root / "config.json").write_text("{}", encoding="utf-8")
    (root / "manifest.json").write_text('{"files": {"audio_encoder.onnx": "aa"}}', encoding="utf-8")


@pytest.mark.spec("20261223-060106-installing-the-vibe-model-does-not-change-the-model-suite-hash")
@pytest.mark.unit
@pytest.mark.proves("The files under the vibe model folder are left out")
def test_installing_the_vibe_model_leaves_the_suite_hash_alone(tmp_path: Path) -> None:
    """Songs analysed before text search existed are not marked as needing a new analysis."""
    head = tmp_path / "effnet" / "heads" / "mood"
    head.mkdir(parents=True)
    (head / "model.onnx").write_bytes(b"12345")
    before = compute_model_suite_hash(str(tmp_path))
    assert before != "unknown"
    _install_vibe(tmp_path)
    assert compute_model_suite_hash(str(tmp_path)) == before


@pytest.mark.spec("20261223-060106-vibe-vectors-are-moved-to-the-cold-tier-and-indexed-like-every-other-bac")
@pytest.mark.unit
@pytest.mark.proves("Idle promotion and vector statistics include the vibe backbone when its model is installed")
def test_the_vibe_backbone_is_listed_for_promotion_only_when_installed(tmp_path: Path) -> None:
    """Idle promotion drains hot ``vibe`` vectors to the cold, indexed tier when the model is installed."""
    assert discover_vector_backbones(str(tmp_path)) == []
    _install_vibe(tmp_path)
    assert discover_vector_backbones(str(tmp_path)) == ["vibe"]
    db = MagicMock()
    db.ml.get_embedding_stats.return_value = {"hot_count": 3}
    assert list_hot_vector_targets(db, str(tmp_path)) == ["vibe"]
    db.ml.get_embedding_stats.assert_called_once_with("vibe")
