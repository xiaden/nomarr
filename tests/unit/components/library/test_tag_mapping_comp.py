"""Tests for the library-layer row-to-FileTag mapper.

Pins the library ownership rule: ``tag_mapping_comp`` is the single
row-to-``FileTag`` projection, defining key/value, numeric-vs-string type
classification, and Nomarr-namespace classification in one place.
"""

from __future__ import annotations

import pytest

from nomarr.components.library.tag_mapping_comp import file_tag_from_tag_row, is_numeric_tag_value


class TestFileTagFromTagRow:
    @pytest.mark.spec("20261221-073412-each-tag-value-is-projected-with-its-type-and-a-nomarr-flag")
    @pytest.mark.proves('integer and float values have tag_type "float"')
    def test_float_value_maps_to_float(self) -> None:
        tag = file_tag_from_tag_row({"name": "bpm", "value": 98.5})
        assert tag.tag_type == "float"

    @pytest.mark.spec("20261221-073412-each-tag-value-is-projected-with-its-type-and-a-nomarr-flag")
    @pytest.mark.proves('text and boolean values "string" (boolean "True"/"False"')
    def test_boolean_value_maps_to_string(self) -> None:
        tag = file_tag_from_tag_row({"name": "explicit", "value": True})
        assert tag.value == "True"
        assert tag.tag_type == "string"

    @pytest.mark.spec("20261221-073412-each-tag-value-is-projected-with-its-type-and-a-nomarr-flag")
    @pytest.mark.proves('a tag is Nomarr\'s only when its namespace is "nom"')
    def test_nomarr_namespace_marks_is_nomarr(self) -> None:
        tag = file_tag_from_tag_row({"name": "nom:mood", "value": "calm", "namespace": "nom"})
        assert tag.is_nomarr is True

    @pytest.mark.spec("20261221-073412-each-tag-value-is-projected-with-its-type-and-a-nomarr-flag")
    @pytest.mark.proves("no namespace means not Nomarr")
    def test_missing_namespace_is_not_nomarr(self) -> None:
        tag = file_tag_from_tag_row({"name": "genre", "value": "rock"})
        assert tag.is_nomarr is False


class TestIsNumericTagValue:
    @pytest.mark.spec("20261221-073412-each-tag-value-is-projected-with-its-type-and-a-nomarr-flag")
    @pytest.mark.proves("booleans are never numeric")
    def test_bool_is_not_numeric(self) -> None:
        assert not is_numeric_tag_value(True)
        assert not is_numeric_tag_value(False)
