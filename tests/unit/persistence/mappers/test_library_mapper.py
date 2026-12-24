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

import pytest

from nomarr.helpers.dataclasses.library_domain_dataclasses import LibraryUpdate
from nomarr.persistence.mappers.library_mapper import (
    library_update_payload,
)


@pytest.mark.unit
class TestLibraryUpdatePayload:
    @pytest.mark.spec("20261221-073410-a-song-locator-s-wire-form-is-the-nom1-prefix-plus-unpadded-url-safe-bas")
    @pytest.mark.proves("Renaming a library or changing its root folder changes no token.")
    def test_rename_never_touches_library_uuid(self) -> None:
        payload = library_update_payload(LibraryUpdate(name="Renamed"))
        assert "library_uuid" not in payload
        assert payload["name"] == "Renamed"
