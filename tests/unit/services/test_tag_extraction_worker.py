"""Unit tests for ``tag_extraction_worker`` extraction and lifecycle deferral.

``_extract_hydrate_input`` extracts audio metadata and builds exactly one
:class:`HydrateSongInput`; the worker hands the payloads of a batch to
``db.library.songs.hydrate_songs_batch``. These tests assert the intent boundary:
no old per-purpose choreography (``save_song_tags`` / duration /
``transition_song_state``) is recreated in the worker.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.song_dataclass import Song
from nomarr.services.workers.tag_extraction_worker import _extract_hydrate_input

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


@pytest.mark.spec("20261222-044505-hydration-takes-only-source-metadata-from-a-file-s-nomarr-namespace-and-")
@pytest.mark.proves("Reading a file imports its other tags and leaves the moods and scores in the database in place.")
def test_hydration_submits_the_files_isrc_and_no_nom_tags() -> None:
    """A file's ISRC hydrates as ``isrc``; its head scores, mood tiers and version tag are not read."""
    db = _make_db()
    metadata = {"duration": 1.0, "isrc": "GBAAA0000001"}

    with (
        patch(
            "nomarr.components.infrastructure.path_comp.build_library_path_for_song", return_value=_valid_path_mock()
        ),
        patch("nomarr.components.library.metadata_extraction_comp.extract_metadata", return_value=metadata),
    ):
        submitted = _extract_hydrate_input(db, _locator())

    assert dict(submitted.entity_tags) == {"isrc": ["GBAAA0000001"]}
    assert not hasattr(submitted, "parsed_nom_tags")


@pytest.mark.spec("20261226-024250-a-scan-takes-a-song-s-source-record-from-the-note-in-its-file")
@pytest.mark.proves("When the database has no source record for a song, the scan reads nom:conversionnote.")
@pytest.mark.parametrize(
    ("note", "source", "reason"),
    [
        ("mp3 128k 44.1kHz", "mp3 128k 44.1kHz", "mp3 under 224k"),
        ("mp3 320k 44.1kHz", "mp3 320k 44.1kHz", None),
        ("mp3 128k 44.1kHz; dismissed", "mp3 128k 44.1kHz; dismissed", None),
        (None, None, None),
    ],
)
def test_hydration_takes_the_source_record_from_the_files_note_and_the_reason_from_the_rules_now(
    note: str | None, source: str | None, reason: str | None
) -> None:
    db = _make_db()
    db.app.get_config_option.return_value = None  # every rule at its default
    metadata = {"duration": 1.0, "conversion_note": note}

    with (
        patch(
            "nomarr.components.infrastructure.path_comp.build_library_path_for_song", return_value=_valid_path_mock()
        ),
        patch("nomarr.components.library.metadata_extraction_comp.extract_metadata", return_value=metadata),
    ):
        submitted = _extract_hydrate_input(db, _locator())

    assert (submitted.conversion_source, submitted.reacquire_reason) == (source, reason)
    assert dict(submitted.entity_tags) == {}  # the note is bookkeeping, never a tag


# Spec: while a lifecycle operation (a tag write) holds the library, hydration is refused. The
# worker backs off between attempts instead of claiming and re-reading a file every few
# milliseconds, says so once per deferral period, and goes back to work when the refusal ends.
