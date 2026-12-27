"""Unit tests for parse_smart_playlist_query_wf module.

Tests parser edge cases for nested rule groups:
- Empty groups rejection
- Unmatched parentheses rejection
- Max depth enforcement
- Valid nested expression parsing
- Backward compatibility with flat queries
"""

from unittest.mock import MagicMock

import pytest

from nomarr.components.tagging.tag_query_comp import _matches_tag_operator
from nomarr.helpers.dto.navidrome_dto import MAX_RULE_GROUP_DEPTH
from nomarr.helpers.exceptions import PlaylistQueryError
from nomarr.workflows.navidrome.generate_smart_playlist_wf import _convert_filter_to_nsp_rules
from nomarr.workflows.navidrome.parse_smart_playlist_query_wf import (
    _tokenize_parentheses,
    parse_smart_playlist_query,
)


class TestEmptyGroupRejection:
    """Parser should reject empty groups with clear error."""

    @pytest.mark.spec("20261222-034755-user-smart-playlist-queries-are-parsed-as-bounded-literal-input")
    @pytest.mark.proves("a malformed or ambiguous one is refused, not guessed at")
    @pytest.mark.unit
    def test_empty_query_raises_error(self) -> None:
        """Empty query string should raise PlaylistQueryError."""
        with pytest.raises(PlaylistQueryError, match="Query cannot be empty"):
            parse_smart_playlist_query("")

    @pytest.mark.spec("20261222-034755-user-smart-playlist-queries-are-parsed-as-bounded-literal-input")
    @pytest.mark.proves("a malformed or ambiguous one is refused, not guessed at")
    @pytest.mark.unit
    def test_whitespace_only_raises_error(self) -> None:
        """Whitespace-only query should raise PlaylistQueryError."""
        with pytest.raises(PlaylistQueryError, match="Query cannot be empty"):
            parse_smart_playlist_query("   ")

    @pytest.mark.spec("20261222-034755-user-smart-playlist-queries-are-parsed-as-bounded-literal-input")
    @pytest.mark.proves("a malformed or ambiguous one is refused, not guessed at")
    @pytest.mark.unit
    def test_empty_parentheses_raises_error(self) -> None:
        """Empty parentheses () should raise PlaylistQueryError."""
        with pytest.raises(PlaylistQueryError, match="Empty query segment"):
            parse_smart_playlist_query("()")

    @pytest.mark.spec("20261222-034755-user-smart-playlist-queries-are-parsed-as-bounded-literal-input")
    @pytest.mark.proves("a malformed or ambiguous one is refused, not guessed at")
    @pytest.mark.unit
    def test_nested_empty_parentheses_raises_error(self) -> None:
        """Nested empty parentheses (()) should raise PlaylistQueryError."""
        with pytest.raises(PlaylistQueryError, match="Empty query segment"):
            parse_smart_playlist_query("(())")

    @pytest.mark.spec("20261222-034755-user-smart-playlist-queries-are-parsed-as-bounded-literal-input")
    @pytest.mark.proves("a malformed or ambiguous one is refused, not guessed at")
    @pytest.mark.unit
    def test_empty_group_in_or_expression(self) -> None:
        """Empty group in OR expression should raise PlaylistQueryError."""
        with pytest.raises(PlaylistQueryError, match="Empty query segment"):
            parse_smart_playlist_query("tag:mood > 0.5 OR ()")


