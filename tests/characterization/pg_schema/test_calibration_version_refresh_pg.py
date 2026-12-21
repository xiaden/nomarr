"""The calibration version covers the head shares' inputs, and a change re-queues songs.

Calibration apply writes tags cut at thresholds that are constants, so a song's tags are stale when
calibration or the computation changes. ``refresh_calibration_version`` stores the new version and moves
calibrated songs back to not_calibrated, which is what makes the next apply rebuild them: apply only reads
not_calibrated songs.
"""

from __future__ import annotations

import pytest
from sqlalchemy import text

from nomarr.components.ml.calibration.ml_calibration_state_comp import (
    current_calibration_version,
    refresh_calibration_version,
)
from nomarr.components.ml.segmentation.ml_section_settings_comp import save_section_threshold
from nomarr.helpers.constants.file_states import STATE_CALIBRATED, STATE_NOT_CALIBRATED
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongScanUpdate, SongUpsertInput

pytestmark = [pytest.mark.requires_database, pytest.mark.characterization]


def _clear_meta(pg_engine) -> None:
    with pg_engine.begin() as connection:
        connection.execute(text("DELETE FROM meta WHERE key IN ('calibration_version', 'section_thresholds')"))


@pytest.fixture
def calibrated_song(db, pg_engine):
    for lib in db.library.list_libraries():
        if lib.name == "refresh":  # only this module's library
            db.library.remove_library(lib)
    _clear_meta(pg_engine)
    lib = db.library.create_library(Library(name="refresh", root_path="/music/refresh"))
    identity = LibraryIdentity(library_uuid=lib.library_uuid or "", name=lib.name, root_path=lib.root_path)
    (song,) = db.library.add_songs_to_library_batch(
        [
            SongUpsertInput(
                library=identity,
                path="/music/refresh/a.flac",
                scan=SongScanUpdate(normalized_path="a.flac", file_size=1, modified_time=1, duration_seconds=1.0),
            )
        ]
    )
    db.app.set_song_state([song], STATE_CALIBRATED)
    yield song
    for lib in db.library.list_libraries():
        if lib.name == "refresh":  # only this module's library
            db.library.remove_library(lib)
    _clear_meta(pg_engine)


@pytest.mark.spec("20261221-061056-calibration-freshness-is-tracked-by-a-global-calibration-hash-and-null-s")
def test_a_library_never_calibrated_is_left_alone(db, calibrated_song) -> None:
    assert refresh_calibration_version(db) is None
    assert db.app.get_calibration_version() is None
    assert STATE_CALIBRATED in db.app.song_state_membership(calibrated_song)


@pytest.mark.spec("20261221-061056-calibration-freshness-is-tracked-by-a-global-calibration-hash-and-null-s")
def test_an_unchanged_version_requeues_nothing(db, calibrated_song) -> None:
    db.app.set_calibration_version(current_calibration_version(db))
    assert refresh_calibration_version(db) is None
    assert STATE_CALIBRATED in db.app.song_state_membership(calibrated_song)


@pytest.mark.spec("20261221-061056-calibration-freshness-is-tracked-by-a-global-calibration-hash-and-null-s")
def test_an_old_version_is_replaced_and_its_songs_requeued(db, calibrated_song) -> None:
    """An upgrade (new share inputs in the version) or a label correction looks like this."""
    db.app.set_calibration_version("0" * 32)
    assert refresh_calibration_version(db) == 1
    assert db.app.get_calibration_version() == current_calibration_version(db)
    assert STATE_NOT_CALIBRATED in db.app.song_state_membership(calibrated_song)
    assert STATE_CALIBRATED not in db.app.song_state_membership(calibrated_song)


@pytest.mark.spec("20261221-061056-calibration-freshness-is-tracked-by-a-global-calibration-hash-and-null-s")
def test_changing_a_section_threshold_changes_the_version(db, calibrated_song) -> None:
    db.app.set_calibration_version(current_calibration_version(db))
    before = current_calibration_version(db)
    save_section_threshold(db, "effnet", 0.75)
    assert current_calibration_version(db) != before
    assert refresh_calibration_version(db) == 1
    assert STATE_NOT_CALIBRATED in db.app.song_state_membership(calibrated_song)
