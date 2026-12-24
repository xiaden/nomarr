"""Caches that a feature outside Research depends on build and refresh themselves.

The mood mix index (web UI and Navidrome plugin) and the sound neighbour index (Curate's
genre check) start one background build when they are missing, from another format or
built from inputs that have since changed; a request that arrives meanwhile is told the
index is not ready; a second trigger starts nothing; a failing build is retried a bounded
number of times, never in a loop.

"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from nomarr.components.ml.segmentation.ml_mood_subspace_comp import mood_subspace_file, save_mood_subspace_index
from nomarr.components.ml.vectors.ml_sound_neighbour_comp import (
    build_sound_neighbour_index,
    save_sound_neighbour_index,
    sound_neighbour_file,
)
from nomarr.facades.mood_mix import MoodMixFacade, MoodMixUnavailableError
from nomarr.helpers.build_retry_helper import AutoBuildRetry
from nomarr.helpers.constants.retry_policy import CACHE_BUILD_ATTEMPTS, CACHE_BUILD_RETRY_DELAYS_SECONDS
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.vector_dataclass import ColdVectorSignature
from nomarr.services.section_index_svc import SectionIndexService
from nomarr.services.sound_neighbour_svc import SoundNeighbourService

if TYPE_CHECKING:
    from pathlib import Path

LIB = LibraryIdentity(library_uuid="2621ebfb-71ff-4168-a812-5342ca310e8c")
SONGS = tuple(SongIdentity(library=LIB, normalized_path=f"{i}.flac") for i in range(3))


class _Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def _sections(tmp_path: Path, signature: tuple[int, int] = (3, 50)) -> tuple[SectionIndexService, MagicMock]:
    db, bts = MagicMock(), MagicMock()
    db.ml.embedding_stream_signature.return_value = signature
    return SectionIndexService(db, bts, tmp_path, models_dir="models"), bts


def _write_subspace(tmp_path: Path, signature: tuple[int, int] | None) -> None:
    medoids = np.zeros((3, 6, 100), dtype=np.float16)
    save_mood_subspace_index(mood_subspace_file(tmp_path), list(SONGS), medoids, signature)


def _make_old_format(path: Path) -> None:
    with np.load(path, allow_pickle=False) as data:
        arrays = {name: data[name] for name in data.files}
    meta = json.loads(str(arrays["meta"]))
    meta["format"] = 1
    arrays["meta"] = np.array(json.dumps(meta))
    np.savez(path, **arrays)


# ── mood mix index ───────────────────────────────────────────────────────────


@pytest.mark.spec("20261222-024156-the-mood-mix-and-sound-neighbour-indexes-build-themselves-once-in-the-ba")
@pytest.mark.unit
@pytest.mark.proves("A missing, old-format or out-of-date index starts exactly one background build")
def test_a_missing_mood_mix_index_starts_exactly_one_build_and_a_second_trigger_starts_none(tmp_path: Path) -> None:
    service, bts = _sections(tmp_path)

    assert service.ensure_mood_subspace() is None
    assert service.ensure_mood_subspace() is None
    service.ensure_mood_subspace()

    assert bts.start_task.call_count == 1


@pytest.mark.spec("20261222-024156-the-mood-mix-and-sound-neighbour-indexes-build-themselves-once-in-the-ba")
@pytest.mark.spec("20261221-012441-an-outdated-or-damaged-index-cache-is-rebuilt-only-a-damaged-one-is-logg")
@pytest.mark.unit
@pytest.mark.proves(
    "A missing, old-format or out-of-date index starts exactly one background build; a second trigger during it starts nothing"
)
def test_an_old_format_mood_mix_index_starts_one_build(tmp_path: Path) -> None:
    _write_subspace(tmp_path, (3, 50))
    _make_old_format(mood_subspace_file(tmp_path))
    service, bts = _sections(tmp_path)

    assert service.ensure_mood_subspace() is None
    service.ensure_mood_subspace()

    assert bts.start_task.call_count == 1


@pytest.mark.spec("20261222-024156-the-mood-mix-and-sound-neighbour-indexes-build-themselves-once-in-the-ba")
@pytest.mark.unit
@pytest.mark.proves("A missing, old-format or out-of-date index starts exactly one background build")
def test_a_mood_mix_index_built_from_changed_streams_keeps_answering_and_starts_one_build(tmp_path: Path) -> None:
    _write_subspace(tmp_path, (3, 40))  # one stream was rewritten since (newest write 40 -> 50)
    service, bts = _sections(tmp_path, signature=(3, 50))

    assert service.ensure_mood_subspace() is not None
    service.ensure_mood_subspace()

    assert bts.start_task.call_count == 1


@pytest.mark.spec("20261222-024156-the-mood-mix-and-sound-neighbour-indexes-build-themselves-once-in-the-ba")
@pytest.mark.unit
@pytest.mark.proves("With nothing to build from, no build starts.")
def test_a_current_mood_mix_index_and_a_library_without_streams_start_nothing(tmp_path: Path) -> None:
    _write_subspace(tmp_path, (3, 50))
    current, bts = _sections(tmp_path, signature=(3, 50))
    assert current.ensure_mood_subspace() is not None
    assert bts.start_task.call_count == 0

    empty, empty_bts = _sections(tmp_path / "none", signature=(0, 0))
    assert empty.ensure_mood_subspace() is None
    assert empty_bts.start_task.call_count == 0


@pytest.mark.spec("20261222-024156-the-mood-mix-and-sound-neighbour-indexes-build-themselves-once-in-the-ba")
@pytest.mark.unit
@pytest.mark.proves("A missing, old-format or out-of-date index starts exactly one background build")
def test_an_index_written_without_a_signature_is_stale(tmp_path: Path) -> None:
    _write_subspace(tmp_path, None)
    service, bts = _sections(tmp_path)

    service.ensure_mood_subspace()

    assert bts.start_task.call_count == 1


@pytest.mark.spec("20261221-101950-a-request-that-cannot-be-served-because-something-it-needs-is-missing-is")
@pytest.mark.spec("20261222-024156-the-mood-mix-and-sound-neighbour-indexes-build-themselves-once-in-the-ba")
@pytest.mark.unit
@pytest.mark.proves("a second trigger during it starts nothing")
def test_a_mood_mix_requested_while_the_index_builds_is_not_ready_and_starts_no_second_build(tmp_path: Path) -> None:
    service, bts = _sections(tmp_path)
    facade = MoodMixFacade(MagicMock(), service)

    with pytest.raises(MoodMixUnavailableError, match="being built"):
        facade.mix_for_locator(SONGS[0], "happy", 5)  # starts the build
    with pytest.raises(MoodMixUnavailableError, match="being built"):
        facade.mix_for_locator(SONGS[0], "happy", 5)  # during it: not ready, nothing new started

    assert bts.start_task.call_count == 1
    assert facade.status()["building"] is True


@pytest.mark.spec("20261222-024156-the-mood-mix-and-sound-neighbour-indexes-build-themselves-once-in-the-ba")
@pytest.mark.unit
@pytest.mark.proves("A failed build is logged as an error and retried by the next trigger")
def test_a_failing_mood_mix_build_is_retried_a_bounded_number_of_times(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    service, bts = _sections(tmp_path)
    clock = _Clock()
    service._subspace_retry = AutoBuildRetry(clock)

    def run_started_build() -> None:
        bts.start_task.call_args.args[0].fn()

    with patch("nomarr.services.section_index_svc.build_mood_subspace_index", side_effect=RuntimeError("boom")):
        service.ensure_mood_subspace()
        run_started_build()
        assert bts.start_task.call_count == 1
        assert service.mood_subspace_status()["error"] == "boom"

        service.ensure_mood_subspace()  # inside the wait: nothing starts
        assert bts.start_task.call_count == 1

        for attempt in range(1, CACHE_BUILD_ATTEMPTS):
            clock.now += CACHE_BUILD_RETRY_DELAYS_SECONDS[min(attempt, len(CACHE_BUILD_RETRY_DELAYS_SECONDS)) - 1]
            service.ensure_mood_subspace()
            assert bts.start_task.call_count == attempt + 1
            run_started_build()

        clock.now += 10**6  # however long we wait, it has given up
        service.ensure_mood_subspace()
        assert bts.start_task.call_count == CACHE_BUILD_ATTEMPTS
        assert service.mood_subspace_status()["gave_up"] is True
        assert "giving up" in caplog.text

        assert service.start_build(subspace_only=True)  # pressing Build starts the count again
        assert service._subspace_retry.failures == 0


@pytest.mark.spec("20261222-024156-the-mood-mix-and-sound-neighbour-indexes-build-themselves-once-in-the-ba")
@pytest.mark.unit
@pytest.mark.proves(
    "The signature is read before the build starts, so data written during a build leaves the result out of date."
)
def test_a_finished_build_saves_the_signature_read_before_it_started(tmp_path: Path) -> None:
    service, bts = _sections(tmp_path, signature=(3, 50))
    keys, medoids = list(SONGS), np.zeros((3, 6, 100), dtype=np.float16)

    def build(*_: object, **__: object) -> tuple[list[SongIdentity], np.ndarray]:
        service._db.ml.embedding_stream_signature.return_value = (4, 60)  # written during the build
        return keys, medoids

    with patch("nomarr.services.section_index_svc.build_mood_subspace_index", side_effect=build):
        service.ensure_mood_subspace()
        bts.start_task.call_args.args[0].fn()

    built = service.get_mood_subspace()
    assert built is not None
    assert built.signature == (3, 50)
    assert service.mood_subspace_stale(built) is True


# ── sound neighbour index ────────────────────────────────────────────────────


def _sound(tmp_path: Path, signature: ColdVectorSignature) -> tuple[SoundNeighbourService, MagicMock]:
    db, bts = MagicMock(), MagicMock()
    db.ml.cold_vector_signature.return_value = signature
    return SoundNeighbourService(db, bts, tmp_path, lambda: "effnet"), bts


def _write_sound(tmp_path: Path, signature: ColdVectorSignature) -> None:
    index = build_sound_neighbour_index(SONGS, np.eye(3, dtype=np.float32), "effnet", signature)
    save_sound_neighbour_index(sound_neighbour_file(tmp_path, "effnet"), index)


@pytest.mark.spec("20261222-024156-the-mood-mix-and-sound-neighbour-indexes-build-themselves-once-in-the-ba")
@pytest.mark.unit
@pytest.mark.proves(
    "a second trigger during it starts nothing, and a manual Build shares the same task so the two never overlap."
)
def test_a_missing_sound_index_starts_exactly_one_build_and_a_second_trigger_starts_none(tmp_path: Path) -> None:
    service, bts = _sound(tmp_path, ColdVectorSignature(3, 50))

    assert service.ensure_fresh() is None
    assert service.ensure_fresh() is None

    assert bts.start_task.call_count == 1
    assert service.status()["build"]["running"] is True
    assert service.status()["ready"] is False  # what a request sees meanwhile


@pytest.mark.spec("20261222-024156-the-mood-mix-and-sound-neighbour-indexes-build-themselves-once-in-the-ba")
@pytest.mark.spec("20261221-012441-an-outdated-or-damaged-index-cache-is-rebuilt-only-a-damaged-one-is-logg")
@pytest.mark.unit
@pytest.mark.proves(
    "A missing, old-format or out-of-date index starts exactly one background build; a second trigger during it starts nothing"
)
def test_an_old_format_or_stale_sound_index_starts_exactly_one_build(tmp_path: Path) -> None:
    _write_sound(tmp_path, ColdVectorSignature(3, 40))
    stale, stale_bts = _sound(tmp_path, ColdVectorSignature(3, 50))
    assert stale.ensure_fresh() is not None  # the old index keeps answering
    stale.ensure_fresh()
    assert stale_bts.start_task.call_count == 1

    _make_old_format(sound_neighbour_file(tmp_path, "effnet"))
    old, old_bts = _sound(tmp_path, ColdVectorSignature(3, 40))
    assert old.ensure_fresh() is None
    old.ensure_fresh()
    assert old_bts.start_task.call_count == 1


@pytest.mark.spec("20261222-024156-the-mood-mix-and-sound-neighbour-indexes-build-themselves-once-in-the-ba")
@pytest.mark.unit
@pytest.mark.proves("With nothing to build from, no build starts.")
def test_a_library_without_vectors_starts_no_sound_build_and_startup_checks_the_index(tmp_path: Path) -> None:
    empty, bts = _sound(tmp_path, ColdVectorSignature(0, 0))
    assert empty.ensure_fresh() is None
    assert bts.start_task.call_count == 0

    service, started = _sound(tmp_path / "other", ColdVectorSignature(3, 50))
    with patch("nomarr.services.sound_neighbour_svc.threading.Thread") as thread:
        service.start_maintenance()
        thread.call_args.kwargs["target"]()
    assert started.start_task.call_count == 1


@pytest.mark.spec("20261222-024156-the-mood-mix-and-sound-neighbour-indexes-build-themselves-once-in-the-ba")
@pytest.mark.unit
@pytest.mark.proves("up to CACHE_BUILD_ATTEMPTS attempts in all")
def test_a_failing_sound_build_is_retried_a_bounded_number_of_times(tmp_path: Path) -> None:
    service, bts = _sound(tmp_path, ColdVectorSignature(3, 50))
    clock = _Clock()
    service._retry = AutoBuildRetry(clock)
    service._db.ml.list_cold_vectors.side_effect = RuntimeError("boom")

    for _ in range(CACHE_BUILD_ATTEMPTS):
        service.ensure_fresh()
        bts.start_task.call_args.args[0].fn()
        clock.now += 10**6
    service.ensure_fresh()
    service.ensure_fresh()

    assert bts.start_task.call_count == CACHE_BUILD_ATTEMPTS
    assert service.status()["build"]["gave_up"] is True
