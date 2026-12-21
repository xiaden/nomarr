"""Regression tests for ``sync_file_to_library``.

Covers the bounded caller journey after the workflow moved to the typed
``SongUpsertInput``/``SongIdentity`` contract. The workflow must remain
behaviorally equivalent:

- the slow path upserts and forwards the semantic ``SongIdentity`` result,
- the fast path forwards a caller-supplied ``SongIdentity`` without upserting,
- exceptions are caught and logged as before.

No generated integer id, row mirror, or resolver crosses the workflow.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_command_dataclass import (
    LibraryIdentity,
    SongIdentity,
)
from nomarr.workflows.library.sync_file_to_library_wf import sync_file_to_library

WF = "nomarr.workflows.library.sync_file_to_library_wf"


def _library() -> Library:
    return Library(name="Rock Library", root_path="/music")


def _identity() -> SongIdentity:
    library = _library()
    return SongIdentity(
        library=LibraryIdentity(
            library_uuid=library.library_uuid or "00000000-0000-0000-0000-000000000000",
            name=library.name,
            root_path=library.root_path,
        ),
        normalized_path="song.mp3",
    )


def _metadata() -> dict:
    return {"duration": 223.5, "all_tags": {"artist": "x"}, "nom_tags": {}}


@pytest.mark.spec("20261221-061019-library-lifecycle-admission-serializes-scans-hydration-and-tag-writes")
@pytest.mark.unit
@pytest.mark.mocked
def test_sync_fast_path_preserves_lifecycle_conflict() -> None:
    """The sync workflow does not downgrade an admission conflict to a warning."""
    from nomarr.helpers.exceptions import LibraryOperationConflict

    db = MagicMock()
    conflict = LibraryOperationConflict("hydrate", scan_state="not_scanned", tag_write_state="writing")
    with patch(f"{WF}._sync_tags_and_entities", side_effect=conflict), pytest.raises(LibraryOperationConflict):
        sync_file_to_library(
            db,
            "/music/song.mp3",
            _metadata(),
            namespace="nom",
            tagged_version=None,
            library=None,
            song=_identity(),
        )
