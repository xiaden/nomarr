"""Real PostgreSQL evidence for semantic public projection boundaries.

These tests deliberately use only semantic facade inputs and reads.  PostgreSQL
is required because the assertions cover library-scoped predicates, independent
sessions, and the production carrier/projection path rather than a mocked
repository.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from nomarr.components.analytics.mood_analysis_comp import compute_mood_analysis
from nomarr.components.navidrome.descriptor_match_comp import (
    descriptor_for_locator,
    resolve_seed_descriptor_to_file,
)
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_command_dataclass import (
    LibraryIdentity,
    SongIdentity,
    SongScanUpdate,
    SongUpsertInput,
)
from nomarr.helpers.dataclasses.song_tag_dataclass import SongTagAssignment, TagRef
from nomarr.helpers.song_locator_codec import decode_song_locator

if TYPE_CHECKING:
    from collections.abc import Iterator

    from nomarr.persistence.db import Database


pytestmark = [pytest.mark.characterization, pytest.mark.requires_database]


def _identity(library: Library, path: str) -> SongIdentity:
    assert library.library_uuid is not None
    return SongIdentity(
        library=LibraryIdentity(library_uuid=library.library_uuid),
        normalized_path=path,
    )


def _upsert(db: Database, library: Library, *, title: str, artist: str) -> SongIdentity:
    identity = _identity(library, "shared/song.flac")
    result = db.library.add_song_to_library(
        SongUpsertInput(
            library=identity.library,
            path=f"{library.root_path}/shared/song.flac",
            scan=SongScanUpdate(
                normalized_path=identity.normalized_path,
                file_size=100,
                modified_time=1_000,
                duration_seconds=180.0,
            ),
        )
    )
    assert result == identity
    db.library.ensure_tag(TagRef(name="title", value=title))
    db.library.ensure_tag(TagRef(name="artist", value=artist))
    db.library.ensure_tag(TagRef(name="nom:mood-strict", value=f"{title}-strict", namespace="nom"))
    db.library.ensure_tag(TagRef(name="nom:mood-regular", value=f"{title}-regular", namespace="nom"))
    db.library.replace_song_tags(
        identity,
        [
            SongTagAssignment(name="title", value=title),
            SongTagAssignment(name="artist", value=artist),
            SongTagAssignment(name="album", value="Shared Album"),
            SongTagAssignment(name="nom:mood-strict", value=f"{title}-strict", namespace="nom"),
            SongTagAssignment(name="nom:mood-regular", value=f"{title}-regular", namespace="nom"),
        ],
    )
    return identity


def _new_library(db: Database, name: str, root: str) -> Library:
    return db.library.create_library(Library(name=name, root_path=root))


def _cleanup(db: Database, libraries: Iterator[Library] | tuple[Library, ...]) -> None:
    for library in libraries:
        db.library.remove_library(library)


@pytest.mark.spec("20261221-061056-analytics-must-expose-collection-and-mood-insights-through-a-stable-serv")
@pytest.mark.spec("20261221-061057-nomarr-s-navidrome-api-exchanges-portable-track-descriptors-never-databa")
@pytest.mark.spec("20261221-061020-every-library-has-a-unique-immutable-uuid-that-application-locators-use-")
@pytest.mark.integration
def test_public_facades_project_analytics_and_navidrome_by_uuid_without_leakage(db: Database) -> None:
    """Real semantic filtering keeps colliding paths and values library-local."""
    first = _new_library(db, "semantic-boundary first", "/tmp/semantic-boundary-first")
    second = _new_library(db, "semantic-boundary second", "/tmp/semantic-boundary-second")
    try:
        first_locator = _upsert(db, first, title="First Song", artist="First Artist")
        second_locator = _upsert(db, second, title="Second Song", artist="Second Artist")

        first_analysis = compute_mood_analysis(db, first)
        second_analysis = compute_mood_analysis(db, second)
        assert first_analysis["coverage"]["total_files"] == 1
        assert second_analysis["coverage"]["total_files"] == 1
        assert first_analysis["balance"]["strict"] == [{"mood": "First Song-strict", "count": 1}]
        assert second_analysis["balance"]["strict"] == [{"mood": "Second Song-strict", "count": 1}]
        assert "Second Song-strict" not in repr(first_analysis)
        assert "First Song-strict" not in repr(second_analysis)
        assert first_analysis["dominant_vibes"] != second_analysis["dominant_vibes"]

        first_descriptor = descriptor_for_locator(db, first_locator)
        second_descriptor = descriptor_for_locator(db, second_locator)
        assert first_descriptor is not None
        assert second_descriptor is not None
        assert first_descriptor["title"] == "First Song"
        assert second_descriptor["title"] == "Second Song"
        assert first_descriptor["nomarr_file_key"] != second_descriptor["nomarr_file_key"]
        decoded_first = decode_song_locator(first_descriptor["nomarr_file_key"] or "")
        decoded_second = decode_song_locator(second_descriptor["nomarr_file_key"] or "")
        assert decoded_first.library_uuid == first_locator.library.library_uuid
        assert decoded_second.library_uuid == second_locator.library.library_uuid
        assert decoded_first.library_uuid != decoded_second.library_uuid
        assert decoded_first.path == decoded_second.path == "shared/song.flac"

        resolved, error = resolve_seed_descriptor_to_file(db, first_descriptor)
        assert error == ""
        assert resolved == first_descriptor["nomarr_file_key"]
        assert "First Song" not in repr(second_descriptor)
    finally:
        _cleanup(db, (first, second))
