"""Real (non-mocked) semantic boundary coverage for service/query behavior.

The migrated semantic read path was previously covered only through facade
mocks. These tests exercise it end-to-end against the real PostgreSQL
characterization database:

- ``LibraryFacade.get_song_tags(SongIdentity, nomarr_only=False)`` returns a
  typed ``FileTagsResult`` whose ``file_id`` is the opaque ``nom1`` locator of
  the same ``SongIdentity`` and whose tags match the seeded assignments.
- ``LibraryFacade.get_files_by_ids(list[SongIdentity])`` projects real
  persistence carriers back to the opaque locators of the inputs (no integer
  handle crosses the boundary).

Marked ``characterization`` + ``requires_database``; runs in the CI
 database-tests job. Local availability is reported by the test run; the
 testcontainer tier remains ``CI_DEFERRED`` unless a named CI run passes,
 and no ``CI_PASS`` is claimed locally.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from nomarr.facades.library import LibraryFacade
from nomarr.facades.library.config import LibraryFacadeConfig
from nomarr.helpers.dto.library_dto import FileTagsResult, SearchFilesResult
from nomarr.helpers.song_locator_codec import encode_song_locator


def _service(db) -> LibraryFacade:
    cfg = LibraryFacadeConfig(
        models_dir="/tmp/models",
        namespace="nom",
        tagger_version="test-v1",
    )
    return LibraryFacade(cfg=cfg, db=db, pipeline=MagicMock())


@pytest.mark.characterization
@pytest.mark.requires_database
class TestSongSemanticQueryBoundary:
    """Semantic read boundary against real persistence (no mocks)."""

    @pytest.mark.spec("20261221-061019-song-application-references-use-mutable-library-scoped-locators-not-gene")
    @pytest.mark.spec("20261221-061057-nomarr-s-navidrome-api-exchanges-portable-track-descriptors-never-databa")
    def test_get_song_tags_returns_opaque_locator_for_identity(self, db, seed_data):
        """The typed result carries the opaque locator of the same identity."""
        song = seed_data["song_identities"][0]
        result = _service(db).get_song_tags(song, nomarr_only=False)

        assert isinstance(result, FileTagsResult)
        assert result.file_id == encode_song_locator(song)
        assert result.file_id.startswith("nom1")
        assert not result.file_id.isdigit()
        # The real stored DB path for the seeded song, not a re-encoded input.
        assert result.path == "/tmp/test1/song1.flac"
        assert {tag.key: tag.value for tag in result.tags} == {
            "nom:mood-strict": "happy",
            "nom:genre": "rock",
        }

    @pytest.mark.spec("20261221-061019-song-application-references-use-mutable-library-scoped-locators-not-gene")
    @pytest.mark.spec("20261221-061057-nomarr-s-navidrome-api-exchanges-portable-track-descriptors-never-databa")
    def test_get_song_tags_cross_library_identity(self, db, seed_data):
        """A song in a different library resolves against the real read path.

        ``song_identities[2]`` lives in library 2 and has no seeded tag
        assignments, so only the typed contract and identity/round-trip
        consistency are asserted; an empty tag list is legitimate here.
        """
        song = seed_data["song_identities"][2]
        result = _service(db).get_song_tags(song, nomarr_only=False)

        assert isinstance(result, FileTagsResult)
        assert result.file_id == encode_song_locator(song)
        assert result.file_id.startswith("nom1")
        assert not result.file_id.isdigit()
        # The real stored DB path for the library-2 seeded song.
        assert result.path == "/tmp/test2/song3.flac"
        # No seeded tags on this song: the typed contract still holds.
        assert result.tags == []

    @pytest.mark.spec("20261221-061019-song-application-references-use-mutable-library-scoped-locators-not-gene")
    @pytest.mark.spec("20261221-061057-nomarr-s-navidrome-api-exchanges-portable-track-descriptors-never-databa")
    def test_get_files_by_ids_round_trips_semantic_locators(self, db, seed_data):
        """Query carriers project back to the opaque locators of the inputs."""
        songs = list(seed_data["song_identities"][:2])
        result = _service(db).get_files_by_ids(songs)

        assert isinstance(result, SearchFilesResult)
        assert result.total == 2
        assert {song.file_id for song in result.songs} == {encode_song_locator(s) for s in songs}
