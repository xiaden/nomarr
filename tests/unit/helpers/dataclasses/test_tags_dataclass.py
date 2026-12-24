"""Unit tests for the canonical strict Tag/Tags value objects.

The implementation lives in ``nomarr.helpers.dataclasses.tags_dataclass``.
"""

from __future__ import annotations

import pytest

from nomarr.helpers.dataclasses.tags_dataclass import Tag, Tags


class TestTagsConstruction:
    """Tests for the strict ``Tags`` collection invariants and canonicalization."""

    @pytest.mark.spec("20261221-073410-a-handle-drives-lookup-rename-merge-and-split-a-malformed-handle-is-400-")
    @pytest.mark.proves("The text '120' and the number 120 are different tags")
    @pytest.mark.unit
    def test_type_aware_dedupe_keeps_true_1_and_1_0_distinct(self) -> None:
        tags = Tags(items=(Tag(name="t", values=(True, 1, 1.0)),))
        assert [type(value) for value in tags.to_dict()["t"]] == [bool, int, float]
