"""A changed calibration version sends the calibrated songs back, so that they get their moods again."""

from __future__ import annotations

import pytest
from sqlalchemy import text

from nomarr.components.ml.calibration.ml_calibration_state_comp import (
    current_calibration_version,
    refresh_calibration_version,
)
from nomarr.helpers.constants.file_states import STATE_CALIBRATED, STATE_NOT_CALIBRATED
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongScanUpdate, SongUpsertInput

pytestmark = [pytest.mark.requires_database, pytest.mark.characterization]


def _clear_meta(pg_engine) -> None:
    with pg_engine.begin() as connection:
        connection.execute(text("DELETE FROM meta WHERE key = 'calibration_version'"))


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
@pytest.mark.proves("The calibration version is a hash of the percentiles and the cut-offs Nomarr ships")
def test_a_new_database_gets_the_version_and_requeues_nothing(db, calibrated_song) -> None:
    assert refresh_calibration_version(db) is None
    assert db.app.get_calibration_version() == current_calibration_version(db)
    assert STATE_CALIBRATED in db.app.song_state_membership(calibrated_song)


@pytest.mark.spec("20261221-061056-calibration-freshness-is-tracked-by-a-global-calibration-hash-and-null-s")
@pytest.mark.proves(
    "When a start finds that it differs from the stored one, calibrated songs go back to not calibrated."
)
def test_an_unchanged_version_requeues_nothing(db, calibrated_song) -> None:
    db.app.set_calibration_version(current_calibration_version(db))
    assert refresh_calibration_version(db) is None
    assert STATE_CALIBRATED in db.app.song_state_membership(calibrated_song)


@pytest.mark.spec("20261221-061056-calibration-freshness-is-tracked-by-a-global-calibration-hash-and-null-s")
@pytest.mark.proves(
    "When a start finds that it differs from the stored one, calibrated songs go back to not calibrated."
)
def test_an_old_version_is_replaced_and_its_songs_requeued(db, calibrated_song) -> None:
    """A release with other percentiles, or a renamed label, looks like this."""
    db.app.set_calibration_version("0" * 32)
    assert refresh_calibration_version(db) == 1
    assert db.app.get_calibration_version() == current_calibration_version(db)
    assert STATE_NOT_CALIBRATED in db.app.song_state_membership(calibrated_song)
    assert STATE_CALIBRATED not in db.app.song_state_membership(calibrated_song)
