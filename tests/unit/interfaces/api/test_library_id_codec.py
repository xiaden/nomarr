"""Contract tests for the library natural-name wire identity (mechanism A).

Covers strict persisted-UUID task IDs, the URL-encoded library-name wire
round trip, and rejection of integer library scope across the domain/facade
boundary.
"""

from __future__ import annotations

import pytest

import nomarr.interfaces.api.id_codec as id_codec
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.song_locator_codec import SongLocatorFormatError
from nomarr.interfaces.api.id_codec import decode_library_name, encode_library_name
from nomarr.services.domain.library_svc.task_ids import library_task_id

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

    @pytest.mark.parametrize("name", ROUND_TRIP_NAMES)
    def test_round_trip_preserves_name(self, name: str) -> None:
        """decode(encode(name)) == name for every reserved/Unicode class."""
        encoded = encode_library_name(name)
        assert decode_library_name(encoded) == name

    @pytest.mark.parametrize("name", ROUND_TRIP_NAMES)
    def test_encode_escapes_no_safe_characters(self, name: str) -> None:
        """Reserved characters must never survive encoding as raw bytes."""
        encoded = encode_library_name(name)
        for reserved in (" ", "/", "&", "+", "=", "?", "#", ":", "'", "(", ")", "[", "]", ","):
            assert reserved not in encoded

    @pytest.mark.parametrize("name", ROUND_TRIP_NAMES)
    def test_every_percent_is_a_valid_escape(self, name: str) -> None:
        """Percent signs in the encoded form are only ever valid %XX escapes."""
        encoded = encode_library_name(name)
        idx = 0
        while idx < len(encoded):
            if encoded[idx] == "%":
                assert idx + 2 < len(encoded)
                assert all(c in "0123456789abcdefABCDEF" for c in encoded[idx + 1 : idx + 3])
                idx += 3
            else:
                idx += 1

    def test_encode_known_value(self) -> None:
        """Encoding a known name produces the canonical UTF-8 quoted form."""
        assert encode_library_name("Rock/Acoustic & Chill") == "Rock%2FAcoustic%20%26%20Chill"

    def test_decode_known_value(self) -> None:
        """Decoding a known quoted value returns the original name."""
        assert decode_library_name("Rock%2FAcoustic%20%26%20Chill") == "Rock/Acoustic & Chill"

    def test_encode_unicode_is_utf8_quoted(self) -> None:
        """Unicode names encode as their UTF-8 percent-escaped bytes."""
        assert encode_library_name("École") == "%C3%89cole"

    def test_encode_percent_is_doubly_escaped(self) -> None:
        """A literal percent sign encodes to %25 so it round-trips exactly."""
        assert encode_library_name("100% Pure") == "100%25%20Pure"
        assert decode_library_name("100%25%20Pure") == "100% Pure"

    def test_rejects_integer_scope(self) -> None:
        """The codec must not accept a non-string library identifier."""
        with pytest.raises(TypeError):
            encode_library_name(1)  # type: ignore[arg-type]
        with pytest.raises(TypeError):
            decode_library_name(123)  # type: ignore[arg-type]


class TestLibraryTaskId:
    """Deterministic strict-UUID task IDs (start/cancel/status/workflow)."""

    def test_known_task_id_format(self) -> None:
        """The task id is ``library-<op>-<library_uuid>``."""
        assert (
            library_task_id(_make_library("Rock/Acoustic & Chill"), "scan")
            == f"library-scan-{LIBRARY_UUID}"
        )

    def test_same_library_and_operation_produce_same_key(self) -> None:
        """start/cancel/status/workflow resolve the identical key."""
        lib = _make_library("Rock/Acoustic & Chill")
        assert library_task_id(lib, "scan") == library_task_id(lib, "scan")

    def test_equal_library_values_produce_equal_keys(self) -> None:
        """Two equal Library values (frozen dataclass) yield the same key."""
        a = _make_library("Rock Library")
        b = _make_library("Rock Library")
        assert library_task_id(a, "scan") == library_task_id(b, "scan")

    def test_different_operations_produce_different_keys(self) -> None:
        """Different operations prefix different keys."""
        lib = _make_library("Rock Library")
        assert library_task_id(lib, "scan") != library_task_id(lib, "write_tags")

    def test_persisted_uuid_is_deterministic_across_operations(self) -> None:
        """The persisted UUID segment is identical across operation keys."""
        lib = _make_library("École de Musique")
        assert library_task_id(lib, "scan") == f"library-scan-{LIBRARY_UUID}"
        assert library_task_id(lib, "write_tags") == f"library-write_tags-{LIBRARY_UUID}"

    def test_rejects_integer_library_scope(self) -> None:
        """An integer library id must be rejected as task scope (no .name)."""
        with pytest.raises(AttributeError):
            library_task_id(1, "scan")  # type: ignore[arg-type]


class TestLibraryNaturalIdentityContract:
    """The frozen/slotted Library value must expose natural identity only."""

    def test_library_has_no_storage_primary_key_attribute(self) -> None:
        """The domain Library exposes no generated-ID storage attributes."""
        lib = _make_library("Rock Library")
        assert not hasattr(lib, "id")
        assert not hasattr(lib, "_id")
        assert not hasattr(lib, "_key")
        assert not hasattr(lib, "_rev")

    def test_library_is_frozen_and_slotted(self) -> None:
        """Natural values are immutable and slot-based (no __dict__)."""
        lib = _make_library("Rock Library")
        renamed = _make_library("Renamed", library_uuid=lib.library_uuid)
        assert renamed.name == "Renamed"
        assert renamed.library_uuid == lib.library_uuid
        assert library_task_id(renamed, "scan") == library_task_id(lib, "scan")
        assert not hasattr(lib, "__dict__")  # slotted


class TestIdCodecExportSurface:
    """The canonical SongLocator error export is pinned; the removed alias stays gone."""

    @pytest.mark.unit
    def test_invalid_id_format_alias_removed_and_canonical_error_reexported(self) -> None:
        """The removed ``InvalidIdFormatError`` alias must not resurface."""
        assert "InvalidIdFormatError" not in id_codec.__all__
        assert not hasattr(id_codec, "InvalidIdFormatError")
        assert id_codec.SongLocatorFormatError is SongLocatorFormatError
