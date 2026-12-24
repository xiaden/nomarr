"""The library map's columns are compact and keep every position to well under a pixel."""

from __future__ import annotations

import base64

import numpy as np
import pytest

from nomarr.helpers.constants.library_map import COORDINATE_LEVELS
from nomarr.helpers.library_map_codec_helper import dequantise_column, encode_bytes, quantise_column


@pytest.mark.spec("20261223-055500-the-map-s-points-are-served-as-compact-columnar-data-and-hover-and-click")
@pytest.mark.unit
@pytest.mark.proves("the x and y of every point as two little-endian uint16 columns in base64")
def test_a_coordinate_column_round_trips_within_one_level() -> None:
    values = np.random.default_rng(1).random(1000).astype(np.float32)

    back = dequantise_column(quantise_column(values))

    assert np.abs(back - values).max() <= 0.5 / COORDINATE_LEVELS + 1e-6


@pytest.mark.spec("20261223-055500-the-map-s-points-are-served-as-compact-columnar-data-and-hover-and-click")
@pytest.mark.unit
@pytest.mark.proves("so 46,500 songs cost under 300 KB")
def test_a_coordinate_costs_two_bytes_and_a_colour_one() -> None:
    column = np.zeros(46_500, dtype=np.float32)

    assert len(base64.b64decode(quantise_column(column))) == 2 * 46_500
    assert len(base64.b64decode(encode_bytes(np.zeros(46_500, dtype=np.uint8)))) == 46_500
