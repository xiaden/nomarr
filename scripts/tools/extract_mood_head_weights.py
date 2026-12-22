"""Extract the six musicnn mood heads' weights from their ONNX files into one small ``.npz``, with its licence.


The runtime has onnxruntime but not the ``onnx`` package, so a head's dense layers cannot be read from its
graph there. This script reads the initializers with a minimal protobuf reader (standard library and numpy
only) and writes ``mood_head_weights.npz`` next to the heads. Each mood head is
``200 -> dense 100 + ReLU -> dense 2 -> softmax``. Keys are ``<mood>:dense/kernel`` [200, 100],
``<mood>:dense/bias`` [100], ``<mood>:dense_1/kernel`` [100, 2], ``<mood>:dense_1/bias`` [2].
Beside it, ``mood_head_weights.json`` states the licence, attribution and changes (the weights are a
derived Essentia artifact, CC BY-NC-SA 4.0) and the SHA-256 of each head it was read from.

The image build runs this on the heads it ships; the files are never committed.
Usage: ``PYTHONPATH=. python scripts/tools/extract_mood_head_weights.py [heads_dir]`` (default: the bundled heads).
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import numpy as np

from nomarr.components.ml.onnx.ml_pipeline_manifest import mood_head_weights_license

MOODS = ("happy", "sad", "aggressive", "relaxed", "party", "danceable")
HEAD_FILES = {
    "happy": "mood_happy-msd-musicnn-1.onnx",
    "sad": "mood_sad-msd-musicnn-1.onnx",
    "aggressive": "mood_aggressive-msd-musicnn-1.onnx",
    "relaxed": "mood_relaxed-msd-musicnn-1.onnx",
    "party": "mood_party-msd-musicnn-1.onnx",
    "danceable": "danceability-msd-musicnn-1.onnx",
}
WEIGHTS_FILE = "mood_head_weights.npz"
NOTICE_FILE = "mood_head_weights.json"
_FLOAT = 1  # onnx TensorProto.DataType.FLOAT


def _varint(buf: bytes, pos: int) -> tuple[int, int]:
    value = shift = 0
    while True:
        byte = buf[pos]
        pos += 1
        value |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return value, pos
        shift += 7


def _fields(buf: bytes):
    """Yield ``(field number, wire type, value)`` of one protobuf message (length-delimited as bytes)."""
    pos = 0
    while pos < len(buf):
        key, pos = _varint(buf, pos)
        number, wire = key >> 3, key & 7
        if wire == 0:
            value, pos = _varint(buf, pos)
        elif wire == 2:
            size, pos = _varint(buf, pos)
            value, pos = buf[pos : pos + size], pos + size
        elif wire == 1:
            value, pos = buf[pos : pos + 8], pos + 8
        elif wire == 5:
            value, pos = buf[pos : pos + 4], pos + 4
        else:
            msg = f"unsupported protobuf wire type {wire}"
            raise ValueError(msg)
        yield number, wire, value


def _tensor(buf: bytes) -> tuple[str, np.ndarray]:
    dims: list[int] = []
    name = ""
    dtype = 0
    raw = b""
    floats: list[bytes] = []
    for number, _wire, value in _fields(buf):
        if number == 1:
            dims.append(int(value))
        elif number == 2:
            dtype = int(value)
        elif number == 8:
            name = bytes(value).decode()
        elif number == 9:
            raw = bytes(value)
        elif number == 4:
            floats.append(bytes(value))  # packed float_data
    if dtype != _FLOAT:
        msg = f"initializer {name!r} is not float32"
        raise ValueError(msg)
    data = np.frombuffer(raw or b"".join(floats), dtype="<f4")
    return name, data.reshape(dims).astype(np.float32)


def initializers(onnx_path: Path) -> dict[str, np.ndarray]:
    """Every float initializer of the model at *onnx_path*, by name."""
    result: dict[str, np.ndarray] = {}
    for number, _wire, graph in _fields(onnx_path.read_bytes()):
        if number != 7:  # ModelProto.graph
            continue
        for gnumber, _gwire, tensor in _fields(bytes(graph)):
            if gnumber == 5:  # GraphProto.initializer
                name, array = _tensor(bytes(tensor))
                result[name] = array
    return result


def head_weights_from_onnx(path: Path) -> dict[str, np.ndarray]:
    """The head's four dense parameters by short name (``dense/kernel`` ...), checked for shape."""
    inits = initializers(path)
    wanted = {
        "dense/kernel": (200, 100),
        "dense/bias": (100,),
        "dense_1/kernel": (100, 2),
        "dense_1/bias": (2,),
    }
    found: dict[str, np.ndarray] = {}
    for short, shape in wanted.items():
        matches = [a for n, a in inits.items() if n.removesuffix("/read:0").endswith(short) and a.shape == shape]
        if len(matches) != 1:
            msg = f"{path.name}: expected exactly one {short} of shape {shape}, found {len(matches)}"
            raise ValueError(msg)
        found[short] = matches[0]
    return found


def extract(heads_dir: Path) -> Path:
    """Write ``mood_head_weights.npz`` into *heads_dir* from the six mood heads there."""
    arrays: dict[str, np.ndarray] = {}
    for mood in MOODS:
        for short, array in head_weights_from_onnx(heads_dir / HEAD_FILES[mood]).items():
            arrays[f"{mood}:{short}"] = array
    out = heads_dir / WEIGHTS_FILE
    np.savez(out, **arrays)  # uncompressed, about 0.5 MB
    notice = {
        "file": WEIGHTS_FILE,
        "license": mood_head_weights_license(),
        "sources": {
            name: hashlib.sha256((heads_dir / name).read_bytes()).hexdigest() for name in sorted(HEAD_FILES.values())
        },
    }
    (heads_dir / NOTICE_FILE).write_text(json.dumps(notice, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return out


if __name__ == "__main__":
    if len(sys.argv) > 1:
        heads = Path(sys.argv[1])
    else:
        heads = Path(__file__).resolve().parents[2] / "build_resources/models/musicnn/heads/softmax"
    print(extract(heads))
