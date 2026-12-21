"""Registration renames labels that named the wrong class, and their calibration follows the output.

fix the reversed labels). Four heads list the negative class first in their Essentia metadata, and Nomarr
shipped them positive-first; the calibration rows were computed per output but are stored under the label
name. On the next start a database written by the old code must end with: - each output named for its real
class (index 0 of mood_relaxed is "Not relaxed"); - each calibration state and history snapshot under the new
name of the output it was computed from (its p5/p95 move with the output, they are not recomputed or swapped);
- a label someone set by hand left alone; - a new calibration version, and every calibrated song back in
not_calibrated, so the next apply rebuilds its mood tags (a new version alone does not: apply reads states);
and a second start changes nothing.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING
from unittest.mock import patch

import pytest
from sqlalchemy import text

from nomarr.components.ml.calibration.ml_calibration_comp import compute_global_calibration_hash
from nomarr.components.ml.calibration.ml_calibration_state_comp import load_all_calibration_states
from nomarr.components.ml.onnx.ml_model_registry_comp import update_model_output_label
from nomarr.helpers.constants.file_states import STATE_CALIBRATED, STATE_NOT_CALIBRATED
from nomarr.helpers.dataclasses.calibration_history_dataclass import CalibrationHistorySnapshot
from nomarr.helpers.dataclasses.calibration_state_dataclass import CalibrationState
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongScanUpdate, SongUpsertInput
from nomarr.workflows.platform.register_ml_models_wf import register_ml_models_workflow

if TYPE_CHECKING:
    from pathlib import Path

pytestmark = [pytest.mark.requires_database, pytest.mark.characterization]

RELAXED = "mood_relaxed-msd-musicnn-1"
HAPPY = "mood_happy-msd-musicnn-1"


def _fake_onnxruntime() -> SimpleNamespace:
    class _Session:
        def __init__(self, _path: str, providers: list[str]) -> None:
            self.providers = providers

        def get_outputs(self) -> list[SimpleNamespace]:
            return [SimpleNamespace(shape=[1, 2])]

    return SimpleNamespace(InferenceSession=_Session)


def _register(db, models_dir: Path) -> None:
    with patch.dict("sys.modules", {"onnxruntime": _fake_onnxruntime()}):
        register_ml_models_workflow(db, str(models_dir))


def _clear(db) -> None:
    for lib in db.library.list_libraries():
        if lib.name == "labels":  # only this module's library
            db.library.remove_library(lib)
    for model in db.ml.list_models():
        db.ml.remove_model_outputs_for_model(model.id)
        db.ml.remove_model(model.id)


def _labels(db, stem: str) -> dict[int, str | None]:
    model = next(m for m in db.ml.list_models() if m.model_stem == stem)
    return {o.output_index: o.label for o in db.ml.list_model_outputs(model.id)}


def _state(db, stem: str, label: str) -> CalibrationState | None:
    return next((s for s in load_all_calibration_states(db) if s.head_name == stem and s.label == label), None)


def _clear_version(pg_engine) -> None:
    with pg_engine.begin() as connection:
        connection.execute(text("DELETE FROM meta WHERE key = 'calibration_version'"))


@pytest.fixture
def old_database(db, pg_engine, tmp_path):
    """A database as the old code left it: old default names, calibration stored under them."""
    _clear(db)
    _clear_version(pg_engine)
    heads = tmp_path / "musicnn" / "heads" / "softmax"
    heads.mkdir(parents=True)
    for stem in (RELAXED, HAPPY):
        (heads / f"{stem}.onnx").write_bytes(b"fake")
    _register(db, tmp_path)

    relaxed = next(m for m in db.ml.list_models() if m.model_stem == RELAXED)
    happy = next(m for m in db.ml.list_models() if m.model_stem == HAPPY)
    for output in db.ml.list_model_outputs(relaxed.id):
        old = {0: "Relaxed", 1: "Not relaxed"}[output.output_index]
        update_model_output_label(db, model_id=relaxed.id, output_id=output.output_id, label=old)
    for output in db.ml.list_model_outputs(happy.id):
        if output.output_index == 0:
            update_model_output_label(db, model_id=happy.id, output_id=output.output_id, label="Cheerful")

    # Calibration computed from index 0 ("Relaxed" then) and index 1 ("Not relaxed" then).
    for label, p5, p95 in (("Relaxed", 0.10, 0.20), ("Not relaxed", 0.30, 0.40)):
        db.ml.replace_calibration_state(
            CalibrationState(model_id=relaxed.id, head_name=RELAXED, label=label, p5=p5, p95=p95, sample_count=7)
        )
    db.ml.add_calibration_history(
        CalibrationHistorySnapshot(
            model_id=relaxed.id,
            head_name=RELAXED,
            label="Relaxed",
            snapshot_at=123,
            p5=0.10,
            p95=0.20,
            sample_count=7,
            underflow_count=0,
            overflow_count=0,
        )
    )
    version = compute_global_calibration_hash(load_all_calibration_states(db))  # the old code's version
    db.app.set_calibration_version(version)

    lib = db.library.create_library(Library(name="labels", root_path="/music/labels"))
    identity = LibraryIdentity(library_uuid=lib.library_uuid or "", name=lib.name, root_path=lib.root_path)
    (song,) = db.library.add_songs_to_library_batch(
        [
            SongUpsertInput(
                library=identity,
                path="/music/labels/a.flac",
                scan=SongScanUpdate(normalized_path="a.flac", file_size=1, modified_time=1, duration_seconds=1.0),
            )
        ]
    )
    db.app.set_song_state([song], STATE_CALIBRATED)
    yield tmp_path, relaxed.id, version, song
    _clear(db)
    _clear_version(pg_engine)  # the shared test database starts with no calibration version


@pytest.mark.spec("20261221-073411-registration-renames-outputs-whose-labels-name-the-wrong-class-and-moves")
def test_old_labels_are_renamed_and_calibration_follows_the_output(db, old_database) -> None:
    models_dir, relaxed_id, old_version, song = old_database

    _register(db, models_dir)

    assert _labels(db, RELAXED) == {0: "Not relaxed", 1: "Relaxed"}
    assert _labels(db, HAPPY)[0] == "Cheerful"  # set by hand: kept

    index0 = _state(db, RELAXED, "Not relaxed")
    index1 = _state(db, RELAXED, "Relaxed")
    assert index0 is not None and (index0.p5, index0.p95, index0.sample_count) == (0.10, 0.20, 7)
    assert index1 is not None and (index1.p5, index1.p95) == (0.30, 0.40)

    moved = db.ml.list_calibration_history(relaxed_id, RELAXED, "Not relaxed")
    assert [(h.snapshot_at, h.p5) for h in moved] == [(123, 0.10)]
    assert db.ml.list_calibration_history(relaxed_id, RELAXED, "Relaxed") == []

    assert db.app.get_calibration_version() not in (None, old_version)
    assert STATE_NOT_CALIBRATED in db.app.song_state_membership(song)  # apply will rebuild its tags


@pytest.mark.spec("20261221-073411-registration-renames-outputs-whose-labels-name-the-wrong-class-and-moves")
def test_a_second_start_changes_nothing(db, old_database) -> None:
    models_dir, _relaxed_id, _old_version, song = old_database
    _register(db, models_dir)
    db.app.set_song_state([song], STATE_CALIBRATED)  # as apply leaves it
    labels, version = _labels(db, RELAXED), db.app.get_calibration_version()
    states = sorted((s.label, s.p5) for s in load_all_calibration_states(db))

    _register(db, models_dir)

    assert _labels(db, RELAXED) == labels
    assert db.app.get_calibration_version() == version
    assert sorted((s.label, s.p5) for s in load_all_calibration_states(db)) == states
    assert STATE_CALIBRATED in db.app.song_state_membership(song)
