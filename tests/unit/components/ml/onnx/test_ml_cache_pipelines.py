"""The model cache loads a backbone's fused graph instead of the backbone and its heads.

One session per backbone instead of 1 + heads. The heads' metadata stays (decisions need labels and
thresholds) but their sessions are not loaded. On the CPU the separate models run (the graphs are
built for the GPU). A graph that fails is dropped and the separate models are loaded.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from nomarr.components.ml.onnx import ml_base, ml_cache
from nomarr.components.ml.onnx.ml_base import VramFitError
from nomarr.components.ml.onnx.ml_cache import ONNXModelCache
from nomarr.components.ml.onnx.ml_pipeline import ONNXPipelineModel
from nomarr.components.ml.onnx.ml_pipeline_manifest import PipelineManifest


def _cache(device: str) -> ONNXModelCache:
    cache = ONNXModelCache("/models", device)  # type: ignore[arg-type]
    cache.backbones = {"musicnn": MagicMock(name="backbone", _session=None)}
    cache.heads = {
        "musicnn": [
            MagicMock(name=f"head-{s}", meta=SimpleNamespace(model_stem=s), _session=None) for s in ("happy", "sad")
        ]
    }
    return cache


def _manifest(heads: tuple[str, ...]) -> tuple[PipelineManifest, str]:
    return PipelineManifest("musicnn", "/models/musicnn/pipeline/p.onnx", heads), "ok"


@pytest.mark.spec("20261221-073411-on-the-gpu-a-backbone-runs-through-a-fused-graph-only-if-its-manifest-li")
@pytest.mark.proves("On the GPU a backbone and its heads run as one fused graph")
@pytest.mark.unit
def test_on_the_gpu_the_graph_replaces_the_backbone_and_heads_it_covers() -> None:
    cache = _cache("gpu")
    with patch.object(ml_cache, "load_pipeline_manifest", return_value=_manifest(("happy", "sad"))):
        cache._discover_pipelines()
    models: list[Any] = list(cache._all_models())
    assert list(cache.pipelines) == ["musicnn"]
    assert models == [cache.pipelines["musicnn"]]


@pytest.mark.spec("20261222-034757-a-fused-graph-runs-only-with-the-exact-model-files-and-heads-it-was-buil")
@pytest.mark.proves("it covers every head the cache runs")
@pytest.mark.unit
def test_a_graph_missing_a_head_this_cache_runs_is_not_used() -> None:
    cache = _cache("gpu")
    with patch.object(ml_cache, "load_pipeline_manifest", return_value=_manifest(("happy",))):
        cache._discover_pipelines()
    assert cache.pipelines == {}
    assert len(list(cache._all_models())) == 3


@pytest.mark.spec("20261221-073411-on-the-gpu-a-backbone-runs-through-a-fused-graph-only-if-its-manifest-li")
@pytest.mark.proves("the CPU never uses one")
@pytest.mark.unit
def test_the_cpu_keeps_the_separate_models() -> None:
    cache = _cache("cpu")
    with patch.object(ml_cache, "load_pipeline_manifest", return_value=_manifest(("happy", "sad"))) as load:
        cache._discover_pipelines()
    load.assert_not_called()
    assert cache.pipelines == {}


@pytest.mark.spec("20261221-073411-a-failing-fused-graph-falls-back-to-the-separate-models-for-the-same-son")
@pytest.mark.proves(
    "A fused graph that fails on a song is dropped, and that song runs again through the separate models"
)
@pytest.mark.unit
def test_dropping_a_failed_graph_loads_the_separate_models() -> None:
    cache = _cache("gpu")
    with patch.object(ml_cache, "load_pipeline_manifest", return_value=_manifest(("happy", "sad"))):
        cache._discover_pipelines()
    pipeline = cache.pipelines["musicnn"]
    with patch.object(pipeline, "unload") as unload:
        cache.drop_pipeline("musicnn")
    unload.assert_called_once()
    assert cache.pipelines == {}
    assert cache.backbones["musicnn"].device == "gpu"
    assert all(h.device == "gpu" for h in cache.heads["musicnn"])
    assert len(list(cache._all_models())) == 3


@pytest.mark.spec("20261222-034757-a-fused-graph-runs-only-with-the-exact-model-files-and-heads-it-was-buil")
@pytest.mark.proves("Otherwise, or when it fails on a song, the separate models run.")
@pytest.mark.unit
@pytest.mark.parametrize("error", [VramFitError("no room"), RuntimeError("bad graph")])
def test_a_graph_the_gpu_cannot_take_is_replaced_by_the_separate_models(error: Exception) -> None:
    cache = _cache("gpu")
    with patch.object(ml_cache, "load_pipeline_manifest", return_value=_manifest(("happy", "sad"))):
        cache._discover_pipelines()
    with patch.object(ONNXPipelineModel, "load", side_effect=error) as load:
        cache.warm = True
    load.assert_called_once_with("gpu")  # never on the CPU
    assert cache.pipelines == {}
    assert cache.backbones["musicnn"].device == "gpu"


@pytest.mark.spec("20261221-073411-on-the-gpu-a-backbone-runs-through-a-fused-graph-only-if-its-manifest-li")
@pytest.mark.proves("the CPU never uses one")
@pytest.mark.unit
@pytest.mark.parametrize("requested", [None, 1 << 30])
def test_a_graph_that_runs_out_of_gpu_memory_raises_instead_of_moving_to_the_cpu(requested: int | None) -> None:
    graph = ONNXPipelineModel(_manifest(("happy",))[0])
    graph._session, graph._device = MagicMock(), "gpu"
    with (
        patch.object(graph, "_run", side_effect=RuntimeError("CUDA out of memory")),
        patch.object(graph, "load", side_effect=VramFitError("no room")) as load,
        patch.object(ml_base, "parse_oom_requested_bytes", return_value=requested),
        patch.object(ml_base, "is_gpu_resource_error", return_value=True),
        patch.object(ml_base._worker_ctx, "get_worker_context", return_value=(MagicMock(), "w1")),
        pytest.raises((RuntimeError, VramFitError)),
    ):
        graph.run(np.zeros(1, dtype=np.float32))
    assert "cpu" not in [call.args[0] for call in load.call_args_list]
    assert graph.device is None


@pytest.mark.spec("20261223-201016-models-that-went-to-the-cpu-for-lack-of-gpu-memory-go-back-to-the-gpu-wh")
@pytest.mark.proves("Models that went to the CPU for lack of GPU memory go back when there is room")
@pytest.mark.unit
def test_a_graph_that_was_given_up_needs_only_what_its_separate_models_do_not_hold() -> None:
    """Loading anew frees the separate models first; counting them as taken would keep the graph off the GPU."""

    def model(limit_mb: int, device: str | None, spilled: bool) -> SimpleNamespace:
        return SimpleNamespace(gpu_limit_bytes=limit_mb * 1024 * 1024, device=device, spilled=spilled)

    cache = ml_cache.ONNXModelCache("/models", "gpu")
    backbone = model(900, "gpu", spilled=False)
    cache.backbones = {"musicnn": backbone}  # type: ignore[dict-item]
    assert cache.gpu_return_need_mb() is None

    cache._spilled_pipelines = {"musicnn": model(1700, None, spilled=True)}  # type: ignore[dict-item]
    assert cache.gpu_return_need_mb() == 1700 - 900
    backbone.device, backbone.spilled = "cpu", True  # it had no room either; the graph still replaces it
    assert cache.gpu_return_need_mb() == 1700
    cache.vibe = model(500, None, spilled=True)  # type: ignore[assignment]
    assert cache.gpu_return_need_mb() == 1700 + 500
