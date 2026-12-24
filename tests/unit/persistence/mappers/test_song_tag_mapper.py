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
)
from nomarr.persistence.mappers.song_tag_mapper import (
    song_tag_assignment_from_batch_row,
    song_tag_assignment_from_row,
)

_LIBRARY = LibraryIdentity(library_uuid="de131b32-af5c-5a84-8874-58e3dc0e2dcd", name="TestLib", root_path="/music")
_SONG = SongIdentity(library=_LIBRARY, normalized_path="a.mp3")


@pytest.mark.unit
class TestSongTagAssignmentFromRow:
    @pytest.mark.spec("20261221-073411-a-stored-tag-is-an-identity-of-namespace-name-and-value-with-no-per-song")
    @pytest.mark.proves("Where a song's tag came from and how sure it is belongs to the link between them")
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


@pytest.mark.unit
class TestSongTagAssignmentFromBatchRow:
    @pytest.mark.spec("20261221-073411-a-stored-tag-is-an-identity-of-namespace-name-and-value-with-no-per-song")
    @pytest.mark.proves("Where a song's tag came from and how sure it is belongs to the link between them")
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
