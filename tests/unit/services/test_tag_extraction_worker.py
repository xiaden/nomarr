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


@pytest.mark.spec("20261222-044505-hydration-takes-only-source-metadata-from-a-file-s-nomarr-namespace-and-")
@pytest.mark.spec("20261221-061019-song-hydration-is-an-atomic-idempotent-intent-with-bounded-batch-commits")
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


# Spec: while a lifecycle operation (a tag write) holds the library, hydration is refused. The
# worker backs off between attempts instead of claiming and re-reading a file every few
# milliseconds, says so once per deferral period, and goes back to work when the refusal ends.
@pytest.mark.spec("20261222-034800-library-lifecycle-work-is-admitted-through-one-shared-boundary")
@pytest.mark.spec("20261221-061019-song-hydration-is-an-atomic-idempotent-intent-with-bounded-batch-commits")
def test_a_deferred_hydration_backs_off_logs_once_and_resumes(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    import threading

    from nomarr.helpers.exceptions import LibraryOperationConflict
    from nomarr.services.workers import tag_extraction_worker as module

    monkeypatch.setattr(module, "HYDRATION_DEFER_INITIAL_S", 0.05)
    monkeypatch.setattr(module, "HYDRATION_DEFER_MAX_S", 0.2)
    monkeypatch.setattr(module, "discover_and_claim_file_for_tags", lambda _db, _worker: _locator())
    monkeypatch.setattr(module, "release_claims_for_worker", lambda *_a: 0)
    monkeypatch.setattr(module, "_extract_hydrate_input", lambda _db, _song: object())
    stop = threading.Event()
    refusals = 6
    attempts: list[bool] = []

    def refuse_while_writing(_db: object, _batch: object, _failed: object) -> int:
        refused = len(attempts) < refusals
        attempts.append(refused)
        if refused:
            raise LibraryOperationConflict("hydration", scan_state="not_scanned", tag_write_state="writing")
        stop.set()  # the write ended and this file hydrated: nothing more to watch
        return 1

    monkeypatch.setattr(module, "_hydrate_batch", refuse_while_writing)
    worker = module.TagExtractionWorker(MagicMock(), stop_event=stop)
    waits: list[float] = []
    monkeypatch.setattr(worker, "_wait_unless_interrupted", waits.append)
    caplog.set_level("INFO")

    worker.run()  # in this thread; returns once the hydration after the refusals sets stop

    # Each refusal waits before the next claim, doubling to the cap instead of spinning.
    assert waits == [0.05, 0.1, 0.2, 0.2, 0.2, 0.2]
    assert attempts == [True] * refusals + [False]
    messages = [r.getMessage() for r in caplog.records]
    assert sum("Hydration deferred" in m for m in messages) == 1
    assert sum("Hydration resumed" in m for m in messages) == 1
