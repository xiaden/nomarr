"""Contract tests for the library natural-name wire identity (mechanism A).

Covers strict persisted-UUID task IDs, the URL-encoded library-name wire
round trip, and rejection of integer library scope across the domain/facade
boundary.
"""

from __future__ import annotations

import pytest

from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.interfaces.api.id_codec import decode_library_name, encode_library_name

# A spread of names exercising every URL reserved character class the contract
# calls out: spaces, slashes, Unicode, percent signs, and reserved characters.
LIBRARY_UUID = "00000000-0000-0000-0000-000000000001"

ROUND_TRIP_NAMES = [
    "Test Library",  # space
    "Rock/Acoustic & Chill",  # slash, space, ampersand
    "École de Musique — Grands Succès",  # Unicode accented + em dash
    "100% Pure Rock",  # literal percent sign
    "a+b=c?d#e",  # reserved + = ? #
    "Loop & Remix (Deluxe) [2005]",  # parens, brackets, ampersand
    "Mixmaster's :D",  # apostrophe, colon
]


def _make_library(name: str, *, library_uuid: str = LIBRARY_UUID) -> Library:
    return Library(name=name, root_path="/music", library_uuid=library_uuid)


class TestEncodeDecodeLibraryName:
    """URL-encoded natural names must round-trip through encode/decode."""

    @pytest.mark.spec("20261221-073410-library-names-travel-in-urls-as-percent-encoded-utf-8-and-round-trip-exa")
    @pytest.mark.parametrize("name", ROUND_TRIP_NAMES)
    @pytest.mark.proves("decoding returns the original name exactly")
    def test_round_trip_preserves_name(self, name: str) -> None:
        """decode(encode(name)) == name for every reserved/Unicode class."""
        encoded = encode_library_name(name)
        assert decode_library_name(encoded) == name

    @pytest.mark.spec("20261221-073410-library-names-travel-in-urls-as-percent-encoded-utf-8-and-round-trip-exa")
    @pytest.mark.parametrize("name", ROUND_TRIP_NAMES)
    @pytest.mark.proves("with no reserved character left raw")
    def test_encode_escapes_no_safe_characters(self, name: str) -> None:
        """Reserved characters must never survive encoding as raw bytes."""
        encoded = encode_library_name(name)
        for reserved in (" ", "/", "&", "+", "=", "?", "#", ":", "'", "(", ")", "[", "]", ","):
            assert reserved not in encoded

    @pytest.mark.spec("20261221-073410-library-names-travel-in-urls-as-percent-encoded-utf-8-and-round-trip-exa")
    @pytest.mark.proves("percent-encoded as UTF-8")
    def test_encode_known_value(self) -> None:
        """Encoding a known name produces the canonical UTF-8 quoted form."""
        assert encode_library_name("Rock/Acoustic & Chill") == "Rock%2FAcoustic%20%26%20Chill"

    @pytest.mark.spec("20261221-073410-library-names-travel-in-urls-as-percent-encoded-utf-8-and-round-trip-exa")
    @pytest.mark.proves("a literal percent sign encoded as %25")
    def test_encode_percent_is_doubly_escaped(self) -> None:
        """A literal percent sign encodes to %25 so it round-trips exactly."""
        assert encode_library_name("100% Pure") == "100%25%20Pure"
        assert decode_library_name("100%25%20Pure") == "100% Pure"


class TestLibraryNaturalIdentityContract:
    """The frozen/slotted Library value must expose natural identity only."""

    @pytest.mark.spec("20261221-061020-every-library-has-a-unique-immutable-uuid-that-application-locators-use-")
    @pytest.mark.spec("20261221-073410-a-song-locator-s-wire-form-is-the-nom1-prefix-plus-unpadded-url-safe-bas")
    @pytest.mark.spec("20261222-023508-callers-speak-domain-entities-persistence-internals-stay-hidden")
    @pytest.mark.proves("Nothing outside persistence sees rows, ids, columns, sessions, transactions or SQL")
    def test_library_has_no_storage_primary_key_attribute(self) -> None:
        """The domain Library exposes no generated-ID storage attributes."""
        lib = _make_library("Rock Library")
        assert not hasattr(lib, "id")
        assert not hasattr(lib, "_id")
        assert not hasattr(lib, "_key")
        assert not hasattr(lib, "_rev")
