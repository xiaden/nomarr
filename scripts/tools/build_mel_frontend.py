"""Build the GPU log-mel frontend: one ONNX graph that computes compute_log_mel's output.

On the CPU the log-mel took 93 ms of a song's 296 ms of analysis (scripts/diagnostics/analysis_profile.py), 67
ms of it numpy's single-threaded FFT. This graph does the same chain on the GPU:

    waveform [N] -> frames [T, fft_size] (gathered by the window's source index)
    -> x window -> DFT as two matrix products (cos, sin) -> power (|X|^2) or magnitude
    -> x mel filterbank -> x scale + shift -> max(., 1e-30) -> log / log10

The window, its source index and the filterbank are read out of Essentia by
nomarr.components.ml.audio.ml_preprocess_comp._mel_plan, the same weights the CPU path
uses, so the two must agree to float32 rounding. Frames start every hop samples while a
whole n_fft frame fits, as on the CPU.

Needs the `onnx` package, which the app does not: run it in the app image with onnx on
PYTHONPATH, e.g.
    uv pip install --target $ONNX --python-version 3.12 --no-deps onnx==1.19.1 ml_dtypes typing_extensions
    docker run --rm --entrypoint python3 -w /app \
        -e PYTHONPATH=/app:/usr/local/lib/python3/dist-packages:/onnxpkg -v $ONNX:/onnxpkg:ro \
        -v $PWD:/repo nomarr-dev:local /repo/scripts/tools/build_mel_frontend.py /repo/build_resources/models/frontend
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import onnx
from onnx import TensorProto, helper, numpy_helper

from nomarr.components.ml.audio.ml_preprocess_comp import _mel_plan, get_params, mel_frontend_name

OPSET = 17  # onnxruntime 1.26 runs 17 everywhere; nothing newer is needed


def mel_parts(backbone: str) -> tuple[list[onnx.NodeProto], list[onnx.TensorProto]]:
    """Nodes and initializers computing ``log_mel`` [frames, n_mels] from ``waveform`` [samples].

    Valid from opset 13 (Squeeze without axes, Unsqueeze with axes as an input); the
    pipeline builder reuses them inside its graphs.
    """
    params = get_params(backbone)
    plan = _mel_plan(params)
    fft_size = params.n_fft + params.zero_padding
    bins = fft_size // 2 + 1
    k = np.arange(fft_size)[:, None] * np.arange(bins)[None, :]
    angle = 2.0 * np.pi * k / fft_size
    consts = {
        "hop": np.array(params.hop_length, dtype=np.int64),
        "n_fft": np.array([params.n_fft], dtype=np.int64),
        "one": np.array([1], dtype=np.int64),
        "zero_scalar": np.array(0, dtype=np.int64),
        "one_scalar": np.array(1, dtype=np.int64),
        "source_index": plan.source_index.astype(np.int64)[None, :],
        "window": plan.window.astype(np.float32)[None, :],
        "dft_cos": np.cos(angle).astype(np.float32),
        "dft_sin": (-np.sin(angle)).astype(np.float32),
        "filterbank": plan.filterbank.astype(np.float32),
        "scale": np.array(params.post_scale, dtype=np.float32),
        "shift": np.array(params.post_shift, dtype=np.float32),
        "floor": np.array(1e-30, dtype=np.float32),
        "inv_ln10": np.array(1.0 / np.log(10.0), dtype=np.float32),
    }
    nodes = [
        # T = (N - n_fft) // hop + 1 frames, as a scalar for Range
        helper.make_node("Shape", ["waveform"], ["n"]),
        helper.make_node("Sub", ["n", "n_fft"], ["span"]),
        helper.make_node("Div", ["span", "hop"], ["steps"]),
        helper.make_node("Add", ["steps", "one"], ["t1"]),
        helper.make_node("Squeeze", ["t1"], ["t"]),
        helper.make_node("Range", ["zero_scalar", "t", "one_scalar"], ["frame_no"]),
        helper.make_node("Mul", ["frame_no", "hop"], ["starts"]),
        helper.make_node("Unsqueeze", ["starts", "axes1"], ["starts_col"]),
        helper.make_node("Add", ["starts_col", "source_index"], ["index"]),
        helper.make_node("Gather", ["waveform", "index"], ["frames"], axis=0),
        helper.make_node("Mul", ["frames", "window"], ["windowed"]),
        helper.make_node("MatMul", ["windowed", "dft_cos"], ["re"]),
        helper.make_node("MatMul", ["windowed", "dft_sin"], ["im"]),
        helper.make_node("Mul", ["re", "re"], ["re2"]),
        helper.make_node("Mul", ["im", "im"], ["im2"]),
        helper.make_node("Add", ["re2", "im2"], ["power"]),
    ]
    spectrum = "power"
    if not plan.power:
        nodes.append(helper.make_node("Sqrt", ["power"], ["magnitude"]))
        spectrum = "magnitude"
    nodes += [
        helper.make_node("MatMul", [spectrum, "filterbank"], ["mel"]),
        helper.make_node("Mul", ["mel", "scale"], ["mel_scaled"]),
        helper.make_node("Add", ["mel_scaled", "shift"], ["mel_shifted"]),
        helper.make_node("Max", ["mel_shifted", "floor"], ["mel_clipped"]),
        helper.make_node("Log", ["mel_clipped"], ["ln_mel"]),
    ]
    if params.compression == "log10":
        nodes.append(helper.make_node("Mul", ["ln_mel", "inv_ln10"], ["log_mel"]))
    elif params.compression in ("log", "ln"):
        nodes.append(helper.make_node("Identity", ["ln_mel"], ["log_mel"]))
    else:
        raise ValueError(f"unsupported compression {params.compression!r}")
    initializers = [numpy_helper.from_array(value, name) for name, value in consts.items()]
    initializers.append(numpy_helper.from_array(np.array([1], dtype=np.int64), "axes1"))
    return nodes, initializers


def build(backbone: str) -> onnx.ModelProto:
    params = get_params(backbone)
    nodes, initializers = mel_parts(backbone)
    graph = helper.make_graph(
        nodes,
        f"log_mel_{backbone}",
        [helper.make_tensor_value_info("waveform", TensorProto.FLOAT, ["samples"])],
        [helper.make_tensor_value_info("log_mel", TensorProto.FLOAT, ["frames", params.n_mels])],
        initializers,
    )
    model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", OPSET)], producer_name="nomarr")
    model.ir_version = 8
    onnx.checker.check_model(model)
    return model


def main() -> int:
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    written: dict[str, str] = {}
    for backbone in ("effnet", "musicnn"):
        name = mel_frontend_name(get_params(backbone))
        if name in written:
            print(f"{backbone}: shares {name} with {written[name]}")
            continue
        onnx.save(build(backbone), out / name)
        written[name] = backbone
        print(f"{backbone}: wrote {out / name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