class TestUnmatchedParentheses:
    """Parser should reject unmatched parentheses."""

    @pytest.mark.spec("20261222-034755-user-smart-playlist-queries-are-parsed-as-bounded-literal-input")
    @pytest.mark.proves("a malformed or ambiguous one is refused, not guessed at")
    @pytest.mark.unit
    def test_unclosed_opening_paren(self) -> None:
        """Unclosed opening parenthesis should raise error."""
        with pytest.raises(PlaylistQueryError, match="unclosed"):
            parse_smart_playlist_query("(tag:mood > 0.5 AND tag:energy > 0.7")

    @pytest.mark.spec("20261222-034755-user-smart-playlist-queries-are-parsed-as-bounded-literal-input")
    @pytest.mark.proves("a malformed or ambiguous one is refused, not guessed at")
    @pytest.mark.unit
    def test_extra_closing_paren(self) -> None:
        """Extra closing parenthesis should raise error."""
        with pytest.raises(PlaylistQueryError, match="closing"):
            parse_smart_playlist_query("tag:mood > 0.5) AND tag:energy > 0.7")

    @pytest.mark.spec("20261222-034755-user-smart-playlist-queries-are-parsed-as-bounded-literal-input")
    @pytest.mark.proves("a malformed or ambiguous one is refused, not guessed at")
    @pytest.mark.unit
    def test_closing_before_opening(self) -> None:
        """Closing paren before opening should raise error."""
        with pytest.raises(PlaylistQueryError, match="closing"):
            parse_smart_playlist_query(")tag:mood > 0.5(")

    @pytest.mark.spec("20261222-034755-user-smart-playlist-queries-are-parsed-as-bounded-literal-input")
    @pytest.mark.proves("a malformed or ambiguous one is refused, not guessed at")
    @pytest.mark.unit
    def test_multiple_unclosed_parens(self) -> None:
        """Multiple unclosed parentheses should raise error."""
        with pytest.raises(PlaylistQueryError, match="unclosed"):
            parse_smart_playlist_query("((tag:mood > 0.5")

    @pytest.mark.spec("20261222-034755-user-smart-playlist-queries-are-parsed-as-bounded-literal-input")
    @pytest.mark.proves("a malformed or ambiguous one is refused, not guessed at")
    @pytest.mark.unit
    def test_mismatched_in_complex_expression(self) -> None:
        """Mismatched parens in complex expression should raise error."""
        with pytest.raises(PlaylistQueryError, match=r"unclosed|closing"):
            parse_smart_playlist_query("(tag:a > 0.5 AND (tag:b > 0.6) OR tag:c > 0.7")


