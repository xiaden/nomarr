"""Songs that wait for moods are decided from their stored scores and stored in chunks."""

from __future__ import annotations

import importlib
import threading
from typing import TYPE_CHECKING
from unittest.mock import MagicMock

import pytest

from nomarr.components.tagging.tagging_reconstruction_comp import decide_song_moods
from nomarr.helpers.constants.file_states import (
    STATE_CALIBRATED,
    STATE_NOT_CALIBRATED,
    STATE_TAGS_CURRENT,
    STATE_TAGS_NOT_FRESH,
)
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.song_tag_dataclass import MoodAssignments, MoodBatchResult, SongMoods
from nomarr.helpers.dataclasses.tier_cutoffs_dataclass import TierCutoffs
from nomarr.helpers.dto.ml_dto import LoadedOutputStream
from nomarr.helpers.dto.ml_head_dto import HeadInfo

if TYPE_CHECKING:
    from collections.abc import Callable

    from nomarr.helpers.dto.recalibration_dto import ApplyCalibrationResult

pytestmark = [pytest.mark.unit, pytest.mark.mocked]
module = importlib.import_module("nomarr.workflows.calibration.apply_calibration_wf")

_VERSION = "0123456789abcdef0123456789abcdef"
_MOODS = SongMoods(MoodAssignments(strict=("Happy",)))
_WAITS = "20261224-131634-a-calibration-ends-applied-to-every-waiting-song-or-is-shown-as-failed"


def _song(path: str) -> SongIdentity:
    return SongIdentity(LibraryIdentity(library_uuid="library-1", name="Music", root_path="/music"), path)


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    """A library whose every song has scores; the test says what storing the moods answers."""
    db = MagicMock()
    db.app.get_calibration_version.return_value = _VERSION
    db.app.get_head_thresholds.return_value = {}
    db.app.song_state_memberships.side_effect = lambda songs: {song: {STATE_TAGS_CURRENT} for song in songs}
    db.library.tags.replace_mood_tags_batch.side_effect = lambda commands: MoodBatchResult(
        "UPDATED", len(commands), len(commands), changed_songs=tuple(command.song for command in commands)
    )
    monkeypatch.setattr(module, "discover_heads", lambda _dir, _db: ["head"])
    monkeypatch.setattr(module, "build_output_stream_lookup", lambda _db, _heads: {})
    monkeypatch.setattr(module, "_song_for_path", lambda _db, path: _song(path))
    monkeypatch.setattr(module, "load_output_streams_for_song", lambda *_a, **_k: ["stream"])
    monkeypatch.setattr(module, "decide_song_moods", lambda _streams, _heads, _cutoffs: _MOODS)
    return db


def _apply(db: MagicMock, paths: list[str], **kwargs: object) -> ApplyCalibrationResult:
    return module.apply_calibration_wf(db=db, paths=paths, models_dir="/models", max_write_workers=1, **kwargs)


@pytest.fixture
def moves(monkeypatch: pytest.MonkeyPatch) -> Callable[[], list[tuple[list[SongIdentity], str, str]]]:
    """Every state change of a song, wherever it is made."""
    transition = MagicMock()
    monkeypatch.setattr("nomarr.components.tagging.mood_publication_comp.transition_song_state", transition)
    monkeypatch.setattr("nomarr.components.ml.calibration.ml_calibration_state_comp.transition_song_state", transition)
    return lambda: [call.args[1:] for call in transition.call_args_list if call.args[1]]


@pytest.mark.spec("20261221-073410-a-mood-replacement-carries-a-calibration-marker-that-is-uncalibrated-or-")
@pytest.mark.proves("A song's moods carry the calibration they were made with")
def test_a_decided_song_is_stored_with_the_version_queued_for_its_file_and_then_calibrated(world, moves) -> None:
    result = _apply(world, ["a"])

    assert (result.processed, result.failed) == (1, 0)
    ((command,),) = world.library.tags.replace_mood_tags_batch.call_args.args
    assert (command.song, command.assignments, command.calibration_version) == (
        _song("a"),
        _MOODS.assignments,
        _VERSION,
    )
    world.library.update_song_calibration_hashes.assert_called_once_with([(_song("a"), _VERSION)])
    assert moves() == [
        ([_song("a")], STATE_TAGS_CURRENT, STATE_TAGS_NOT_FRESH),
        ([_song("a")], STATE_NOT_CALIBRATED, STATE_CALIBRATED),
    ]


@pytest.mark.spec("20261222-040330-a-head-s-score-is-written-to-files-as-nom-label-with-the-backbone-append")
@pytest.mark.proves("The database keeps each score under a versioned key of label, build, backbone and model.")
def test_a_stored_score_is_keyed_by_label_backbone_and_the_model_that_made_it(world, monkeypatch) -> None:
    stem = "mood_happy-msd-musicnn-1"
    head = HeadInfo(
        name=stem,
        labels=["happy", "not happy"],
        backbone="musicnn",
        head_type="softmax",
        model_stem=stem,
        model_path="/models/happy.onnx",
        embedding_graph="musicnn.pb",
    )
    streams = [
        LoadedOutputStream(head_name=stem, output_id=f"out-{i}", output_index=i, label=label, values=[value] * 4)
        for i, (label, value) in enumerate([("happy", 0.6), ("not happy", 0.4)])
    ]
    monkeypatch.setattr(module, "discover_heads", lambda _dir, _db: [head])
    monkeypatch.setattr(module, "load_output_streams_for_song", lambda *_a, **_k: streams)
    monkeypatch.setattr(module, "decide_song_moods", decide_song_moods)
    world.app.get_head_thresholds.return_value = {
        stem: {str(index): TierCutoffs(loose=0.01, regular=0.02, strict=0.03).to_dict() for index in (0, 1)}
    }

    result = _apply(world, ["a"])

    assert (result.processed, result.failed) == (1, 0)
    ((command,),) = world.library.tags.replace_mood_tags_batch.call_args.args
    assert {score.name for score in command.head_scores} == {
        f"nom:happy_musicnn_{stem}",
        f"nom:not happy_musicnn_{stem}",
    }


