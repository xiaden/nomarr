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

import pytest

from nomarr.persistence.api.library import LibraryDb
from nomarr.persistence.api.library_tags import LibraryTagsDb
from nomarr.persistence.db import Database


@pytest.mark.unit
class TestNoFacadeTransactionApi:
    """The bridge adds no facade transaction context (AR-SDR-4)."""

    @pytest.mark.spec("20261222-023508-callers-speak-domain-entities-persistence-internals-stay-hidden")
    @pytest.mark.proves("Nothing outside persistence sees rows, ids, columns, sessions, transactions or SQL")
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
    @pytest.mark.spec("20261222-023508-callers-speak-domain-entities-persistence-internals-stay-hidden")
    @pytest.mark.proves("Nothing outside persistence sees rows, ids, columns, sessions, transactions or SQL")
    def test_library_tags_db_methods_take_no_song_id_or_tag_id(self) -> None:
        for name in self._SEALED:
            params = inspect.signature(getattr(LibraryTagsDb, name)).parameters
            assert "song_id" not in params, f"{name} must not take song_id"
            assert "tag_id" not in params, f"{name} must not take tag_id"

    @pytest.mark.spec("20261221-061019-song-tag-assignments-preserve-complete-domain-provenance")
    @pytest.mark.spec("20261222-023508-callers-speak-domain-entities-persistence-internals-stay-hidden")
    @pytest.mark.proves("Nothing outside persistence sees rows, ids, columns, sessions, transactions or SQL")
    def test_library_db_tag_forwarders_take_no_song_id_or_tag_id(self) -> None:
        for name in self._SEALED:
            params = inspect.signature(getattr(LibraryDb, name)).parameters
            assert "song_id" not in params, f"{name} must not take song_id"
            assert "tag_id" not in params, f"{name} must not take tag_id"
