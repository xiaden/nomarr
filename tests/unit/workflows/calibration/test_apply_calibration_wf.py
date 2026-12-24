"""Tests for calibration apply chunking without DB-read caches."""

from __future__ import annotations

import importlib
from typing import Any
from unittest.mock import MagicMock

import pytest

from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.song_tag_dataclass import (
    CalibrationMoodMarker,
    MoodBatchResult,
    MoodReplacementCommand,
)

apply_module = importlib.import_module("nomarr.workflows.calibration.apply_calibration_wf")

_CALIBRATION_VERSION = "0123456789abcdef0123456789abcdef"


def _song_identity(index: int) -> SongIdentity:
    return SongIdentity(
        library=LibraryIdentity(library_uuid="library-1", name="Music", root_path="/music"),
        normalized_path=f"file-{index}.flac",
    )


@pytest.mark.unit
@pytest.mark.mocked
class TestApplyCalibrationWorkflow:
    """Tests for chunk-limited calibration apply."""

    @pytest.mark.spec("20261221-101950-mood-tiers-and-shares-are-derived-from-stored-raw-scores")
    @pytest.mark.spec("20261221-061020-recalibration-updates-the-database-only-writing-to-audio-files-is-a-sepa")
    @pytest.mark.proves("then marks the file's tags as not fresh")
    def test_flushes_deferred_writes_per_chunk_limit(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Chunk size should bound each deferred batch flush even without read prefetching."""
        db = MagicMock()
        db.app.song_state_membership.return_value = {apply_module.STATE_TAGS_CURRENT}
        db.app.song_state_memberships.side_effect = lambda songs: {s: {apply_module.STATE_TAGS_CURRENT} for s in songs}
        db.library.tags.replace_mood_tags_batch.side_effect = lambda commands: MoodBatchResult(
            "UPDATED", len(commands), len(commands), changed_songs=tuple(command.song for command in commands)
        )
        update_file_calibration_hashes_batch = MagicMock()
        transition_song_state = MagicMock()
        write_calls: list[str] = []

        monkeypatch.setattr(apply_module, "discover_heads", MagicMock(return_value=[{"head": "mood"}]))
        monkeypatch.setattr(apply_module, "load_calibration_lookup", MagicMock(return_value={}))
        monkeypatch.setattr(apply_module, "get_calibration_version", MagicMock(return_value=_CALIBRATION_VERSION))
        monkeypatch.setattr(apply_module, "transition_song_state", transition_song_state)
        monkeypatch.setattr(
            apply_module,
            "update_file_calibration_hashes_batch",
            update_file_calibration_hashes_batch,
        )

        def _write_calibrated_tags(*, db: MagicMock, params: Any, batch_ctx: Any | None = None) -> bool:
            assert batch_ctx is not None
            file_path = params.file_path
            write_calls.append(file_path)
            with batch_ctx._lock:
                index = int(file_path.rsplit("-", 1)[1].split(".", 1)[0])
                batch_ctx.pending_mood_commands.append(
                    MoodReplacementCommand(
                        song=_song_identity(index),
                        assignments=None,
                        marker=CalibrationMoodMarker.calibrated(_CALIBRATION_VERSION),
                    )
                )
                batch_ctx.pending_calibration_hashes.append((_song_identity(index), _CALIBRATION_VERSION))
            return True

        monkeypatch.setattr(apply_module, "write_calibrated_tags_wf", _write_calibrated_tags)

        paths = [f"/music/file-{idx}.flac" for idx in range(5)]
        result = apply_module.apply_calibration_wf(
            db=db,
            paths=paths,
            models_dir="/models",
            namespace="nom",
            version_tag_key="nom_version",
            calibrate_heads=False,
            max_write_workers=1,
            prefetch_chunk_size=2,
        )

        assert result.processed == 5
        assert result.failed == 0
        assert write_calls == paths
        assert [len(call.args[0]) for call in db.library.tags.replace_mood_tags_batch.call_args_list] == [2, 2, 1]
        assert [len(call.args[1]) for call in update_file_calibration_hashes_batch.call_args_list] == [2, 2, 1]
        # Each chunk queues its changed songs in one transition: every song, once.
        assert [call.args[1] for call in transition_song_state.call_args_list] == [
            [_song_identity(0), _song_identity(1)],
            [_song_identity(2), _song_identity(3)],
            [_song_identity(4)],
        ]
        assert {call.args[2:] for call in transition_song_state.call_args_list} == {
            (apply_module.STATE_TAGS_CURRENT, apply_module.STATE_TAGS_NOT_FRESH)
        }

    @pytest.mark.spec("20261221-101950-mood-tiers-and-shares-are-derived-from-stored-raw-scores")
    @pytest.mark.spec("20261221-061020-recalibration-updates-the-database-only-writing-to-audio-files-is-a-sepa")
    @pytest.mark.proves("then marks the file's tags as not fresh")
    def test_mood_flush_failure_reports_files_and_skips_hashes(self, monkeypatch: pytest.MonkeyPatch) -> None:
        db = MagicMock()
        db.app.song_state_membership.return_value = {apply_module.STATE_TAGS_CURRENT}
        db.app.song_state_memberships.side_effect = lambda songs: {s: {apply_module.STATE_TAGS_CURRENT} for s in songs}
        db.library.tags.replace_mood_tags_batch.return_value = MoodBatchResult("INFRA_FAILURE", 1)
        update_hashes = MagicMock()
        transition_song_state = MagicMock()
        monkeypatch.setattr(apply_module, "discover_heads", MagicMock(return_value=[{"head": "mood"}]))
        monkeypatch.setattr(apply_module, "load_calibration_lookup", MagicMock(return_value={}))
        monkeypatch.setattr(apply_module, "get_calibration_version", MagicMock(return_value=_CALIBRATION_VERSION))
        monkeypatch.setattr(apply_module, "update_file_calibration_hashes_batch", update_hashes)
        monkeypatch.setattr(apply_module, "transition_song_state", transition_song_state)

        def _write(*, batch_ctx: Any, **_: Any) -> bool:
            with batch_ctx._lock:
                batch_ctx.pending_mood_commands.append(
                    MoodReplacementCommand(
                        song=_song_identity(1),
                        assignments=None,
                        marker=CalibrationMoodMarker.calibrated(_CALIBRATION_VERSION),
                    )
                )
                batch_ctx.pending_calibration_hashes.append((_song_identity(1), _CALIBRATION_VERSION))
            return True

        monkeypatch.setattr(apply_module, "write_calibrated_tags_wf", _write)
        result = apply_module.apply_calibration_wf(
            db=db,
            paths=["/music/file.flac"],
            models_dir="/models",
            namespace="nom",
            version_tag_key="nom_version",
            calibrate_heads=False,
            max_write_workers=1,
            prefetch_chunk_size=1,
        )

        assert (result.processed, result.failed) == (0, 1)
        update_hashes.assert_not_called()
        transition_song_state.assert_not_called()

    @pytest.mark.spec("20261221-101950-mood-tiers-and-shares-are-derived-from-stored-raw-scores")
    @pytest.mark.spec("20261221-061020-recalibration-updates-the-database-only-writing-to-audio-files-is-a-sepa")
    @pytest.mark.proves("then marks the file's tags as not fresh")
    def test_invalid_value_batch_reports_files_without_hashes_or_transition(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """An INVALID_VALUE batch fails the whole chunk: no hash update, no reconciliation marking, no retry."""
        db = MagicMock()
        db.app.song_state_membership.return_value = {apply_module.STATE_TAGS_CURRENT}
        db.app.song_state_memberships.side_effect = lambda songs: {s: {apply_module.STATE_TAGS_CURRENT} for s in songs}
        db.library.tags.replace_mood_tags_batch.return_value = MoodBatchResult("INVALID_VALUE", 1)
        update_hashes = MagicMock()
        transition_song_state = MagicMock()
        monkeypatch.setattr(apply_module, "discover_heads", MagicMock(return_value=[{"head": "mood"}]))
        monkeypatch.setattr(apply_module, "load_calibration_lookup", MagicMock(return_value={}))
        monkeypatch.setattr(apply_module, "get_calibration_version", MagicMock(return_value=_CALIBRATION_VERSION))
        monkeypatch.setattr(apply_module, "update_file_calibration_hashes_batch", update_hashes)
        monkeypatch.setattr(apply_module, "transition_song_state", transition_song_state)

        def _write(*, batch_ctx: Any, **_: Any) -> bool:
            with batch_ctx._lock:
                batch_ctx.pending_mood_commands.append(
                    MoodReplacementCommand(
                        song=_song_identity(1),
                        assignments=None,
                        marker=CalibrationMoodMarker.calibrated(_CALIBRATION_VERSION),
                    )
                )
                batch_ctx.pending_calibration_hashes.append((_song_identity(1), _CALIBRATION_VERSION))
            return True

        monkeypatch.setattr(apply_module, "write_calibrated_tags_wf", _write)
        result = apply_module.apply_calibration_wf(
            db=db,
            paths=["/music/file.flac"],
            models_dir="/models",
            namespace="nom",
            version_tag_key="nom_version",
            calibrate_heads=False,
            max_write_workers=1,
            prefetch_chunk_size=1,
        )

        assert (result.processed, result.failed) == (0, 1)
        db.library.tags.replace_mood_tags_batch.assert_called_once()
        update_hashes.assert_not_called()
        transition_song_state.assert_not_called()

    @pytest.mark.spec("20261221-101950-mood-tiers-and-shares-are-derived-from-stored-raw-scores")
    @pytest.mark.spec("20261221-061020-recalibration-updates-the-database-only-writing-to-audio-files-is-a-sepa")
    @pytest.mark.proves("then marks the file's tags as not fresh")
    def test_missing_locator_batch_reports_files_without_retry_or_hashes(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """A typed MISSING_LOCATOR batch is a failure for the whole chunk and is not retried."""
        db = MagicMock()
        db.app.song_state_membership.return_value = {apply_module.STATE_TAGS_CURRENT}
        db.app.song_state_memberships.side_effect = lambda songs: {s: {apply_module.STATE_TAGS_CURRENT} for s in songs}
        db.library.tags.replace_mood_tags_batch.return_value = MoodBatchResult("MISSING_LOCATOR", 1)
        update_hashes = MagicMock()
        transition_song_state = MagicMock()
        monkeypatch.setattr(apply_module, "discover_heads", MagicMock(return_value=[{"head": "mood"}]))
        monkeypatch.setattr(apply_module, "load_calibration_lookup", MagicMock(return_value={}))
        monkeypatch.setattr(apply_module, "get_calibration_version", MagicMock(return_value=_CALIBRATION_VERSION))
        monkeypatch.setattr(apply_module, "update_file_calibration_hashes_batch", update_hashes)
        monkeypatch.setattr(apply_module, "transition_song_state", transition_song_state)

        def _write(*, batch_ctx: Any, **_: Any) -> bool:
            with batch_ctx._lock:
                batch_ctx.pending_mood_commands.append(
                    MoodReplacementCommand(
                        song=_song_identity(1),
                        assignments=None,
                        marker=CalibrationMoodMarker.calibrated(_CALIBRATION_VERSION),
                    )
                )
                batch_ctx.pending_calibration_hashes.append((_song_identity(1), _CALIBRATION_VERSION))
            return True

        monkeypatch.setattr(apply_module, "write_calibrated_tags_wf", _write)
        result = apply_module.apply_calibration_wf(
            db=db,
            paths=["/music/file.flac"],
            models_dir="/models",
            namespace="nom",
            version_tag_key="nom_version",
            calibrate_heads=False,
            max_write_workers=1,
            prefetch_chunk_size=1,
        )

        assert (result.processed, result.failed) == (0, 1)
        db.library.tags.replace_mood_tags_batch.assert_called_once()
        update_hashes.assert_not_called()
        transition_song_state.assert_not_called()

    @pytest.mark.spec("20261221-061020-recalibration-updates-the-database-only-writing-to-audio-files-is-a-sepa")
    @pytest.mark.spec("20261222-043633-a-head-score-is-the-head-output-s-calibrated-score-and-a-head-output-wit")
    @pytest.mark.proves(
        "A calibration change re-publishes the scores and queues a file write only for songs whose scores changed."
    )
    def test_only_songs_whose_generated_tags_changed_are_queued_for_a_file_rewrite(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        changed, unchanged = _song_identity(1), _song_identity(2)
        db = MagicMock()
        db.app.song_state_membership.return_value = {apply_module.STATE_TAGS_CURRENT}
        db.app.song_state_memberships.side_effect = lambda songs: {s: {apply_module.STATE_TAGS_CURRENT} for s in songs}
        db.library.tags.replace_mood_tags_batch.return_value = MoodBatchResult(
            "UPDATED", 2, 1, changed_songs=(changed,)
        )
        transition_song_state = MagicMock()
        monkeypatch.setattr(apply_module, "discover_heads", MagicMock(return_value=[{"head": "mood"}]))
        monkeypatch.setattr(apply_module, "load_calibration_lookup", MagicMock(return_value={}))
        monkeypatch.setattr(apply_module, "get_calibration_version", MagicMock(return_value=_CALIBRATION_VERSION))
        monkeypatch.setattr(apply_module, "update_file_calibration_hashes_batch", MagicMock())
        monkeypatch.setattr(apply_module, "transition_song_state", transition_song_state)

        def _write(*, params: Any, batch_ctx: Any, **_: Any) -> bool:
            song = changed if params.file_path.endswith("changed.flac") else unchanged
            with batch_ctx._lock:
                batch_ctx.pending_mood_commands.append(
                    MoodReplacementCommand(
                        song=song, assignments=None, marker=CalibrationMoodMarker.calibrated(_CALIBRATION_VERSION)
                    )
                )
            return True

        monkeypatch.setattr(apply_module, "write_calibrated_tags_wf", _write)
        result = apply_module.apply_calibration_wf(
            db=db,
            paths=["/music/changed.flac", "/music/unchanged.flac"],
            models_dir="/models",
            namespace="nom",
            version_tag_key="nom_version",
            calibrate_heads=False,
            max_write_workers=1,
            prefetch_chunk_size=2,
        )

        assert (result.processed, result.failed) == (2, 0)
        assert [call.args[1] for call in transition_song_state.call_args_list] == [[changed]]

    @pytest.mark.spec("20261221-061020-recalibration-updates-the-database-only-writing-to-audio-files-is-a-sepa")
    @pytest.mark.proves("then marks the file's tags as not fresh")
    def test_published_moods_queue_their_files_even_when_the_hash_flush_fails(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Moods that reached the database leave their files stale, so those files are queued at once.

        If the hash flush fails and the queueing is skipped, a retry sees the moods as unchanged and
        the files keep their old moods for good.
        """
        changed = _song_identity(1)
        db = MagicMock()
        db.app.song_state_memberships.side_effect = lambda songs: {s: {apply_module.STATE_TAGS_CURRENT} for s in songs}
        db.library.tags.replace_mood_tags_batch.return_value = MoodBatchResult(
            "UPDATED", 1, 1, changed_songs=(changed,)
        )
        transition_song_state = MagicMock()
        monkeypatch.setattr(apply_module, "discover_heads", MagicMock(return_value=[{"head": "mood"}]))
        monkeypatch.setattr(apply_module, "load_calibration_lookup", MagicMock(return_value={}))
        monkeypatch.setattr(apply_module, "get_calibration_version", MagicMock(return_value=_CALIBRATION_VERSION))
        monkeypatch.setattr(
            apply_module, "update_file_calibration_hashes_batch", MagicMock(side_effect=RuntimeError("hash table"))
        )
        monkeypatch.setattr(apply_module, "transition_song_state", transition_song_state)

        def _write(*, params: Any, batch_ctx: Any, **_: Any) -> bool:
            with batch_ctx._lock:
                batch_ctx.pending_mood_commands.append(
                    MoodReplacementCommand(
                        song=changed, assignments=None, marker=CalibrationMoodMarker.calibrated(_CALIBRATION_VERSION)
                    )
                )
                batch_ctx.pending_calibration_hashes.append((changed, _CALIBRATION_VERSION))
            return True

        monkeypatch.setattr(apply_module, "write_calibrated_tags_wf", _write)
        result = apply_module.apply_calibration_wf(
            db=db,
            paths=["/music/changed.flac"],
            models_dir="/models",
            namespace="nom",
            version_tag_key="nom_version",
            calibrate_heads=False,
            max_write_workers=1,
            prefetch_chunk_size=1,
        )

        assert result.failed == 1  # the hash flush failed and is retried
        assert [call.args[1:] for call in transition_song_state.call_args_list] == [
            ([changed], apply_module.STATE_TAGS_CURRENT, apply_module.STATE_TAGS_NOT_FRESH)
        ]

    @pytest.mark.spec("20261221-073410-a-mood-replacement-for-a-locator-that-no-longer-resolves-reports-missing")
    @pytest.mark.proves(
        "The calibration flush logs the missing songs as errors and records no calibration hash for them."
    )
    def test_songs_missing_from_the_library_fail_and_get_no_hash_while_the_rest_publish(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        found_song, missing_song = _song_identity(1), _song_identity(2)
        db = MagicMock()
        db.app.song_state_membership.return_value = {apply_module.STATE_TAGS_CURRENT}
        db.app.song_state_memberships.side_effect = lambda songs: {s: {apply_module.STATE_TAGS_CURRENT} for s in songs}
        db.library.tags.replace_mood_tags_batch.return_value = MoodBatchResult(
            "UPDATED", 2, 1, missing_songs=(missing_song,), changed_songs=(found_song,)
        )
        hashed_songs: list[SongIdentity] = []
        update_hashes = MagicMock(side_effect=lambda _db, pending: hashed_songs.extend(song for song, _ in pending))
        transition_song_state = MagicMock()
        monkeypatch.setattr(apply_module, "discover_heads", MagicMock(return_value=[{"head": "mood"}]))
        monkeypatch.setattr(apply_module, "load_calibration_lookup", MagicMock(return_value={}))
        monkeypatch.setattr(apply_module, "get_calibration_version", MagicMock(return_value=_CALIBRATION_VERSION))
        monkeypatch.setattr(apply_module, "update_file_calibration_hashes_batch", update_hashes)
        monkeypatch.setattr(apply_module, "transition_song_state", transition_song_state)

        def _write(*, params: Any, batch_ctx: Any, **_: Any) -> bool:
            song = found_song if params.file_path.endswith("found.flac") else missing_song
            with batch_ctx._lock:
                batch_ctx.pending_mood_commands.append(
                    MoodReplacementCommand(
                        song=song, assignments=None, marker=CalibrationMoodMarker.calibrated(_CALIBRATION_VERSION)
                    )
                )
                batch_ctx.pending_calibration_hashes.append((song, _CALIBRATION_VERSION))
            return True

        monkeypatch.setattr(apply_module, "write_calibrated_tags_wf", _write)
        result = apply_module.apply_calibration_wf(
            db=db,
            paths=["/music/found.flac", "/music/missing.flac"],
            models_dir="/models",
            namespace="nom",
            version_tag_key="nom_version",
            calibrate_heads=False,
            max_write_workers=1,
            prefetch_chunk_size=2,
        )

        assert (result.processed, result.failed) == (1, 1)
        assert hashed_songs == [found_song]
        assert [call.args[1] for call in transition_song_state.call_args_list] == [[found_song]]

    @pytest.mark.spec("20261221-101950-a-stopped-background-job-ends-as-cancelled-and-starts-no-further-work")
    @pytest.mark.proves("No further item is started")
    def test_a_stopped_apply_saves_the_files_finished_and_skips_the_rest(self, monkeypatch: pytest.MonkeyPatch) -> None:
        import threading

        db = MagicMock()
        db.app.song_state_membership.return_value = {apply_module.STATE_TAGS_CURRENT}
        db.app.song_state_memberships.side_effect = lambda songs: {s: {apply_module.STATE_TAGS_CURRENT} for s in songs}
        db.library.tags.replace_mood_tags_batch.return_value = MoodBatchResult("UPDATED", 1, 1)
        hashed_songs: list[SongIdentity] = []
        update_hashes = MagicMock(side_effect=lambda _db, pending: hashed_songs.extend(song for song, _ in pending))
        monkeypatch.setattr(apply_module, "discover_heads", MagicMock(return_value=[{"head": "mood"}]))
        monkeypatch.setattr(apply_module, "load_calibration_lookup", MagicMock(return_value={}))
        monkeypatch.setattr(apply_module, "get_calibration_version", MagicMock(return_value=_CALIBRATION_VERSION))
        monkeypatch.setattr(apply_module, "update_file_calibration_hashes_batch", update_hashes)
        monkeypatch.setattr(apply_module, "transition_song_state", MagicMock())
        stop_event = threading.Event()
        written: list[str] = []

        def _write(*, params: Any, batch_ctx: Any, **_: Any) -> bool:
            song = _song_identity(len(written) + 1)
            written.append(params.file_path)
            with batch_ctx._lock:
                batch_ctx.pending_mood_commands.append(
                    MoodReplacementCommand(
                        song=song, assignments=None, marker=CalibrationMoodMarker.calibrated(_CALIBRATION_VERSION)
                    )
                )
                batch_ctx.pending_calibration_hashes.append((song, _CALIBRATION_VERSION))
            stop_event.set()  # the stop arrives while the first file is in hand
            return True

        monkeypatch.setattr(apply_module, "write_calibrated_tags_wf", _write)
        result = apply_module.apply_calibration_wf(
            db=db,
            paths=["/music/a.flac", "/music/b.flac", "/music/c.flac"],
            models_dir="/models",
            namespace="nom",
            version_tag_key="nom_version",
            calibrate_heads=False,
            max_write_workers=1,
            prefetch_chunk_size=2,
            stop_event=stop_event,
        )

        assert result.cancelled is True
        assert (result.processed, result.failed) == (1, 0)
        assert written == ["/music/a.flac"]
        assert hashed_songs == [_song_identity(1)]

    @pytest.mark.spec("20261221-061020-bulk-calibration-apply-is-non-blocking-and-reports-progress")
    @pytest.mark.proves("processed, failed and total counts")
    def test_hash_flush_failure_reports_files_after_mood_flush(self, monkeypatch: pytest.MonkeyPatch) -> None:
        db = MagicMock()
        db.app.song_state_membership.return_value = {apply_module.STATE_TAGS_CURRENT}
        db.app.song_state_memberships.side_effect = lambda songs: {s: {apply_module.STATE_TAGS_CURRENT} for s in songs}
        db.library.tags.replace_mood_tags_batch.return_value = MoodBatchResult("UPDATED")
        update_hashes = MagicMock(side_effect=RuntimeError("state write failed"))
        transition_song_state = MagicMock()
        monkeypatch.setattr(apply_module, "discover_heads", MagicMock(return_value=[{"head": "mood"}]))
        monkeypatch.setattr(apply_module, "load_calibration_lookup", MagicMock(return_value={}))
        monkeypatch.setattr(apply_module, "get_calibration_version", MagicMock(return_value=_CALIBRATION_VERSION))
        monkeypatch.setattr(apply_module, "update_file_calibration_hashes_batch", update_hashes)
        monkeypatch.setattr(apply_module, "transition_song_state", transition_song_state)

        def _write(*, batch_ctx: Any, **_: Any) -> bool:
            with batch_ctx._lock:
                batch_ctx.pending_mood_commands.append(
                    MoodReplacementCommand(
                        song=_song_identity(1),
                        assignments=None,
                        marker=CalibrationMoodMarker.calibrated(_CALIBRATION_VERSION),
                    )
                )
                batch_ctx.pending_calibration_hashes.append((_song_identity(1), _CALIBRATION_VERSION))
            return True

        monkeypatch.setattr(apply_module, "write_calibrated_tags_wf", _write)
        result = apply_module.apply_calibration_wf(
            db=db,
            paths=["/music/file.flac"],
            models_dir="/models",
            namespace="nom",
            version_tag_key="nom_version",
            calibrate_heads=False,
            max_write_workers=1,
            prefetch_chunk_size=1,
        )

        assert (result.processed, result.failed) == (0, 1)
        db.library.tags.replace_mood_tags_batch.assert_called_once()
        transition_song_state.assert_not_called()