@pytest.mark.spec("20261225-230658-songs-whose-moods-cannot-be-decided-are-reported-not-retried")
@pytest.mark.proves("A song that cannot be decided stays waiting")
@pytest.mark.parametrize("status", ["INFRA_FAILURE", "INVALID_VALUE", "MISSING_LOCATOR"])
def test_songs_whose_moods_were_not_stored_stay_waiting_and_count_as_failed(world, moves, status) -> None:
    world.library.tags.replace_mood_tags_batch.side_effect = lambda commands: MoodBatchResult(status, len(commands))

    result = _apply(world, ["a", "b"])

    assert (result.processed, result.failed) == (0, 2)
    world.library.tags.replace_mood_tags_batch.assert_called_once()  # not tried again here
    world.library.update_song_calibration_hashes.assert_not_called()
    assert moves() == []


@pytest.mark.spec("20261225-230658-songs-whose-moods-cannot-be-decided-are-reported-not-retried")
@pytest.mark.proves("A song that cannot be decided stays waiting")
def test_one_song_that_cannot_be_decided_does_not_hold_the_others_back(world, moves, monkeypatch) -> None:
    def streams(_db: object, song: SongIdentity, *_a: object, **_k: object) -> list[str]:
        if song.normalized_path == "broken":
            raise ValueError("bad stream")
        return [] if song.normalized_path == "no scores" else ["stream"]

    monkeypatch.setattr(module, "load_output_streams_for_song", streams)

    result = _apply(world, ["broken", "no scores", "good"])

    assert (result.processed, result.failed) == (1, 2)
    assert moves()[-1] == ([_song("good")], STATE_NOT_CALIBRATED, STATE_CALIBRATED)


@pytest.mark.spec("20261225-230658-songs-whose-moods-cannot-be-decided-are-reported-not-retried")
@pytest.mark.proves("A song that cannot be decided stays waiting")
def test_a_song_that_left_the_library_fails_and_the_rest_is_stored(world, moves) -> None:
    world.library.tags.replace_mood_tags_batch.side_effect = None
    world.library.tags.replace_mood_tags_batch.return_value = MoodBatchResult(
        "UPDATED", 2, 1, missing_songs=(_song("gone"),), changed_songs=(_song("here"),)
    )

    result = _apply(world, ["here", "gone"])

    assert (result.processed, result.failed) == (1, 1)
    world.library.update_song_calibration_hashes.assert_called_once_with([(_song("here"), _VERSION)])
    assert all(songs == [_song("here")] for songs, _from, _to in moves())


@pytest.mark.spec("20261221-101950-a-write-changes-only-what-differs")
@pytest.mark.proves("an unchanged song is not marked for rewriting")
def test_only_songs_whose_tags_changed_are_queued_for_a_file_rewrite(world, moves) -> None:
    world.library.tags.replace_mood_tags_batch.side_effect = None
    world.library.tags.replace_mood_tags_batch.return_value = MoodBatchResult(
        "UPDATED", 2, 1, changed_songs=(_song("changed"),)
    )

    result = _apply(world, ["changed", "same"])

    assert (result.processed, result.failed) == (2, 0)
    assert moves()[0] == ([_song("changed")], STATE_TAGS_CURRENT, STATE_TAGS_NOT_FRESH)
    assert moves()[1:] == [([_song("changed"), _song("same")], STATE_NOT_CALIBRATED, STATE_CALIBRATED)]


@pytest.mark.spec("20261225-230718-a-song-with-changed-tags-is-always-queued-for-its-file")
@pytest.mark.proves("A song whose tags change stays queued until its file holds them")
def test_a_changed_song_is_queued_for_its_file_even_when_it_cannot_be_marked_calibrated(world, moves) -> None:
    """A retry finds the moods unchanged, so a song not queued now would keep its old tags in the file for good."""
    world.library.update_song_calibration_hashes.side_effect = RuntimeError("hash table")

    result = _apply(world, ["a"])

    assert (result.processed, result.failed) == (0, 1)
    assert moves() == [([_song("a")], STATE_TAGS_CURRENT, STATE_TAGS_NOT_FRESH)]


@pytest.mark.spec("20261221-101950-a-stopped-background-job-ends-as-cancelled-and-starts-no-further-work")
@pytest.mark.proves("No further item is started")
def test_a_stopped_run_stores_the_songs_decided_and_skips_the_rest(world, moves, monkeypatch) -> None:
    stop = threading.Event()
    decided: list[object] = []

    def decide(*_args: object) -> SongMoods:
        decided.append(1)
        stop.set()  # the stop arrives while the first song is in hand
        return _MOODS

    monkeypatch.setattr(module, "decide_song_moods", decide)

    result = _apply(world, ["a", "b", "c"], prefetch_chunk_size=2, stop_event=stop)

    assert result.cancelled is True
    assert (result.processed, result.failed, len(decided)) == (1, 0, 1)
    world.library.update_song_calibration_hashes.assert_called_once_with([(_song("a"), _VERSION)])
