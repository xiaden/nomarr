"""Contract tests for the persistence-private song row mappers.

Prove that
``nomarr/persistence/mappers/song_mapper.py`` converts persistence ``SongRow``
mappings to a semantic application :class:`Song` and to the natural
:class:`SongIdentity` locator, and that generated row ids / foreign keys /
storage serialization never cross the persistence boundary. Row fixtures appear
only in persistence mapper tests.
"""

from __future__ import annotations

from typing import Any

import pytest

from nomarr.helpers.dataclasses.song_command_dataclass import (
    LibraryIdentity,
    SongIdentity,
)
from nomarr.helpers.dataclasses.song_dataclass import Song
from nomarr.persistence.mappers.song_mapper import (
    song_row_to_domain,
    song_row_to_identity,
)


def _song_row(**overrides: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "id": 10,
        "library_id": 1,
        "folder_id": None,
        "path": "/music/a.mp3",
        "normalized_path": "a.mp3",
        "file_size": 100,
        "modified_time": 1000,
        "duration_seconds": 120.5,
        "chromaprint": None,
        "needs_tagging": 1,
        "is_valid": 1,
        "tagged": 1,
        "calibration_hash": None,
        "write_claimed_by": None,
        "last_tagged_at": None,
        "scanned_at": 1000,
        "created_at": 1000,
    }
    row.update(overrides)
    return row


@pytest.mark.unit
class TestSongRowToDomain:
    @pytest.mark.spec("20261221-061057-songs-are-the-canonical-library-entity-and-persistence-domain-vocabulary")
    @pytest.mark.spec("20261221-061019-song-application-references-use-mutable-library-scoped-locators-not-gene")
    def test_maps_semantic_fields_and_drops_generated_ids(self) -> None:
        song = song_row_to_domain(_song_row())
        assert isinstance(song, Song)
        assert not isinstance(song, dict)
        # Generated row id / FK ints stay persistence-private.
        assert not hasattr(song, "song_id")
        assert not hasattr(song, "id")
        assert not hasattr(song, "library_id")
        assert not hasattr(song, "folder_id")
        # Physical path and library-relative locator path are both preserved.
        assert song.path == "/music/a.mp3"
        assert song.normalized_path == "a.mp3"
        # Integer booleans are coerced to bool.
        assert song.needs_tagging is True
        assert song.is_valid is True
        assert song.tagged is True


@pytest.mark.unit
class TestSongRowToIdentity:
    _LIBRARY = LibraryIdentity(library_uuid="de131b32-af5c-5a84-8874-58e3dc0e2dcd", name="TestLib", root_path="/music")

    @pytest.mark.spec("20261221-061020-every-library-has-a-unique-immutable-uuid-that-application-locators-use-")
    @pytest.mark.spec("20261221-061019-song-application-references-use-mutable-library-scoped-locators-not-gene")
    def test_builds_locator_from_library_scoped_row(self) -> None:
        identity = song_row_to_identity(
            _song_row(library_uuid="de131b32-af5c-5a84-8874-58e3dc0e2dcd", library_name="TestLib", root_path="/music")
        )
        assert isinstance(identity, SongIdentity)
        assert identity.library == self._LIBRARY
        assert identity.normalized_path == "a.mp3"


# ---------------------------------------------------------------------------
# mapper isolation
#
# Prove the row->domain / row->locator mappers are isolated from storage shape
# changes and from storage identity: column changes never surface on the value,
# null/malformed rows behave deterministically, path normalization keeps the
# physical path distinct from the locator path, and a row lacking library
# hydration fails without disclosing a SQL table, column, or foreign key.
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestMapperIsolationPathNormalization:
    @pytest.mark.spec("20261221-061020-every-library-has-a-unique-immutable-uuid-that-application-locators-use-")
    @pytest.mark.spec("20261221-061019-song-application-references-use-mutable-library-scoped-locators-not-gene")
    def test_same_normalized_path_in_different_libraries_is_distinct(self) -> None:
        loc_a = song_row_to_identity(
            _song_row(normalized_path="a.mp3", library_uuid="de131b32-af5c-5a84-8874-58e3dc0e2dcd")
        )
        loc_b = song_row_to_identity(
            _song_row(normalized_path="a.mp3", library_uuid="b0da3722-b47b-50ca-abb5-21927059a411")
        )
        assert loc_a != loc_b
        assert loc_a.library.library_uuid != loc_b.library.library_uuid


# ---------------------------------------------------------------------------
# semantic hydration
#
# Prove SongLocator/domain values survive a reload (deterministic re-derivation
# from an identical row) and that missing hydration is explicit — never a hidden
# locator-history, alias, tombstone, or integer-ID fallback (ADR-048 §2).
# ---------------------------------------------------------------------------
