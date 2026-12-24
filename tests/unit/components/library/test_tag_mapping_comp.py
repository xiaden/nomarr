"""Tests for the library-layer row-to-FileTag mapper.

Pins the library ownership rule: ``tag_mapping_comp`` is the single
row-to-``FileTag`` projection, defining key/value, numeric-vs-string type
classification, and Nomarr-namespace classification in one place.
"""

from __future__ import annotations

import pytest

from nomarr.components.library.tag_mapping_comp import file_tag_from_tag_row


class TestFileTagFromTagRow:
    @pytest.mark.spec("20261221-101950-tags-in-the-nom-namespace-belong-to-nomarr-and-are-not-user-editable")
    @pytest.mark.proves("Tags in the nom namespace belong to Nomarr")
    def test_nomarr_namespace_marks_is_nomarr(self) -> None:
        tag = file_tag_from_tag_row({"name": "nom:mood", "value": "calm", "namespace": "nom"})
        assert tag.is_nomarr is True

    @pytest.mark.spec("20261221-101950-tags-in-the-nom-namespace-belong-to-nomarr-and-are-not-user-editable")
    @pytest.mark.proves("Tags in the nom namespace belong to Nomarr")
    def test_missing_namespace_is_not_nomarr(self) -> None:
        tag = file_tag_from_tag_row({"name": "genre", "value": "rock"})
        assert tag.is_nomarr is False
