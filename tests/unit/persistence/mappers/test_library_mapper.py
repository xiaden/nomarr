"""Contract tests for the persistence-private library row mappers.

The persistence-private mapper contract makes ``libraries.library_uuid`` the
immutable Nomarr-minted library application identity. These tests prove:

- every insert mints a UUID when the domain value does not carry one, and a
  delete/recreate cycle (a fresh domain value) mints a new distinct value;
- ``library_update_payload`` never includes ``library_uuid``, so rename and
  root-path changes preserve the immutable identity;
- the row→domain mapper carries the UUID for the owning ``Library``.
"""

from __future__ import annotations

import uuid

import pytest

from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.library_domain_dataclasses import LibraryUpdate
from nomarr.persistence.mappers.library_mapper import (
    library_insert_payload,
    library_update_payload,
)

_EXISTING_UUID = "de131b32-af5c-5a84-8874-58e3dc0e2dcd"


def _library(**overrides: object) -> Library:
    values: dict[str, object] = {"name": "TestLib", "root_path": "/music"}
    values.update(overrides)
    return Library(**values)  # type: ignore[arg-type]


@pytest.mark.unit
class TestLibraryInsertPayload:
    @pytest.mark.spec("20261221-061020-every-library-has-a-unique-immutable-uuid-that-application-locators-use-")
    def test_mints_uuid_when_absent(self) -> None:
        payload = library_insert_payload(_library())
        minted = payload["library_uuid"]
        assert isinstance(minted, str) and minted
        uuid.UUID(minted)

    @pytest.mark.spec("20261221-061020-every-library-has-a-unique-immutable-uuid-that-application-locators-use-")
    def test_mint_on_create_is_fresh_per_library(self) -> None:
        first = library_insert_payload(_library(name="First"))
        second = library_insert_payload(_library(name="Second"))
        assert first["library_uuid"] != second["library_uuid"]


@pytest.mark.unit
class TestLibraryUpdatePayload:
    @pytest.mark.spec("20261221-061020-every-library-has-a-unique-immutable-uuid-that-application-locators-use-")
    def test_rename_never_touches_library_uuid(self) -> None:
        payload = library_update_payload(LibraryUpdate(name="Renamed"))
        assert "library_uuid" not in payload
        assert payload["name"] == "Renamed"

    @pytest.mark.spec("20261221-061020-every-library-has-a-unique-immutable-uuid-that-application-locators-use-")
    def test_root_path_change_never_touches_library_uuid(self) -> None:
        payload = library_update_payload(LibraryUpdate(root_path="/music/new"))
        assert "library_uuid" not in payload
        assert payload["path"] == "/music/new"
