"""Tests for the persistence-layer tag row<->domain mappers.

These pin the tag-boundary contracts: row-to-domain grouping,
value-order preservation, empty-row behavior, domain rejection of
persistence-only fields, and the write-payload row shape.
"""

from __future__ import annotations

import pytest

from nomarr.persistence.mappers.tag_mapper import tags_from_tag_rows


class TestTagsFromTagRows:
    @pytest.mark.spec("20261221-011205-song-tags-read-back-in-the-order-they-were-written")
    @pytest.mark.proves("returns them in the order they were written")
    def test_preserves_value_order(self) -> None:
        rows = [
            {"name": "genre", "value": "pop"},
            {"name": "genre", "value": "rock"},
            {"name": "genre", "value": "jazz"},
        ]
        result = tags_from_tag_rows(rows)
        assert result.get_values("genre") == ("pop", "rock", "jazz")

    @pytest.mark.spec("20261221-061019-tag-values-use-one-canonical-domain-representation-with-explicit-empty-s")
    @pytest.mark.proves("neither boundary exposes persistence identifiers or row-shaped objects as domain tags")
    def test_ignores_persistence_only_fields(self) -> None:
        rows = [
            {
                "name": "genre",
                "value": "rock",
                "id": 1,
                "namespace": "nom",
                "source": "curation",
                "confidence": 0.9,
                "tier": 2,
                "created_at": 1,
                "updated_at": 2,
            },
        ]
        result = tags_from_tag_rows(rows)
        tag = result.items[0]
        assert not hasattr(tag, "namespace")
        assert not hasattr(tag, "source")
        assert not hasattr(tag, "id")
        # Removed tag metadata is not constructible on the domain Tag.
        assert not hasattr(tag, "confidence")
        assert not hasattr(tag, "tier")
        assert not hasattr(tag, "created_at")
        assert not hasattr(tag, "parent_tag_id")
        assert tag.name == "genre"
        assert tag.values == ("rock",)
