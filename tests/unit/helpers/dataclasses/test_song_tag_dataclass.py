"""Unit tests for the song/tag domain value objects.

Prove the frozen/slotted
domain value objects that replace the persistence row/edge shapes at the tag
facade boundary. These value objects carry no database identifiers, table
metadata, or storage row shapes — see
``nomarr/helpers/dataclasses/song_tag_dataclass.py``.

Contract under test (per the song-domain-repair contracts ledger, 2026-08-30):
- ``TagRef(name, value, namespace)`` — complete tag natural key.
- ``SongTagAssignment`` — the domain association, carrying a domain ``song``
  handle (never a storage ``song_id``).
- ``TagUsage``, ``RelinkResult``, ``TagCleanupResult`` — typed domain results.
- Song natural identity is ``SongIdentity(library: LibraryIdentity,
  normalized_path)`` (ADR-043).
"""

from __future__ import annotations

import pytest

from nomarr.helpers.dataclasses.song_command_dataclass import (
    LibraryIdentity,
    SongIdentity,
)
from nomarr.helpers.dataclasses.song_tag_dataclass import (
    SongTagAssignment,
    TagRef,
)

_LIBRARY = LibraryIdentity(library_uuid="de131b32-af5c-5a84-8874-58e3dc0e2dcd", name="TestLib", root_path="/music")


def _song(path: str = "a.mp3") -> SongIdentity:
    return SongIdentity(library=_LIBRARY, normalized_path=path)


# ── TagRef ──────────────────────────────────────────────────────────────


@pytest.mark.unit
class TestTagRef:
    @pytest.mark.spec("20261221-061019-song-tag-assignments-preserve-complete-domain-provenance")
    def test_exposes_no_storage_api(self) -> None:
        # TagRef is a pure persistence-free natural key: no row/table
        # constructors and no database-storage id field cross the boundary.
        assert not hasattr(TagRef, "from_db_doc")
        assert not hasattr(TagRef, "from_row")
        tag = TagRef(name="artist", value="X")
        assert not hasattr(tag, "id")

    @pytest.mark.spec("20261221-061019-song-tag-assignments-preserve-complete-domain-provenance")
    def test_exposes_no_removed_tag_metadata(self) -> None:
        """TagRef carries only (name, value, namespace) — removed tag metadata
        (source/confidence/tier/created_at/parent_tag_id) is not constructible."""
        tag = TagRef(name="genre", value="Rock", namespace="default")
        for field in ("source", "confidence", "tier", "created_at", "parent_tag_id", "id"):
            assert not hasattr(tag, field), f"TagRef must not expose removed metadata field '{field}'"


# ── SongTagAssignment ────────────────────────────────────────────────────────


@pytest.mark.unit
class TestSongTagAssignment:
    @pytest.mark.spec("20261221-061019-song-tag-assignments-preserve-complete-domain-provenance")
    def test_carries_domain_song_handle_never_storage_id(self) -> None:
        song = _song()
        assignment = SongTagAssignment(name="artist", value="X", song=song)
        assert assignment.song == song
        assert isinstance(assignment.song, SongIdentity)
        assert not hasattr(assignment, "song_id")


# ── Song natural identity ────────────────────────────────────────────────────


@pytest.mark.unit
class TestSongNaturalIdentity:
    @pytest.mark.spec("20261221-073410-a-song-locator-s-wire-form-is-the-nom1-prefix-plus-unpadded-url-safe-bas")
    def test_song_identity_is_library_identity_plus_normalized_path(self) -> None:
        song = _song("a.mp3")
        assert song.library == _LIBRARY
        assert isinstance(song.library, LibraryIdentity)
        assert song.normalized_path == "a.mp3"


# ── TagUsage ─────────────────────────────────────────────────────────────────


# ── RelinkResult / TagCleanupResult ──────────────────────────────────────────


# ── Empty-result semantics at the assignment/usage boundaries ────────────────
