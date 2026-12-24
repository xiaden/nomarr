"""The audio graph build refuses what it cannot check and never leaves a manifest that claims a rewrite that did not happen."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from types import ModuleType

ROOT = Path(__file__).resolve().parents[3]


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / "tools" / f"{name}.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# The rewrite itself runs on a small hand-built graph with the same block as the published one. It needs onnx,
# which the shared dev environment does not have; the image build (and any environment with onnx) runs these.


def _need_onnx() -> None:
    """Skip without onnx; tests/unit/components/ml/onnx is a package of ours that can take the name ``onnx`` in a wide run."""
    onnx = pytest.importorskip("onnx")
    if not hasattr(onnx, "helper"):
        pytest.skip("the onnx package is not installed (a test package of the same name was found)")


def _tiny_graph(*, stfts: int = 1, window_length: int = 64, onesided: int = 1, extra_reader: bool = False) -> bytes:
    """audio_32k [B, N] -> the published block (Unsqueeze, STFT, Transpose, Gather, Pow, Gather, Pow, Add) -> out."""
    import numpy as np
    from onnx import TensorProto, helper, numpy_helper

    frame = 64
    window = np.hanning(window_length).astype(np.float32)
    init = [
        numpy_helper.from_array(np.array([-1], np.int64), "axes"),
        numpy_helper.from_array(np.array(16, np.int64), "hop"),
        numpy_helper.from_array(window, "window"),
        numpy_helper.from_array(np.array(frame, np.int64), "frame"),
        numpy_helper.from_array(np.array(0, np.int64), "i0"),
        numpy_helper.from_array(np.array(1, np.int64), "i1"),
        numpy_helper.from_array(np.array(2.0, np.float32), "two"),
        numpy_helper.from_array(np.array(7.0, np.float32), "unused"),
    ]
    nodes = [
        helper.make_node("Unsqueeze", ["audio_32k", "axes"], ["x"]),
        helper.make_node("STFT", ["x", "hop", "window", "frame"], ["spec"], onesided=onesided),
        helper.make_node("Transpose", ["spec"], ["t"], perm=[0, 3, 2, 1]),
        helper.make_node("Gather", ["t", "i0"], ["re"], axis=1),
        helper.make_node("Pow", ["re", "two"], ["re2"]),
        helper.make_node("Gather", ["t", "i1"], ["im"], axis=1),
        helper.make_node("Pow", ["im", "two"], ["im2"]),
        helper.make_node("Add", ["re2", "im2"], ["power"]),
    ]
    outputs = ["power"]
    if extra_reader:
        nodes.append(helper.make_node("Identity", ["re"], ["leak"]))
        outputs.append("leak")
    if stfts == 2:
        nodes.append(helper.make_node("STFT", ["x", "hop", "window", "frame"], ["spec2"]))
        outputs.append("spec2")
    graph = helper.make_graph(
        nodes,
        "tiny",
        [helper.make_tensor_value_info("audio_32k", TensorProto.FLOAT, ["b", "n"])],
        [
            helper.make_tensor_value_info(
                name, TensorProto.FLOAT, ["a", "b", "c", "d"] if name == "spec2" else ["a", "b", "c"]
            )
            for name in outputs
        ],
        init,
    )
    model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 18)])
    model.ir_version = 9
    return model.SerializeToString()


def _signals(monkeypatch: pytest.MonkeyPatch, script: ModuleType) -> None:
    """Short test signals, so the tiny graph is checked in a moment."""
    import numpy as np

    rng = np.random.default_rng(1)
    monkeypatch.setattr(script, "_test_signals", lambda: [rng.normal(0, 0.1, (3, 2000)).astype(np.float32)])


@pytest.mark.spec("20261224-111124-the-vibe-model-s-audio-graph-is-rewritten-for-the-gpu-at-image-build-and")
@pytest.mark.proves("The image build rewrites the STFT step of the audio graph as a convolution")
@pytest.mark.unit
def test_the_stft_block_becomes_a_conv_that_gives_the_same_numbers(monkeypatch: pytest.MonkeyPatch) -> None:
    """No STFT is left, the unused constant is dropped, and the check against the original passes."""
    _need_onnx()
    pytest.importorskip("onnxruntime")
    script = _load("build_vibe_graph")
    _signals(monkeypatch, script)
    original = _tiny_graph()
    model = script._load(original)
    script.rewrite_graph(model)
    ops = [n.op_type for n in model.graph.node]
    assert "STFT" not in ops
    assert "Conv" in ops
    assert "unused" not in [i.name for i in model.graph.initializer]
    assert script._is_rewritten(model)
    assert script.verify(original, model.SerializeToString()).startswith("lowest cosine 1.0")


@pytest.mark.spec("20261224-111124-the-vibe-model-s-audio-graph-is-rewritten-for-the-gpu-at-image-build-and")
@pytest.mark.proves("A rewritten graph whose vectors differ from the original's fails the build.")
@pytest.mark.unit
def test_a_rewrite_that_differs_from_the_original_fails_the_build(monkeypatch: pytest.MonkeyPatch) -> None:
    """The mutation gate: a kernel that is wrong makes the cosine check exit instead of writing the graph."""
    _need_onnx()
    pytest.importorskip("onnxruntime")
    import numpy as np
    from onnx import numpy_helper

    script = _load("build_vibe_graph")
    _signals(monkeypatch, script)
    original = _tiny_graph()
    model = script._load(original)
    script.rewrite_graph(model)
    weight = next(i for i in model.graph.initializer if i.name == script.DFT_WEIGHT)
    broken = numpy_helper.to_array(weight).copy()
    broken[:, :, ::2] = 0.0
    weight.CopyFrom(numpy_helper.from_array(broken, script.DFT_WEIGHT))
    assert isinstance(broken, np.ndarray)
    with pytest.raises(SystemExit, match="rewritten graph differs"):
        script.verify(original, model.SerializeToString())
