"""Unit tests for parse_smart_playlist_query_wf module.

Tests parser edge cases for nested rule groups:
- Empty groups rejection
- Unmatched parentheses rejection
- Max depth enforcement
- Valid nested expression parsing
- Backward compatibility with flat queries
"""

import pytest

from nomarr.helpers.dto.navidrome_dto import MAX_RULE_GROUP_DEPTH
from nomarr.helpers.exceptions import PlaylistQueryError
from nomarr.workflows.navidrome.parse_smart_playlist_query_wf import (
    _tokenize_parentheses,
    parse_smart_playlist_query,
)


class TestEmptyGroupRejection:
    """Parser should reject empty groups with clear error."""

    @pytest.mark.spec("20261221-061019-smart-playlist-queries-are-bounded-typed-namespaced-filters-with-safe-na")
    @pytest.mark.unit
    @pytest.mark.proves(
        "malformed, unbalanced, mixed-at-one-level, empty, overlong, or otherwise unsafe expressions are rejected"
    )
    def test_empty_query_raises_error(self) -> None:
        """Empty query string should raise PlaylistQueryError."""
        with pytest.raises(PlaylistQueryError, match="Query cannot be empty"):
            parse_smart_playlist_query("")

    @pytest.mark.spec("20261221-061019-smart-playlist-queries-are-bounded-typed-namespaced-filters-with-safe-na")
    @pytest.mark.unit
    @pytest.mark.proves(
        "malformed, unbalanced, mixed-at-one-level, empty, overlong, or otherwise unsafe expressions are rejected"
    )
    def test_whitespace_only_raises_error(self) -> None:
        """Whitespace-only query should raise PlaylistQueryError."""
        with pytest.raises(PlaylistQueryError, match="Query cannot be empty"):
            parse_smart_playlist_query("   ")

    @pytest.mark.spec("20261221-061019-smart-playlist-queries-are-bounded-typed-namespaced-filters-with-safe-na")
    @pytest.mark.unit
    @pytest.mark.proves(
        "malformed, unbalanced, mixed-at-one-level, empty, overlong, or otherwise unsafe expressions are rejected"
    )
    def test_empty_parentheses_raises_error(self) -> None:
        """Empty parentheses () should raise PlaylistQueryError."""
        with pytest.raises(PlaylistQueryError, match="Empty query segment"):
            parse_smart_playlist_query("()")

    @pytest.mark.spec("20261221-061019-smart-playlist-queries-are-bounded-typed-namespaced-filters-with-safe-na")
    @pytest.mark.unit
    @pytest.mark.proves(
        "malformed, unbalanced, mixed-at-one-level, empty, overlong, or otherwise unsafe expressions are rejected"
    )
    def test_nested_empty_parentheses_raises_error(self) -> None:
        """Nested empty parentheses (()) should raise PlaylistQueryError."""
        with pytest.raises(PlaylistQueryError, match="Empty query segment"):
            parse_smart_playlist_query("(())")

    @pytest.mark.spec("20261221-061019-smart-playlist-queries-are-bounded-typed-namespaced-filters-with-safe-na")
    @pytest.mark.unit
    @pytest.mark.proves(
        "malformed, unbalanced, mixed-at-one-level, empty, overlong, or otherwise unsafe expressions are rejected"
    )
    def test_empty_group_in_or_expression(self) -> None:
        """Empty group in OR expression should raise PlaylistQueryError."""
        with pytest.raises(PlaylistQueryError, match="Empty query segment"):
            parse_smart_playlist_query("tag:mood > 0.5 OR ()")


