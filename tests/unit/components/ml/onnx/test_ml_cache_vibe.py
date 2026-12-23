"""The cache loads text search's audio graph after the tagging models and never lets it hold tagging back."""

from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING
from unittest.mock import MagicMock, patch

import pytest

from nomarr.components.ml.onnx import ml_base
from nomarr.components.ml.onnx.ml_cache import ONNXModelCache
from nomarr.components.ml.text_search.ml_vibe_audio_comp import VibeAudioModel

if TYPE_CHECKING:
    from pathlib import Path

_SPEC = "20261223-060106-every-newly-analysed-song-gets-a-vibe-vector-in-its-analysis-and-a-vibe-"


def _cache(device: str) -> ONNXModelCache:
    cache = ONNXModelCache("/models", device)  # type: ignore[arg-type]
    cache.backbones = {"bb": MagicMock(name="backbone", _session=None)}
    cache.heads = {}
    cache.vibe = VibeAudioModel("/models/vibe/audio_encoder.onnx", "vibe:t")
    return cache


@pytest.mark.spec(_SPEC)
@pytest.mark.unit
def test_warm_is_about_the_tagging_models_only() -> None:
    cache = _cache("cpu")
    cache.backbones["bb"]._session = object()
    assert cache.vibe is not None
    assert cache.vibe._session is None
    assert cache.warm is True
    assert cache.vibe not in list(cache._all_models())


@pytest.mark.spec(_SPEC)
@pytest.mark.unit
def test_a_gpu_the_coordinator_rejects_leaves_vibe_unloaded_not_on_the_cpu() -> None:
    cache = _cache("gpu")
    assert cache.vibe is not None
    with (
        patch.object(ml_base._worker_ctx, "get_worker_context", return_value=(MagicMock(), "w1")),
        patch.object(ml_base._coordinator, "register_vram_promise", return_value=False),
        patch.object(ml_base.backend_onnx, "create_session") as create,
    ):
        cache.backbones["bb"]._session = object()
        cache.warm = True
    create.assert_not_called()
    assert cache.vibe._session is None
    assert cache.vibe.device is None
    assert cache.warm is True


@pytest.mark.spec(_SPEC)
@pytest.mark.unit
def test_a_vibe_load_failure_warns_once_and_leaves_tagging_warm(caplog: pytest.LogCaptureFixture) -> None:
    cache = _cache("cpu")
    cache.backbones["bb"]._session = object()
    with patch.object(ml_base.backend_onnx, "create_session", side_effect=RuntimeError("bad model")):
        cache.warm = True
    assert cache.warm is True
    assert cache.vibe is not None
    assert cache.vibe.device is None
    assert len([r for r in caplog.records if r.levelname == "WARNING"]) == 1


@pytest.mark.spec(_SPEC)
@pytest.mark.unit
def test_on_a_cpu_install_vibe_loads_on_the_cpu_and_unloading_drops_it() -> None:
    cache = _cache("cpu")
    cache.backbones["bb"]._session = object()
    with patch.object(ml_base.backend_onnx, "create_session", return_value=SimpleNamespace()):
        cache.warm = True
    assert cache.vibe is not None
    assert cache.vibe.device == "cpu"
    cache.warm = False
    assert cache.vibe._session is None
    assert cache.vibe.device is None


@pytest.mark.spec(_SPEC)
@pytest.mark.unit
def test_a_device_change_reloads_vibe_without_a_cpu_copy_when_the_gpu_is_full() -> None:
    cache = _cache("cpu")
    cache.backbones["bb"]._session = object()
    cache.backbones["bb"].device = "cpu"
    assert cache.vibe is not None
    with patch.object(ml_base.backend_onnx, "create_session", return_value=SimpleNamespace()):
        cache.warm = True
    assert cache.vibe.device == "cpu"
    with (
        patch.object(ml_base._worker_ctx, "get_worker_context", return_value=(MagicMock(), "w1")),
        patch.object(ml_base._coordinator, "register_vram_promise", return_value=False),
        patch.object(ml_base._coordinator, "release_vram_promise") as release,
        patch.object(ml_base.backend_onnx, "create_session", return_value=SimpleNamespace()),
    ):
        cache.device = "gpu"
    assert cache.vibe.device is None
    assert cache.vibe._session is None
    release.assert_not_called()  # a rejected promise was never registered


@pytest.mark.spec(_SPEC)
@pytest.mark.unit
def test_a_broken_vibe_config_leaves_the_cache_without_vibe_and_tagging_on(tmp_path: Path) -> None:
    """An empty ``config.json`` next to every other vibe file: discovery still succeeds, with no vibe model."""
    root = tmp_path / "vibe"
    root.mkdir()
    for name in ("audio_encoder.onnx", "text_encoder_int8.onnx", "tokenizer.json", "text_encoder_int8.onnx.data"):
        (root / name).write_bytes(b"x")
    (root / "config.json").write_text("", encoding="utf-8")
    (root / "manifest.json").write_text('{"files": {"a": "1"}}', encoding="utf-8")
    cache = ONNXModelCache(str(tmp_path), "cpu")  # type: ignore[arg-type]
    with (
        patch("nomarr.components.ml.onnx.ml_cache.discover_backbone_models", return_value=[]),
        patch("nomarr.components.ml.onnx.ml_cache.discover_head_models_no_db", return_value=[]),
        patch.object(ONNXModelCache, "_discover_pipelines"),
    ):
        cache._discover()
    assert cache.vibe is None