class TestMaxDepthEnforcement:
    """Parser should reject queries exceeding max depth."""

    @pytest.mark.spec("20261222-034755-user-smart-playlist-queries-are-parsed-as-bounded-literal-input")
    @pytest.mark.proves("A smart-playlist query is limited in length and nesting")
    @pytest.mark.unit
    def test_exceeds_max_depth_in_tokenizer(self) -> None:
        """Queries exceeding max depth should raise error in tokenizer."""
        # Build query with nesting depth = MAX_RULE_GROUP_DEPTH + 1
        inner = "tag:test > 0.5"
        for _ in range(MAX_RULE_GROUP_DEPTH + 1):
            inner = f"({inner})"

        with pytest.raises(PlaylistQueryError, match=r"exceeds maximum|exceeded"):
            _tokenize_parentheses(inner)

    @pytest.mark.spec("20261222-034755-user-smart-playlist-queries-are-parsed-as-bounded-literal-input")
    @pytest.mark.proves("A smart-playlist query is limited in length and nesting")
    @pytest.mark.unit
    def test_max_depth_enforced_in_parse_group(self) -> None:
        """Recursive parsing should enforce max depth."""
        # Build deeply nested query
        inner = "tag:test > 0.5"
        for _ in range(MAX_RULE_GROUP_DEPTH + 1):
            inner = f"({inner})"

        with pytest.raises(PlaylistQueryError, match=r"exceeded|exceeds maximum"):
            parse_smart_playlist_query(inner)

    @pytest.mark.spec("20261222-034755-user-smart-playlist-queries-are-parsed-as-bounded-literal-input")
    @pytest.mark.proves("A smart-playlist query is limited in length and nesting")
    @pytest.mark.unit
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
    @pytest.mark.proves("parsed once into nested AND and OR groups")
    @pytest.mark.unit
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

    @pytest.mark.spec("20261225-230726-unqualified-keys-receive-the-configured-namespace-exactly-once")
    @pytest.mark.proves("Unqualified keys receive the configured namespace exactly once")
    @pytest.mark.unit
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

    @pytest.mark.spec("20261222-034755-user-smart-playlist-queries-are-parsed-as-bounded-literal-input")
    @pytest.mark.proves("quoted values in a smart playlist are read as literal text")
    @pytest.mark.unit
    def test_quoted_values_can_contain_boolean_words(self) -> None:
        """AND/OR inside a quoted value must not split the query."""
        result = parse_smart_playlist_query('tag:artist = "Simon and Garfunkel" AND tag:album = "Live \\"and\\" Loud"')

        assert [condition.value for condition in result.root.conditions] == [
            "Simon and Garfunkel",
            'Live "and" Loud',
        ]

    @pytest.mark.spec("20261227-061835-a-rule-on-text-compares-its-value-as-typed")
    @pytest.mark.proves("compares its value as typed, even when it looks like a number")
    @pytest.mark.spec("20261227-061835-a-number-given-for-a-numeric-field-is-a-number-even-in-quotes")
    @pytest.mark.proves("A number given for a numeric field")
    @pytest.mark.unit
    @pytest.mark.parametrize(
        ("query", "value", "matches", "misses"),
        [
            ('tag:artist contains "+44"', "+44", "+44", "441"),
            ('tag:title = "001"', "001", "001", "1"),
            ("tag:title = 001", "001", "001", "1"),
            ('tag:title = "A  B"', "A  B", "A  B", "A B"),
            ('tag:album = "-5"', "-5", "-5", "-5.0"),
            # Numbers of numeric fields stay numbers, also when they had to be quoted.
            ('tag:year = "+2020"', 2020, "2020", "2021"),
            ("tag:nom:happy > 0.50", 0.5, "0.7", "0.3"),
        ],
    )
    def test_literal_text_is_the_same_for_matching_and_export(
        self, query: str, value: object, matches: str, misses: str
    ) -> None:
        parsed = parse_smart_playlist_query(f"  {query}\n")
        condition = parsed.root.conditions[0]
        operator = "CONTAINS" if condition.operator == "contains" else condition.operator

        assert condition.value == value
        assert _matches_tag_operator(matches, operator, condition.value)
        assert not _matches_tag_operator(misses, operator, condition.value)
        file_names = MagicMock()
        file_names.file_name.return_value = "nom:happy"
        exported = _convert_filter_to_nsp_rules(parsed, "nom", file_names)["all"][0]
        assert list(next(iter(exported.values())).values()) == [value]


class TestBackwardCompatibility:
    """Flat queries should parse as single group."""

    @pytest.mark.spec("20261221-061019-smart-playlist-queries-are-bounded-typed-namespaced-filters-with-safe-na")
    @pytest.mark.proves("parsed once into nested AND and OR groups")
    @pytest.mark.unit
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
    @pytest.mark.proves("parsed once into nested AND and OR groups")
    @pytest.mark.unit
    def test_multiple_and_conditions(self) -> None:
        """Multiple AND conditions should parse flat."""
        query = "tag:a > 0.5 AND tag:b > 0.6 AND tag:c > 0.7"
        result = parse_smart_playlist_query(query)

        assert result.root.logic == "AND"
        assert len(result.root.conditions) == 3
        assert len(result.root.groups) == 0


# ---- quoting and namespace rules ----


@pytest.mark.spec("20261222-034755-user-smart-playlist-queries-are-parsed-as-bounded-literal-input")
@pytest.mark.proves("quoted values in a smart playlist are read as literal text")
@pytest.mark.parametrize("value", ["smile :)", "a (b", "a)", "(((((((((((("])
def test_quoted_value_with_unbalanced_paren_is_literal(value: str) -> None:
    result = parse_smart_playlist_query(f'tag:title = "{value}" AND tag:x > 1')
    assert result.root.conditions[0].value == value
    assert len(result.root.conditions) == 2


@pytest.mark.spec("20261222-034755-user-smart-playlist-queries-are-parsed-as-bounded-literal-input")
@pytest.mark.proves("Text a person types is taken literally and within bounds")
def test_apostrophe_inside_unquoted_value_does_not_swallow_and() -> None:
    result = parse_smart_playlist_query("tag:artist = Guns N' Roses AND tag:happy > 0.5")
    assert [c.value for c in result.root.conditions] == ["Guns N' Roses", 0.5]
