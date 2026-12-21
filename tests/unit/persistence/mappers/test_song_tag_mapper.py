"""Contract tests for the persistence-owned song-tag mappers.

Prove that
``nomarr/persistence/mappers/song_tag_mapper.py`` converts storage rows/dicts to
domain value objects internally, so ``TagRow``/``SongRow``/raw edge shapes never
leak past the persistence facade. Assignment mapping preserves the independent
``namespace`` column plus ``confidence``/``source`` provenance (per the
song-domain-repair contracts ledger; the canonical ``tag_mapper`` drops these).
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
from nomarr.persistence.mappers.song_tag_mapper import (
    song_tag_assignment_from_batch_row,
    song_tag_assignment_from_row,
    tag_identity_from_row,
)

_LIBRARY = LibraryIdentity(library_uuid="de131b32-af5c-5a84-8874-58e3dc0e2dcd", name="TestLib", root_path="/music")
_SONG = SongIdentity(library=_LIBRARY, normalized_path="a.mp3")


@pytest.mark.unit
class TestTagRefFromRow:
    @pytest.mark.spec("20261221-061019-song-tag-assignments-preserve-complete-domain-provenance")
    def test_never_leaks_tag_row_id(self) -> None:
        identity = tag_identity_from_row({"id": 5, "name": "artist", "value": "X", "namespace": "default"})
        assert isinstance(identity, TagRef)
        assert not isinstance(identity, dict)
        assert not hasattr(identity, "id")


@pytest.mark.unit
class TestSongTagAssignmentFromRow:
    @pytest.mark.spec("20261221-061019-song-tag-assignments-preserve-complete-domain-provenance")
    def test_maps_assignment_with_provenance(self) -> None:
        assignment = song_tag_assignment_from_row(
            {"name": "artist", "value": "X", "namespace": "nom", "confidence": 0.9, "source": "ml"},
            song=_SONG,
        )
        assert isinstance(assignment, SongTagAssignment)
        assert assignment.name == "artist"
        assert assignment.value == "X"
        assert assignment.namespace == "nom"
        assert assignment.confidence == 0.9
        assert assignment.source == "ml"
        assert assignment.song == _SONG

    @pytest.mark.spec("20261221-061019-song-tag-assignments-preserve-complete-domain-provenance")
    def test_zero_confidence_is_preserved_not_defaulted(self) -> None:
        # A stored confidence of exactly 0.0 is a genuine value, not a falsy
        # sentinel: the mapper must preserve it rather than substituting 1.0.
        assignment = song_tag_assignment_from_row(
            {"name": "artist", "value": "X", "namespace": "nom", "confidence": 0.0},
            song=_SONG,
        )
        assert assignment.confidence == 0.0


@pytest.mark.unit
class TestSongTagAssignmentFromBatchRow:
    @pytest.mark.spec("20261221-061019-song-tag-assignments-preserve-complete-domain-provenance")
    def test_maps_batch_row_shape_with_owning_song(self) -> None:
        assignment = song_tag_assignment_from_batch_row(
            {
                "song_id": 7,
                "tag_id": 1,
                "tag_name": "artist",
                "tag_value": "X",
                "namespace": "nom",
                "source": "nomarr",
                "confidence": 0.8,
            },
            _SONG,
        )
        assert isinstance(assignment, SongTagAssignment)
        assert assignment.name == "artist"
        assert assignment.value == "X"
        assert assignment.namespace == "nom"
        assert assignment.song == _SONG
        assert assignment.confidence == 0.8
        # The storage song_id stays internal to the row; never crosses.
        assert not hasattr(assignment, "song_id")

    @pytest.mark.spec("20261221-061019-song-tag-assignments-preserve-complete-domain-provenance")
    def test_zero_confidence_is_preserved_not_defaulted(self) -> None:
        # A stored confidence of exactly 0.0 is a genuine value, not a falsy
        # sentinel: the batch mapper must preserve it rather than substituting 1.0.
        assignment = song_tag_assignment_from_batch_row(
            {
                "song_id": 7,
                "tag_id": 1,
                "tag_name": "artist",
                "tag_value": "X",
                "namespace": "nom",
                "source": "ml",
                "confidence": 0.0,
            },
            _SONG,
        )
        assert assignment.confidence == 0.0


# ---------------------------------------------------------------------------
# association hydration isolation
#
# Prove that hydrating a song-tag association attaches the semantic owning
# SongLocator (never a storage song_id / FK) and that an association absent from
# the row is explicit (None), not fabricated from a bare row's integer song_id.
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestAssociationHydrationIsolation:
    @pytest.mark.spec("20261221-061019-song-tag-assignments-preserve-complete-domain-provenance")
    def test_batch_assignment_hydrates_owning_locator_not_storage_id(self) -> None:
        # The batch row carries only a storage song_id; the mapper hydrates the
        # owning SongLocator onto the domain assignment and never lets song_id
        # (or tag_id / FK) cross.
        assignment = song_tag_assignment_from_batch_row(
            {"song_id": 7, "tag_id": 3, "tag_name": "artist", "tag_value": "X", "namespace": "nom"},
            _SONG,
        )
        assert assignment.song == _SONG
        assert isinstance(assignment.song, SongIdentity)
        assert not hasattr(assignment, "song_id")
        assert not hasattr(assignment.song, "song_id")