class TestUnmatchedParentheses:
    """Parser should reject unmatched parentheses."""

    @pytest.mark.spec("20261222-034800-smart-playlist-parser-limits-and-quoting-rules")
    @pytest.mark.spec("20261221-061019-smart-playlist-queries-are-bounded-typed-namespaced-filters-with-safe-na")
    @pytest.mark.unit
    @pytest.mark.proves("rejects unbalanced parentheses and mixed operators at one level")
    def test_unclosed_opening_paren(self) -> None:
        """Unclosed opening parenthesis should raise error."""
        with pytest.raises(PlaylistQueryError, match="unclosed"):
            parse_smart_playlist_query("(tag:mood > 0.5 AND tag:energy > 0.7")

    @pytest.mark.spec("20261222-034800-smart-playlist-parser-limits-and-quoting-rules")
    @pytest.mark.spec("20261221-061019-smart-playlist-queries-are-bounded-typed-namespaced-filters-with-safe-na")
    @pytest.mark.unit
    @pytest.mark.proves("rejects unbalanced parentheses and mixed operators at one level")
    def test_extra_closing_paren(self) -> None:
        """Extra closing parenthesis should raise error."""
        with pytest.raises(PlaylistQueryError, match="closing"):
            parse_smart_playlist_query("tag:mood > 0.5) AND tag:energy > 0.7")

    @pytest.mark.spec("20261222-034800-smart-playlist-parser-limits-and-quoting-rules")
    @pytest.mark.spec("20261221-061019-smart-playlist-queries-are-bounded-typed-namespaced-filters-with-safe-na")
    @pytest.mark.unit
    @pytest.mark.proves("rejects unbalanced parentheses and mixed operators at one level")
    def test_closing_before_opening(self) -> None:
        """Closing paren before opening should raise error."""
        with pytest.raises(PlaylistQueryError, match="closing"):
            parse_smart_playlist_query(")tag:mood > 0.5(")

    @pytest.mark.spec("20261222-034800-smart-playlist-parser-limits-and-quoting-rules")
    @pytest.mark.spec("20261221-061019-smart-playlist-queries-are-bounded-typed-namespaced-filters-with-safe-na")
    @pytest.mark.unit
    @pytest.mark.proves("rejects unbalanced parentheses and mixed operators at one level")
    def test_multiple_unclosed_parens(self) -> None:
        """Multiple unclosed parentheses should raise error."""
        with pytest.raises(PlaylistQueryError, match="unclosed"):
            parse_smart_playlist_query("((tag:mood > 0.5")

    @pytest.mark.spec("20261222-034800-smart-playlist-parser-limits-and-quoting-rules")
    @pytest.mark.spec("20261221-061019-smart-playlist-queries-are-bounded-typed-namespaced-filters-with-safe-na")
    @pytest.mark.unit
    @pytest.mark.proves("rejects unbalanced parentheses and mixed operators at one level")
    def test_mismatched_in_complex_expression(self) -> None:
        """Mismatched parens in complex expression should raise error."""
        with pytest.raises(PlaylistQueryError, match=r"unclosed|closing"):
            parse_smart_playlist_query("(tag:a > 0.5 AND (tag:b > 0.6) OR tag:c > 0.7")


class TestMaxDepthEnforcement:
    """Parser should reject queries exceeding max depth."""

    @pytest.mark.spec("20261222-034800-smart-playlist-parser-limits-and-quoting-rules")
    @pytest.mark.unit
    @pytest.mark.proves("The parser enforces a maximum query length and group depth")
    def test_exceeds_max_depth_in_tokenizer(self) -> None:
        """Queries exceeding max depth should raise error in tokenizer."""
        # Build query with nesting depth = MAX_RULE_GROUP_DEPTH + 1
        inner = "tag:test > 0.5"
        for _ in range(MAX_RULE_GROUP_DEPTH + 1):
            inner = f"({inner})"

        with pytest.raises(PlaylistQueryError, match=r"exceeds maximum|exceeded"):
            _tokenize_parentheses(inner)

    @pytest.mark.spec("20261222-034800-smart-playlist-parser-limits-and-quoting-rules")
    @pytest.mark.unit
    @pytest.mark.proves("The parser enforces a maximum query length and group depth")
    def test_max_depth_enforced_in_parse_group(self) -> None:
        """Recursive parsing should enforce max depth."""
        # Build deeply nested query
        inner = "tag:test > 0.5"
        for _ in range(MAX_RULE_GROUP_DEPTH + 1):
            inner = f"({inner})"

        with pytest.raises(PlaylistQueryError, match=r"exceeded|exceeds maximum"):
            parse_smart_playlist_query(inner)

    @pytest.mark.spec("20261222-034800-smart-playlist-parser-limits-and-quoting-rules")
    @pytest.mark.spec("20261221-061019-smart-playlist-queries-are-bounded-typed-namespaced-filters-with-safe-na")
    @pytest.mark.unit
    @pytest.mark.proves("enforces a maximum query length and group depth")
    def test_at_max_depth_succeeds(self) -> None:
        """Query at exactly max depth should succeed."""
        # Build query with nesting depth = MAX_RULE_GROUP_DEPTH - 1
        # (outer parse_group starts at depth=0, each paren layer adds 1)
        inner = "tag:test > 0.5"
        for _ in range(MAX_RULE_GROUP_DEPTH - 1):
            inner = f"({inner})"

        # Should not raise
        result = parse_smart_playlist_query(inner)
        assert result.root is not None


