"""The audio graph build refuses what it cannot check and never leaves a manifest that claims a rewrite that did not happen."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    import io
    from types import ModuleType

ROOT = Path(__file__).resolve().parents[3]
SPEC = "20261223-060106-the-vibe-model-is-packaged-by-a-pinned-hash-checked-download-at-image-bu"


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / "tools" / f"{name}.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _folder(tmp_path: Path, manifest: dict[str, object] | None, audio: bytes = b"audio") -> Path:
    vibe = tmp_path / "vibe"
    vibe.mkdir()
    (vibe / "audio_encoder.onnx").write_bytes(audio)
    if manifest is not None:
        (vibe / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return vibe


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_the_build_needs_a_fetched_folder(tmp_path: Path) -> None:
    """No manifest, or one that does not list the audio file, stops the build before anything is read or written."""
    script = _load("build_vibe_graph")
    vibe = _folder(tmp_path, None)
    with pytest.raises(SystemExit, match=r"run fetch_vibe_model\.py first"):
        script.main(["build", str(tmp_path)])
    (vibe / "manifest.json").write_text(json.dumps({"files": {"other": "1"}}), encoding="utf-8")
    with pytest.raises(SystemExit, match=r"does not list audio_encoder\.onnx"):
        script.main(["build", str(tmp_path)])
    assert (vibe / "audio_encoder.onnx").read_bytes() == b"audio"


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_a_manifest_that_claims_a_rewrite_the_file_does_not_have_is_refused(tmp_path: Path) -> None:
    """The entry with the downloaded file still in place means a wrong folder; nothing is changed."""
    script = _load("build_vibe_graph")
    sha = hashlib.sha256(b"audio").hexdigest()
    manifest = {"files": {"audio_encoder.onnx": sha}, "audio_graph": script.AUDIO_GRAPH}
    vibe = _folder(tmp_path, manifest)
    with pytest.raises(SystemExit, match="delete the folder"):
        script.main(["build", str(tmp_path)])
    assert json.loads((vibe / "manifest.json").read_text(encoding="utf-8")) == manifest
    assert (vibe / "audio_encoder.onnx").read_bytes() == b"audio"


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_the_manifest_entry_is_written_atomically_and_keeps_the_pinned_hashes(tmp_path: Path) -> None:
    """The entry is added to the existing manifest (files untouched, so the model tag follows the download)."""
    script = _load("build_vibe_graph")
    manifest_path = tmp_path / "manifest.json"
    manifest = {"files": {"audio_encoder.onnx": "1"}, "revision": "r"}
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    script._record(manifest_path, manifest)
    written = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert written == {**manifest, "audio_graph": {"rewrite": "stft-as-conv", "version": 1}}
    assert [p.name for p in tmp_path.iterdir()] == ["manifest.json"]


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_a_failed_atomic_write_leaves_no_part_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """If the rename fails, the ``.part`` file goes and the old file stays."""
    script = _load("build_vibe_graph")
    target = tmp_path / "audio_encoder.onnx"
    target.write_bytes(b"old")

    def _boom(_self: Path, _target: Path) -> Path:
        msg = "disk full"
        raise OSError(msg)

    monkeypatch.setattr(Path, "replace", _boom)
    with pytest.raises(OSError, match="disk full"):
        script._write_atomically(target, b"new")
    assert [p.name for p in tmp_path.iterdir()] == ["audio_encoder.onnx"]
    assert target.read_bytes() == b"old"


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_fetch_leaves_a_built_folder_alone_and_fetches_again_when_the_pin_moved(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Fetching after the build must not download the rewritten audio file again; a changed manifest must."""
    fetch = _load("fetch_vibe_model")
    vibe = tmp_path / "vibe"
    vibe.mkdir()
    built = {**json.loads(fetch._manifest()), "audio_graph": {"rewrite": "stft-as-conv", "version": 1}}
    (vibe / "manifest.json").write_text(json.dumps(built), encoding="utf-8")
    (vibe / "audio_encoder.onnx").write_bytes(b"rewritten")
    calls: list[str] = []

    def _urlopen(url: str, **_k: object) -> io.BytesIO:
        calls.append(url)
        msg = "stop"
        raise OSError(msg)

    monkeypatch.setattr(fetch.urllib.request, "urlopen", _urlopen)
    fetch.main(["fetch", str(tmp_path)])
    assert calls == []
    assert json.loads((vibe / "manifest.json").read_text(encoding="utf-8")) == built
    built["revision"] = "an-older-pin"
    (vibe / "manifest.json").write_text(json.dumps(built), encoding="utf-8")
    with pytest.raises(OSError, match="stop"):
        fetch.main(["fetch", str(tmp_path)])
    assert len(calls) == 1
    assert not (vibe / "manifest.json").exists()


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


@pytest.mark.spec(SPEC)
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


@pytest.mark.spec(SPEC)
@pytest.mark.unit
@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"stfts": 2}, "exactly one STFT"),
        ({"extra_reader": True}, "reads a tensor inside the STFT block"),
        ({"window_length": 32}, "window has 32 samples"),
        ({"onesided": 0}, "not one-sided"),
    ],
)
def test_a_graph_that_is_not_the_expected_one_is_refused(kwargs: dict[str, int | bool], message: str) -> None:
    _need_onnx()
    script = _load("build_vibe_graph")
    model = script._load(_tiny_graph(**kwargs))
    with pytest.raises(SystemExit, match=message):
        script.rewrite_graph(model)


@pytest.mark.spec(SPEC)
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


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_a_build_rewrites_once_and_a_rerun_changes_nothing_and_a_missing_entry_is_repaired(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _need_onnx()
    pytest.importorskip("onnxruntime")
    script = _load("build_vibe_graph")
    _signals(monkeypatch, script)
    data = _tiny_graph()
    sha = hashlib.sha256(data).hexdigest()
    vibe = _folder(tmp_path, {"files": {"audio_encoder.onnx": sha}}, audio=data)

    script.main(["build", str(tmp_path)])
    built = (vibe / "audio_encoder.onnx").read_bytes()
    manifest = (vibe / "manifest.json").read_bytes()
    assert built != data
    assert json.loads(manifest) == {"files": {"audio_encoder.onnx": sha}, "audio_graph": script.AUDIO_GRAPH}

    script.main(["build", str(tmp_path)])
    assert "already rewritten" in capsys.readouterr().out
    assert (vibe / "audio_encoder.onnx").read_bytes() == built
    assert (vibe / "manifest.json").read_bytes() == manifest

    (vibe / "manifest.json").write_text(json.dumps({"files": {"audio_encoder.onnx": sha}}), encoding="utf-8")
    script.main(["build", str(tmp_path)])
    assert json.loads((vibe / "manifest.json").read_text(encoding="utf-8"))["audio_graph"] == script.AUDIO_GRAPH
    assert (vibe / "audio_encoder.onnx").read_bytes() == built
