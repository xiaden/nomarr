"""Wire format of the library map's columns: little-endian unsigned integers in base64.

x and y are unit-square floats stored as ``uint16`` (65,536 levels, a step of 0.0015% of the map: far below a
pixel), so 46,500 points cost two 93 KB columns before base64. Colours are one ``uint8`` per point.
"""

from __future__ import annotations

import base64

import numpy as np

from nomarr.helpers.constants.library_map import COORDINATE_LEVELS


def quantise_column(values: np.ndarray) -> str:
    """One unit-interval float column as base64 of little-endian ``uint16``."""
    levels = np.rint(np.clip(values, 0.0, 1.0) * COORDINATE_LEVELS).astype("<u2")
    return base64.b64encode(levels.tobytes()).decode("ascii")


def dequantise_column(encoded: str) -> np.ndarray:
    """Inverse of :func:`quantise_column` (float32 in the unit interval)."""
    levels = np.frombuffer(base64.b64decode(encoded), dtype="<u2")
    return levels.astype(np.float32) / np.float32(COORDINATE_LEVELS)


def encode_bytes(values: np.ndarray) -> str:
    """A ``uint8`` column as base64."""
    return base64.b64encode(np.ascontiguousarray(values, dtype=np.uint8).tobytes()).decode("ascii")
