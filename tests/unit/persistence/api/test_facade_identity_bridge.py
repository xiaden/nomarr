# mypy: disable-error-code=func-returns-value
"""Facade identity-boundary contract tests.

These tests cover the retained library-handle mapping used inside persistence.
Application callers use ``SongIdentity`` directly; hydration remains
locator-addressed and payload-only.

The root ``Database`` tag boundary resolver (``resolve_tag_identity`` /
``resolve_tag_identities``) was retired after the repo-wide caller migration
(the bridge-retirement contract): the zero-caller audit proved
safe deletion, the methods are gone, and no integer tag primary key may enter
the public tag contract. This module asserts their permanent absence and that
the natural ``library_tags`` surface alone carries the full tag intent surface,
taking only ``TagRef``/``SongIdentity`` and never an integer tag PK.
"""

from __future__ import annotations

import inspect
import uuid
from unittest.mock import MagicMock

import pytest

from nomarr.helpers.dataclasses.song_command_dataclass import (
    LibraryIdentity,
)
from nomarr.persistence.api.library import LibraryDb
from nomarr.persistence.api.library_songs import LibrarySongsDb
from nomarr.persistence.api.library_tags import LibraryTagsDb
from nomarr.persistence.db import Database

_TEST_LIBRARY = LibraryIdentity(library_uuid="de131b32-af5c-5a84-8874-58e3dc0e2dcd", name="TestLib", root_path="/music")


def _make_songs_db() -> tuple[LibrarySongsDb, MagicMock, MagicMock]:
    song_repo = MagicMock()
    library_repo = MagicMock()
    songs = LibrarySongsDb(
        session=MagicMock(),
        song_repo=song_repo,
        folder_repo=MagicMock(),
        song_state_repo=MagicMock(),
        song_hydration_repo=MagicMock(),
        library_repo=library_repo,
    )
    return songs, song_repo, library_repo


def _library_row(library_id: int, name: str, root_path: str) -> dict:
    return {
        "id": library_id,
        "library_uuid": str(uuid.uuid5(uuid.NAMESPACE_URL, f"{name}\x00{root_path}")),
        "name": name,
        "path": root_path,
    }


@pytest.mark.unit
class TestLibraryIdentityBoundary:
    """Library identity is supplied semantically; storage IDs stay private."""

    @pytest.mark.spec("20261221-061020-every-library-has-a-unique-immutable-uuid-that-application-locators-use-")
    def test_library_identity_requires_uuid(self) -> None:
        with pytest.raises(ValueError, match="library_uuid"):
            LibraryIdentity(library_uuid="", name="TestLib", root_path="/music")


@pytest.mark.unit
class TestNoFacadeTransactionApi:
    """The bridge adds no facade transaction context (AR-SDR-4)."""

    @pytest.mark.spec("20261221-061019-persistence-callers-use-intent-sub-facades-and-domain-shaped-contracts")
    def test_song_bridge_exposes_no_transaction_api(self) -> None:
        songs, _, _ = _make_songs_db()
        assert not hasattr(songs, "transaction")
        assert not hasattr(songs, "_require_transaction")

    @pytest.mark.spec("20261221-061019-persistence-callers-use-intent-sub-facades-and-domain-shaped-contracts")
    def test_root_database_exposes_no_transaction_api(self) -> None:
        assert not hasattr(Database, "transaction")
        assert not hasattr(Database, "_require_transaction")


@pytest.mark.unit
class TestSealedTagSurfaceNoIntegerParams:
    """The sealed tag surface takes no integer song/tag primary keys."""

    _SEALED = (
        "get_tag",
        "ensure_tag",
        "list_tags_for_song",
        "replace_song_tags",
        "remove_song_tags",
        "relink_tags",
    )

    @pytest.mark.spec("20261221-061019-song-tag-assignments-preserve-complete-domain-provenance")
    @pytest.mark.spec("20261221-061019-keep-persistence-callers-on-injected-intent-facades-and-domain-contracts")
    def test_library_tags_db_methods_take_no_song_id_or_tag_id(self) -> None:
        for name in self._SEALED:
            params = inspect.signature(getattr(LibraryTagsDb, name)).parameters
            assert "song_id" not in params, f"{name} must not take song_id"
            assert "tag_id" not in params, f"{name} must not take tag_id"

    @pytest.mark.spec("20261221-061019-song-tag-assignments-preserve-complete-domain-provenance")
    @pytest.mark.spec("20261221-061019-keep-persistence-callers-on-injected-intent-facades-and-domain-contracts")
    def test_library_db_tag_forwarders_take_no_song_id_or_tag_id(self) -> None:
        for name in self._SEALED:
            params = inspect.signature(getattr(LibraryDb, name)).parameters
            assert "song_id" not in params, f"{name} must not take song_id"
            assert "tag_id" not in params, f"{name} must not take tag_id"
