"""Graph rewrites that make the shipped backbones run faster on the GPU, with the same results.

Measured on the RTX 5080 with outputs kept on the GPU (32-patch calls): musicnn takes 21.4 ms, and its two
remaining time convolutions alone take 9.1 ms (conv2d_2: 51 filters of 128x1, 6.8 ms; conv2d_4: 51 of 32x1,
2.3 ms) for ~10 GFLOP of work. They convolve one input channel with a kernel that spans only time, a shape
cuDNN handles badly. scripts/tools/patch_musicnn_conv.py already rewrote the third (conv2d_3, 64x1) for
Turing; this is that rewrite for any such Conv:

    Conv(x [N,1,T,F], W [O,1,K,1], pads time (a, b))
    = Pad time -> gather the K-frame window of every output step -> MatMul [K, O] -> + bias
      -> back to [N, O, T', F]

The same sums, as one dense matrix product, so float32 results match to rounding.
"""

from __future__ import annotations

import numpy as np
import onnx
from onnx import helper, numpy_helper, shape_inference


def _attrs(node: onnx.NodeProto) -> dict[str, object]:
    return {a.name: helper.get_attribute_value(a) for a in node.attribute}


def _shapes(model: onnx.ModelProto, batch: int) -> dict[str, list[int]]:
    probe = onnx.ModelProto()
    probe.CopyFrom(model)
    for value in probe.graph.input:
        dims = value.type.tensor_type.shape.dim
        if dims and not dims[0].dim_value:
            dims[0].dim_value = batch
    inferred = shape_inference.infer_shapes(probe)
    out = {}
    for v in [*inferred.graph.value_info, *inferred.graph.input]:
        out[v.name] = [d.dim_value for d in v.type.tensor_type.shape.dim]
    return out


def is_time_conv(node: onnx.NodeProto, inits: dict[str, np.ndarray]) -> bool:
    """A Conv over one input channel whose kernel spans only time (W [O, 1, K, 1]), stride 1."""
    if node.op_type != "Conv" or len(node.input) < 2 or node.input[1] not in inits:
        return False
    w = inits[node.input[1]]
    attrs = _attrs(node)
    plain = all(v == 1 for v in attrs.get("strides", [1, 1])) and all(v == 1 for v in attrs.get("dilations", [1, 1]))
    pads = list(attrs.get("pads", [0, 0, 0, 0]))
    return (
        w.ndim == 4
        and w.shape[1] == 1
        and w.shape[3] == 1
        and w.shape[2] > 1
        and plain
        and attrs.get("group", 1) == 1
        and pads[1] == 0
        and pads[3] == 0
    )


def rewrite_time_convs(model: onnx.ModelProto) -> tuple[onnx.ModelProto, list[str]]:
    """Replace every time Conv (see :func:`is_time_conv`) with Pad + Gather + MatMul."""
    graph = model.graph
    inits = {i.name: numpy_helper.to_array(i) for i in graph.initializer}
    shapes = _shapes(model, batch=1)
    new_nodes: list[onnx.NodeProto] = []
    rewritten: list[str] = []
    for node in graph.node:
        if not is_time_conv(node, inits) or node.input[0] not in shapes:
            new_nodes.append(node)
            continue
        _, channels, time_in, freq = shapes[node.input[0]]
        if channels != 1 or not time_in or not freq:
            new_nodes.append(node)
            continue
        w = inits[node.input[1]]
        bias = inits.get(node.input[2]) if len(node.input) > 2 and node.input[2] else None
        out_ch, _, kernel, _ = w.shape
        pad_a, _, pad_b, _ = list(_attrs(node).get("pads", [0, 0, 0, 0]))
        padded = time_in + pad_a + pad_b
        steps = padded - kernel + 1
        p = (node.name or node.output[0]).replace("/", "_").replace(":", "_") + "_tmm"
        consts = {
            f"{p}_pads": np.array([0, 0, pad_a, 0, 0, 0, pad_b, 0], dtype=np.int64),
            f"{p}_shape0": np.array([0, padded, freq], dtype=np.int64),
            f"{p}_idx": (np.arange(steps)[:, None] + np.arange(kernel)[None, :]).reshape(-1).astype(np.int64),
            f"{p}_shape1": np.array([0, steps, kernel, freq], dtype=np.int64),
            f"{p}_W": w.reshape(out_ch, kernel).T.astype(np.float32),  # [K, O]
        }
        nodes = [
            helper.make_node("Pad", [node.input[0], f"{p}_pads"], [f"{p}_pad"]),
            helper.make_node("Reshape", [f"{p}_pad", f"{p}_shape0"], [f"{p}_r0"]),  # [N, padded, F]
            helper.make_node("Gather", [f"{p}_r0", f"{p}_idx"], [f"{p}_g"], axis=1),  # [N, steps*K, F]
            helper.make_node("Reshape", [f"{p}_g", f"{p}_shape1"], [f"{p}_r1"]),  # [N, steps, K, F]
            helper.make_node("Transpose", [f"{p}_r1"], [f"{p}_t"], perm=[0, 3, 1, 2]),  # [N, F, steps, K]
            helper.make_node("MatMul", [f"{p}_t", f"{p}_W"], [f"{p}_mm"]),  # [N, F, steps, O]
        ]
        last = f"{p}_mm"
        if bias is not None:
            consts[f"{p}_B"] = bias.reshape(1, 1, 1, out_ch).astype(np.float32)
            nodes.append(helper.make_node("Add", [last, f"{p}_B"], [f"{p}_add"]))
            last = f"{p}_add"
        nodes.append(helper.make_node("Transpose", [last], [node.output[0]], perm=[0, 3, 2, 1]))  # [N, O, steps, F]
        graph.initializer.extend(numpy_helper.from_array(v, k) for k, v in consts.items())
        new_nodes.extend(nodes)
        rewritten.append(f"{node.name} (W {list(w.shape)})")
    del graph.node[:]
    graph.node.extend(new_nodes)
    used = {i for n in graph.node for i in n.input}
    keep = [i for i in graph.initializer if i.name in used]
    del graph.initializer[:]
    graph.initializer.extend(keep)
    onnx.checker.check_model(model)
    return model, rewritten


def topological_sort(model: onnx.ModelProto) -> onnx.ModelProto:
    """Reorder nodes so every input is produced before it is used (ONNX requires it).

    onnxruntime's float16 converter appends the casts it inserts at the graph's inputs to
    the end of the node list.
    """
    graph = model.graph
    ready = {i.name for i in graph.input} | {i.name for i in graph.initializer} | {""}
    pending = list(graph.node)
    ordered: list[onnx.NodeProto] = []
    while pending:
        progress = [n for n in pending if all(i in ready for i in n.input)]
        if not progress:
            raise ValueError(f"graph has a cycle or a missing input near {pending[0].name!r}")
        for node in progress:
            ordered.append(node)
            ready.update(node.output)
        pending = [n for n in pending if n not in progress]
    del graph.node[:]
    graph.node.extend(ordered)
    return model
