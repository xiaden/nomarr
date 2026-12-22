"""Unit tests for ``tag_extraction_worker`` single-intent hydration.

``TagExtractionWorker._process_file`` extracts audio metadata and submits
exactly one :class:`HydrateSongInput` to ``db.library.songs.hydrate_song``.
These tests assert the intent boundary: no old per-purpose choreography
(``save_song_tags`` / duration / ``transition_song_state``) is recreated in
the worker.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.song_dataclass import Song
from nomarr.services.workers.tag_extraction_worker import _process_file

pytestmark = [pytest.mark.unit, pytest.mark.mocked]


def _locator(normalized_path: str = "track.flac") -> SongIdentity:
    return SongIdentity(
        library=LibraryIdentity(library_uuid="11111111-1111-1111-1111-111111111111"),
        normalized_path=normalized_path,
    )


def _song_doc() -> Song:
    return Song(
        path="/music/lib/track.flac",
        normalized_path="track.flac",
        file_size=100,
        modified_time=1000,
        duration_seconds=None,
        chromaprint=None,
        needs_tagging=False,
        is_valid=True,
        tagged=False,
        calibration_hash=None,
        write_claimed_by=None,
        last_tagged_at=None,
        scanned_at=None,
        created_at=1000,
    )


def _make_db() -> MagicMock:
    db = MagicMock()
    db.library.get_song.return_value = _song_doc()
    return db


def _valid_path_mock() -> MagicMock:
    path = MagicMock()
    path.is_valid.return_value = True
    return path


@pytest.mark.spec("20261222-034800-library-lifecycle-work-is-admitted-through-one-shared-boundary")
@pytest.mark.unit
@pytest.mark.mocked
def test_process_file_preserves_lifecycle_conflict() -> None:
    """Hydration admission conflicts propagate without worker-side error mutation."""
    from nomarr.helpers.exceptions import LibraryOperationConflict

    db = _make_db()
    conflict = LibraryOperationConflict("hydrate", scan_state="not_scanned", tag_write_state="writing")
    db.library.songs.hydrate_song.side_effect = conflict
    path_mock = _valid_path_mock()
    metadata = {"duration": 1.0}

    with (
        patch("nomarr.components.infrastructure.path_comp.build_library_path_from_input", return_value=path_mock),
        patch("nomarr.components.library.metadata_extraction_comp.extract_metadata", return_value=metadata),
        patch("nomarr.components.tagging.tag_parsing_comp.parse_tag_values", return_value={}),
        patch("nomarr.components.metadata.entity_seeding_comp.extract_entity_tag_mapping", return_value={}),
        patch("nomarr.components.metadata.metadata_cache_comp.compute_metadata_cache_fields", return_value={}),
        pytest.raises(LibraryOperationConflict),
    ):
        _process_file(db, _locator())


@pytest.mark.spec("20261222-044505-hydration-takes-only-source-metadata-from-a-file-s-nomarr-namespace-and-")
@pytest.mark.spec("20261221-061019-song-hydration-is-an-atomic-idempotent-intent-with-bounded-batch-commits")
def test_hydration_submits_the_files_isrc_and_no_nom_tags() -> None:
    """A file's ISRC hydrates as ``isrc``; its head scores, mood tiers and version tag are not read."""
    db = _make_db()
    metadata = {"duration": 1.0, "isrc": "GBAAA0000001"}

    with (
        patch(
            "nomarr.components.infrastructure.path_comp.build_library_path_from_input", return_value=_valid_path_mock()
        ),
        patch("nomarr.components.library.metadata_extraction_comp.extract_metadata", return_value=metadata),
    ):
        _process_file(db, _locator())

    submitted = db.library.songs.hydrate_song.call_args.args[1]
    assert dict(submitted.entity_tags) == {"isrc": ["GBAAA0000001"]}
    assert not hasattr(submitted, "parsed_nom_tags")