class TestDeeplyNestedValidExpressions:
    """Valid deeply nested expressions should parse correctly."""

    @pytest.mark.spec("20261221-061019-smart-playlist-queries-are-bounded-typed-namespaced-filters-with-safe-na")
    @pytest.mark.unit
    @pytest.mark.proves(
        "flat AND/OR expressions and explicitly parenthesized nested groups are represented and executed as recursive intersections/unions"
    )
    def test_nested_with_both_operators(self) -> None:
        """(A AND B) OR (C AND D) should parse correctly."""
        query = "(tag:a > 0.5 AND tag:b > 0.6) OR (tag:c > 0.7 AND tag:d > 0.8)"
        result = parse_smart_playlist_query(query)

        # Root should be OR with two nested groups
        assert result.root.logic == "OR"
        assert len(result.root.groups) == 2
        assert len(result.root.conditions) == 0

        # Both nested groups should be AND
        for group in result.root.groups:
            assert group.logic == "AND"
            assert len(group.conditions) == 2

    @pytest.mark.spec("20261221-061019-smart-playlist-queries-are-bounded-typed-namespaced-filters-with-safe-na")
    @pytest.mark.unit
    @pytest.mark.proves("Unqualified keys receive the configured namespace exactly once")
    def test_triple_nesting(self) -> None:
        """((A AND B) OR C) AND D should parse correctly."""
        query = "((tag:a > 0.5 AND tag:b > 0.6) OR tag:c > 0.7) AND tag:d > 0.8"
        result = parse_smart_playlist_query(query)

        # Root should be AND
        assert result.root.logic == "AND"
        # Should have one nested group and one direct condition
        assert len(result.root.groups) == 1
        assert len(result.root.conditions) == 1
        # Verify condition tag_key includes namespace
        assert result.root.conditions[0].tag_key == "nom:d"

    @pytest.mark.spec("20261222-034800-smart-playlist-parser-limits-and-quoting-rules")
    @pytest.mark.unit
    @pytest.mark.proves("recognises boolean operators outside quotes only, and unescapes quoted values")
    def test_quoted_values_can_contain_boolean_words(self) -> None:
        """AND/OR inside a quoted value must not split the query."""
        result = parse_smart_playlist_query('tag:artist = "Simon and Garfunkel" AND tag:album = "Live \\"and\\" Loud"')

        assert [condition.value for condition in result.root.conditions] == [
            "Simon and Garfunkel",
            'Live "and" Loud',
        ]


class TestBackwardCompatibility:
    """Flat queries should parse as single group."""

    @pytest.mark.spec("20261221-061019-smart-playlist-queries-are-bounded-typed-namespaced-filters-with-safe-na")
    @pytest.mark.unit
    @pytest.mark.proves(
        "flat AND/OR expressions and explicitly parenthesized nested groups are represented and executed as recursive intersections/unions"
    )
    def test_simple_or_query(self) -> None:
        """Simple OR query should parse as root OR group."""
        query = "tag:mood > 0.5 OR tag:energy > 0.6"
        result = parse_smart_playlist_query(query)

        assert result.root.logic == "OR"
        assert len(result.root.conditions) == 2
        assert len(result.root.groups) == 0
        # is_simple_or is a property, not a method
        assert result.is_simple_or

    @pytest.mark.spec("20261221-061019-smart-playlist-queries-are-bounded-typed-namespaced-filters-with-safe-na")
    @pytest.mark.unit
    @pytest.mark.proves(
        "flat AND/OR expressions and explicitly parenthesized nested groups are represented and executed as recursive intersections/unions"
    )
    def test_multiple_and_conditions(self) -> None:
        """Multiple AND conditions should parse flat."""
        query = "tag:a > 0.5 AND tag:b > 0.6 AND tag:c > 0.7"
        result = parse_smart_playlist_query(query)

        assert result.root.logic == "AND"
        assert len(result.root.conditions) == 3
        assert len(result.root.groups) == 0


# ---- quoting and namespace rules ----

_QUOTE_SPEC = "20261222-034800-smart-playlist-parser-limits-and-quoting-rules"


@pytest.mark.spec(_QUOTE_SPEC)
@pytest.mark.parametrize("value", ["smile :)", "a (b", "a)", "(((((((((((("])
@pytest.mark.proves("recognises boolean operators outside quotes only, and unescapes quoted values.")
def test_quoted_value_with_unbalanced_paren_is_literal(value: str) -> None:
    result = parse_smart_playlist_query(f'tag:title = "{value}" AND tag:x > 1')
    assert result.root.conditions[0].value == value
    assert len(result.root.conditions) == 2


@pytest.mark.spec(_QUOTE_SPEC)
@pytest.mark.proves("recognises boolean operators outside quotes only, and unescapes quoted values.")
def test_apostrophe_inside_unquoted_value_does_not_swallow_and() -> None:
    result = parse_smart_playlist_query("tag:artist = Guns N' Roses AND tag:happy > 0.5")
    assert [c.value for c in result.root.conditions] == ["Guns N' Roses", 0.5]
