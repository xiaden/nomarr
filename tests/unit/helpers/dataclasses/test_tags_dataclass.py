"""Unit tests for the canonical strict Tag/Tags value objects.

The implementation lives in ``nomarr.helpers.dataclasses.tags_dataclass``.
"""

from __future__ import annotations

import pytest

from nomarr.helpers.dataclasses.tags_dataclass import Tag, Tags


class TestTagConstruction:
    """Tests for the strict ``Tag`` value object invariants."""

    @pytest.mark.spec("20261221-061019-tag-values-use-one-canonical-domain-representation-with-explicit-empty-s")
    @pytest.mark.unit
    @pytest.mark.proves("a tag has a non-empty name")
    def test_empty_name_raises_value_error(self) -> None:
        with pytest.raises(ValueError, match="empty"):
            Tag(name="", values=("rock",))

    @pytest.mark.spec("20261221-061019-tag-values-use-one-canonical-domain-representation-with-explicit-empty-s")
    @pytest.mark.unit
    @pytest.mark.proves("a tag has a non-empty name")
    def test_blank_name_raises_value_error(self) -> None:
        with pytest.raises(ValueError, match="blank"):
            Tag(name="   ", values=("rock",))

    @pytest.mark.spec("20261221-061019-tag-values-use-one-canonical-domain-representation-with-explicit-empty-s")
    @pytest.mark.unit
    @pytest.mark.proves("one or more scalar values")
    def test_none_values_raises_type_error(self) -> None:
        with pytest.raises(TypeError, match="non-scalar"):
            Tag(name="genre", values=None)

    @pytest.mark.spec("20261221-061019-tag-values-use-one-canonical-domain-representation-with-explicit-empty-s")
    @pytest.mark.unit
    @pytest.mark.proves("one or more scalar values")
    def test_scalar_string_values_raises_type_error(self) -> None:
        with pytest.raises(TypeError, match="non-scalar"):
            Tag(name="genre", values="rock")

    @pytest.mark.spec("20261221-061019-tag-values-use-one-canonical-domain-representation-with-explicit-empty-s")
    @pytest.mark.unit
    @pytest.mark.proves("one or more scalar values")
    def test_scalar_int_values_raises_type_error(self) -> None:
        with pytest.raises(TypeError, match="non-scalar"):
            Tag(name="genre", values=42)

    @pytest.mark.spec("20261221-061019-tag-values-use-one-canonical-domain-representation-with-explicit-empty-s")
    @pytest.mark.unit
    @pytest.mark.proves("one or more scalar values")
    def test_empty_values_raises_value_error(self) -> None:
        with pytest.raises(ValueError, match="at least one"):
            Tag(name="genre", values=())

    @pytest.mark.spec("20261221-061019-tag-values-use-one-canonical-domain-representation-with-explicit-empty-s")
    @pytest.mark.unit
    @pytest.mark.proves("one or more scalar values")
    def test_non_tag_value_element_raises_type_error(self) -> None:
        with pytest.raises(TypeError, match="Invalid TagValue type: object"):
            Tag(name="genre", values=(object(),))

    @pytest.mark.spec("20261221-061019-tag-values-use-one-canonical-domain-representation-with-explicit-empty-s")
    @pytest.mark.unit
    @pytest.mark.proves("one or more scalar values")
    def test_none_element_raises_type_error(self) -> None:
        with pytest.raises(TypeError, match="Invalid TagValue type: NoneType"):
            Tag(name="genre", values=(None,))


class TestTagsConstruction:
    """Tests for the strict ``Tags`` collection invariants and canonicalization."""

    @pytest.mark.spec("20261221-061019-tag-values-use-one-canonical-domain-representation-with-explicit-empty-s")
    @pytest.mark.unit
    @pytest.mark.proves("a collection is non-empty")
    def test_empty_items_raises_value_error(self) -> None:
        with pytest.raises(ValueError, match="at least one tag"):
            Tags(items=())

    @pytest.mark.spec("20261221-061019-tag-values-use-one-canonical-domain-representation-with-explicit-empty-s")
    @pytest.mark.unit
    @pytest.mark.proves("and sorts names deterministically")
    def test_sorts_by_name_casefold_then_name(self) -> None:
        tags = Tags(
            items=(
                Tag(name="Zebra", values=("a",)),
                Tag(name="apple", values=("b",)),
                Tag(name="Apple", values=("c",)),
            )
        )
        assert [tag.name for tag in tags.items] == ["Apple", "apple", "Zebra"]

    @pytest.mark.spec("20261221-061019-tag-values-use-one-canonical-domain-representation-with-explicit-empty-s")
    @pytest.mark.unit
    @pytest.mark.proves("merges duplicate names, removes duplicate values")
    def test_merges_duplicate_names(self) -> None:
        tags = Tags(
            items=(
                Tag(name="genre", values=("rock",)),
                Tag(name="genre", values=("pop",)),
                Tag(name="artist", values=("x",)),
            )
        )
        assert tags.to_dict() == {
            "artist": ("x",),
            "genre": ("rock", "pop"),
        }

    @pytest.mark.spec("20261221-061019-tag-values-use-one-canonical-domain-representation-with-explicit-empty-s")
    @pytest.mark.unit
    @pytest.mark.proves("removes duplicate values without conflating different scalar types")
    def test_dedupes_values_per_name(self) -> None:
        tags = Tags(
            items=(
                Tag(name="genre", values=("rock", "rock", "pop")),
                Tag(name="genre", values=("rock",)),
            )
        )
        assert tags.get_values("genre") == ("rock", "pop")

    @pytest.mark.spec("20261221-061019-tag-values-use-one-canonical-domain-representation-with-explicit-empty-s")
    @pytest.mark.unit
    @pytest.mark.proves("removes duplicate values without conflating different scalar types")
    def test_type_aware_dedupe_keeps_true_1_and_1_0_distinct(self) -> None:
        tags = Tags(items=(Tag(name="t", values=(True, 1, 1.0)),))
        assert tags.get_values("t") == (True, 1, 1.0)


class TestTagsMethods:
    """Tests for ``Tags`` lookup and conversion methods."""

    @pytest.mark.spec("20261221-061019-tag-values-use-one-canonical-domain-representation-with-explicit-empty-s")
    @pytest.mark.unit
    @pytest.mark.proves("a collection is non-empty")
    def test_from_dict_empty_raises_value_error(self) -> None:
        with pytest.raises(ValueError, match="at least one tag"):
            Tags.from_dict({})

    @pytest.mark.spec("20261221-061019-tag-values-use-one-canonical-domain-representation-with-explicit-empty-s")
    @pytest.mark.unit
    @pytest.mark.proves("one or more scalar values")
    def test_from_dict_rejects_non_tag_value_element(self) -> None:
        with pytest.raises(TypeError, match="Invalid TagValue type: object"):
            Tags.from_dict({"genre": (object(),)})

    @pytest.mark.spec("20261221-061019-tag-values-use-one-canonical-domain-representation-with-explicit-empty-s")
    @pytest.mark.unit
    @pytest.mark.proves("one or more scalar values")
    def test_from_dict_rejects_none_element(self) -> None:
        with pytest.raises(TypeError, match="Invalid TagValue type: NoneType"):
            Tags.from_dict({"genre": (None,)})

    # Row-to-domain conversion lives in the persistence layer:
    # nomarr.persistence.mappers.tag_mapper.tags_from_tag_rows covers grouping,
    # value-order preservation, empty-row behavior, and persistence-only field
    # rejection. The domain Tags no longer exposes a DB-row factory.
