"""The model-output map is read once per database and reused, re-read after 5 minutes.

analysis read the map from the database for every song (~6 ms each). It changes only when models are
registered.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

import nomarr.components.ml.inference.ml_output_stream_store_comp as store


@pytest.mark.unit
def test_the_map_is_read_once_then_reused_until_it_is_five_minutes_old() -> None:
    db = MagicMock()
    db.ml.model_output_index_map.side_effect = [{"a.onnx": {0: "o0"}}, {"a.onnx": {0: "o0", 1: "o1"}}]
    clock = [1000.0]
    with patch.object(store, "internal_s", lambda: SimpleNamespace(value=clock[0])):
        first = store.cached_model_output_index_map(db)
        clock[0] += 299
        again = store.cached_model_output_index_map(db)
        clock[0] += 2
        later = store.cached_model_output_index_map(db)

    assert first == again == {"a.onnx": {0: "o0"}}
    assert later == {"a.onnx": {0: "o0", 1: "o1"}}
    assert db.ml.model_output_index_map.call_count == 2


@pytest.mark.unit
def test_each_database_has_its_own_map() -> None:
    one, two = MagicMock(), MagicMock()
    one.ml.model_output_index_map.return_value = {"one": {}}
    two.ml.model_output_index_map.return_value = {"two": {}}
    assert store.cached_model_output_index_map(one) == {"one": {}}
    assert store.cached_model_output_index_map(two) == {"two": {}}
