"""Tests for tag query operations in ``nomarr.facades.tagging``.

Focused coverage for the natural-identity query path (``get_tag_songs``): the
service threads a complete ``TagRef`` into the query components without integer
conversion, preserves the public response shape, and emits an opaque ``nom1``
SongLocator token as each song's ``file_id`` (never a generated integer). A
missing natural identity stays a deterministic empty result.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from nomarr.facades.tagging import TaggingFacade, TaggingFacadeConfig
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.song_dataclass import Song
from nomarr.helpers.dataclasses.song_tag_dataclass import SongTagAssignment, TagRef
from nomarr.helpers.exceptions import TagNotFoundError
from nomarr.helpers.song_locator_codec import encode_song_locator

_LIBRARY_UUID = "6313b0d3-d270-4a8e-9e0d-21e8255107e3"
_LIBRARY = Library(name="Music", root_path="/music", library_uuid=_LIBRARY_UUID)


def _make_service(*, db: MagicMock | None = None) -> TaggingFacade:
    """Build a minimal TaggingFacade for query tests."""
    return TaggingFacade(
        database=db or MagicMock(),
        cfg=TaggingFacadeConfig(
            models_dir="models",
            namespace="nom",
            version_tag_key="nom:version",
        ),
        pipeline=MagicMock(),
        config_service=MagicMock(),
    )


def _song(song_id: int) -> Song:
    """Build a minimal domain ``Song`` for facade song-read mocks."""
    return Song(
        path=f"/music/{song_id}.flac",
        normalized_path=f"music/{song_id}.flac",
        file_size=0,
        modified_time=0,
        duration_seconds=None,
        chromaprint=None,
        needs_tagging=False,
        tagged=True,
        calibration_hash=None,
        write_claimed_by=None,
        last_tagged_at=None,
        scanned_at=None,
        created_at=0,
    )


def _song_identity(song_id: int) -> SongIdentity:
    return SongIdentity(
        library=LibraryIdentity(library_uuid=_LIBRARY_UUID, name="Music", root_path="/music"),
        normalized_path=f"music/{song_id}.flac",
    )


def _wire_projection(db: MagicMock, songs: list[Song]) -> None:
    db.library.list_libraries.return_value = [_LIBRARY]
    by_path = {song.normalized_path: song for song in songs}

    def _resolve(requested: list[SongIdentity]) -> list[Song]:
        return [by_path[r.normalized_path] for r in requested if r.normalized_path in by_path]

    db.library.list_songs_by_identity.side_effect = _resolve


class TestGetTagSongs:
    """Tests for ``TaggingQueryMixin.get_tag_songs``."""

    @pytest.mark.spec("20261221-061019-library-tag-files-are-projections-reconciled-from-database-truth-by-an-e")
    @pytest.mark.spec("20261221-073410-a-song-locator-s-wire-form-is-the-nom1-prefix-plus-unpadded-url-safe-bas")
    @pytest.mark.unit
    @pytest.mark.mocked
    @pytest.mark.proves("Outside persistence a song is addressed only by an opaque token")
    def test_threads_natural_identity_without_integer_conversion(self) -> None:
        """A complete TagRef flows to the components; no tag PK is ever parsed."""
        service = _make_service()
        electronic = TagRef(name="genre", value="Electronic")
        service.db.library.get_tag.return_value = electronic
        song = _song(1)
        _wire_projection(service.db, [song])
        # Both the metadata listing (limit=50, offset=0) and the count (limit=None)
        # route through the same natural song lookup.
        service.db.library.find_songs_with_tag.return_value = (song,)
        service.db.library.get_song.return_value = song
        service.db.library.list_tags_for_song.return_value = (
            SongTagAssignment(name="title", value="Neon"),
            SongTagAssignment(name="artist", value="Synthwave Artist"),
            SongTagAssignment(name="album", value="Retro"),
        )

        result = service.get_tag_songs(electronic, limit=50, offset=0)

        assert result["total"] == 1
        assert len(result["songs"]) == 1
        assert result["songs"][0]["file_id"] == encode_song_locator(_song_identity(1))
        assert result["songs"][0]["file_id"].startswith("nom1")
        assert result["songs"][0]["title"] == "Neon"
        assert result["songs"][0]["artist"] == "Synthwave Artist"
        assert result["songs"][0]["album"] == "Retro"
        assert result["songs"][0]["path"] == "/music/1.flac"

        # The natural identity is forwarded unchanged; the list and count lookups
        # both use ``find_songs_with_tag`` with the exact natural identity.
        assert service.db.library.find_songs_with_tag.call_args_list == [
            ((electronic,), {"limit": 50, "offset": 0}),
            ((electronic,), {"limit": None}),
        ]

    @pytest.mark.spec("20261221-101950-a-request-naming-a-missing-entity-fails-closed")
    @pytest.mark.unit
    @pytest.mark.mocked
    @pytest.mark.proves("it is refused or returns nothing")
    def test_missing_natural_identity_is_not_found(self) -> None:
        """A tag that no longer exists is refused as not found, which the route answers 404."""
        service = _make_service()
        ghost = TagRef(name="genre", value="Does Not Exist")
        service.db.library.get_tag.return_value = None
        service.db.library.find_songs_with_tag.return_value = ()

        with pytest.raises(TagNotFoundError):
            service.get_tag_songs(ghost, limit=50, offset=0)

        service.db.library.get_song.assert_not_called()


class TestPendingWrites:
    """The pending count and the commit button see every file the write job would take."""

    @pytest.mark.spec("20261221-061019-library-tag-files-are-projections-reconciled-from-database-truth-by-an-e")
    @pytest.mark.unit
    @pytest.mark.mocked
    @pytest.mark.proves("pending work must be observable and committable without blocking the request")
    def test_files_with_stale_tags_count_and_commit_starts_the_write(self) -> None:
        """After clean_nom_tags the songs are only tags_not_fresh: they still count and commit writes them."""
        service = _make_service()
        library = Library(name="music", root_path="/music", library_uuid="2621ebfb-71ff-4168-a812-5342ca310e8c")
        with (
            patch("nomarr.facades.tagging.query.list_all_libraries", return_value=[library]),
            patch("nomarr.facades.tagging.query.count_files_needing_reconciliation", return_value=4),
        ):
            assert service.get_pending_commit_count() == 4
            result = service.commit_pending_tags()

        assert (result["started"], result["pending_files"]) == (True, 4)
        service._pipeline.start_write.assert_called_once_with(library, "none")
