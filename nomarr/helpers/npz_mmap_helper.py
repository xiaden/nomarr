"""Memory-map one array stored uncompressed inside an ``.npz`` file.

``np.load(..., mmap_mode="r")`` ignores ``mmap_mode`` for ``.npz`` archives and reads
every member into RAM. ``np.savez`` stores members uncompressed, so a member's ``.npy``
bytes sit contiguously in the zip file and can be mapped where they lie: the page cache
holds what is read, and the process keeps no private copy. Compressed members (from
``np.savez_compressed``) cannot be mapped and are read normally.
"""

from __future__ import annotations

import json
import struct
import zipfile
from typing import TYPE_CHECKING, Any

import numpy as np

if TYPE_CHECKING:
    from pathlib import Path

_LOCAL_HEADER_SIZE = 30  # fixed part of a zip local file header


def read_npz_meta(path: Path) -> dict[str, Any] | None:
    """The JSON ``meta`` member of a cache ``.npz`` (only that member is read), or ``None`` if unreadable."""
    try:
        with np.load(path, allow_pickle=False) as data:
            meta = json.loads(str(data["meta"]))
    except (OSError, ValueError, KeyError, zipfile.BadZipFile):
        return None
    return meta if isinstance(meta, dict) else None


def npz_member(path: Path, name: str) -> np.ndarray:
    """Member *name* of the ``.npz`` at *path*: memory-mapped read-only when stored, else loaded.

    Object arrays are refused (``ValueError``): caches hold no pickled data.
    """
    with zipfile.ZipFile(path) as archive:
        info = archive.getinfo(f"{name}.npy")
    if info.compress_type != zipfile.ZIP_STORED:
        with np.load(path) as data:
            return np.asarray(data[name])
    with path.open("rb") as handle:
        handle.seek(info.header_offset)
        local = handle.read(_LOCAL_HEADER_SIZE)
        name_len, extra_len = struct.unpack("<HH", local[26:30])
        handle.seek(info.header_offset + _LOCAL_HEADER_SIZE + name_len + extra_len)
        version = np.lib.format.read_magic(handle)
        if version == (1, 0):
            shape, fortran, dtype = np.lib.format.read_array_header_1_0(handle)
        else:
            shape, fortran, dtype = np.lib.format.read_array_header_2_0(handle)
        offset = handle.tell()
    if dtype.hasobject:
        msg = f"{name} in {path.name} holds Python objects and cannot be memory-mapped"
        raise ValueError(msg)
    return np.memmap(path, dtype=dtype, mode="r", shape=shape, offset=offset, order="F" if fortran else "C")
