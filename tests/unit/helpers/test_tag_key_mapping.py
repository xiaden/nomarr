"""Unit tests for tag_key_mapping.py — Navidrome display-name mapping."""

from __future__ import annotations

import pytest

from nomarr.helpers.tag_key_mapping import (
    make_navidrome_field_name,
    make_short_tag_name,
)

pytestmark = [pytest.mark.unit]


# ---------------------------------------------------------------------------
# is_versioned_ml_key
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# extract_label_from_versioned_key
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# make_short_tag_name
# ---------------------------------------------------------------------------


class TestMakeShortTagName:
    """Tests for ``make_short_tag_name``."""

    @pytest.mark.spec("20261221-073412-navidrome-smart-playlist-tag-names-are-derived-from-nomarr-tag-keys")
    def test_makes_short_name_for_numeric_model_key(self):
        """A numeric ML key becomes 'nom-label-raw'."""
        result = make_short_tag_name("nom:happy_yamnet_mood_happy", is_numeric=True)
        assert result == "nom-happy-raw"

    @pytest.mark.spec("20261221-073412-navidrome-smart-playlist-tag-names-are-derived-from-nomarr-tag-keys")
    def test_makes_short_name_for_non_numeric_model_key(self):
        """A non-numeric ML key omits the '-raw' suffix."""
        result = make_short_tag_name("nom:happy_yamnet_mood_happy", is_numeric=False)
        assert result == "nom-happy"

    @pytest.mark.spec("20261221-073412-navidrome-smart-playlist-tag-names-are-derived-from-nomarr-tag-keys")
    def test_passthrough_mood_strict(self):
        """'mood-strict' is preserved as 'nom-mood-strict'."""
        result = make_short_tag_name("nom:mood-strict")
        assert result == "nom-mood-strict"

    @pytest.mark.spec("20261221-073412-navidrome-smart-playlist-tag-names-are-derived-from-nomarr-tag-keys")
    def test_passthrough_mood_regular(self):
        """'mood-regular' is preserved as 'nom-mood-regular'."""
        result = make_short_tag_name("nom:mood-regular")
        assert result == "nom-mood-regular"

    @pytest.mark.spec("20261221-073412-navidrome-smart-playlist-tag-names-are-derived-from-nomarr-tag-keys")
    def test_passthrough_mood_loose(self):
        """'mood-loose' is preserved as 'nom-mood-loose'."""
        result = make_short_tag_name("nom:mood-loose")
        assert result == "nom-mood-loose"

    @pytest.mark.spec("20261221-073412-navidrome-smart-playlist-tag-names-are-derived-from-nomarr-tag-keys")
    def test_passthrough_effnet_prefix(self):
        """Keys starting with 'effnet_' are treated as passthrough."""
        result = make_short_tag_name("nom:effnet_some_key")
        assert result == "nom-effnet-some-key"

    @pytest.mark.spec("20261221-073412-navidrome-smart-playlist-tag-names-are-derived-from-nomarr-tag-keys")
    def test_converts_underscores_to_hyphens_in_fallback(self):
        """Fallback path converts underscores to hyphens."""
        result = make_short_tag_name("nom:custom_tag_name_here")
        assert result == "nom-custom-tag-name-here"

    @pytest.mark.spec("20261221-073412-navidrome-smart-playlist-tag-names-are-derived-from-nomarr-tag-keys")
    def test_handles_label_with_underscores(self):
        """Labels containing underscores have them converted to hyphens."""
        result = make_short_tag_name("nom:not_happy_yamnet_mood_happy", is_numeric=True)
        assert result == "nom-not-happy-raw"


# ---------------------------------------------------------------------------
# make_navidrome_field_name
# ---------------------------------------------------------------------------


class TestMakeNavidromeFieldName:
    """Tests for ``make_navidrome_field_name``."""

    @pytest.mark.spec("20261221-073412-navidrome-smart-playlist-tag-names-are-derived-from-nomarr-tag-keys")
    def test_converts_hyphens_to_underscores(self):
        """Hyphens in short names become underscores for TOML compatibility."""
        result = make_navidrome_field_name("nom-happy-raw")
        assert result == "nom_happy_raw"

    @pytest.mark.spec("20261221-073412-navidrome-smart-playlist-tag-names-are-derived-from-nomarr-tag-keys")
    def test_no_hyphens_returns_same(self):
        """Names without hyphens are returned unchanged."""
        result = make_navidrome_field_name("nom_happy_raw")
        assert result == "nom_happy_raw"

    @pytest.mark.spec("20261221-073412-navidrome-smart-playlist-tag-names-are-derived-from-nomarr-tag-keys")
    def test_handles_passthrough_name(self):
        """Passthrough names have hyphens converted."""
        result = make_navidrome_field_name("nom-mood-strict")
        assert result == "nom_mood_strict"
