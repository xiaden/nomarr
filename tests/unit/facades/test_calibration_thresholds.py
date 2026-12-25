"""Saving a label's cut-offs re-decides every song's tiers from stored head streams.

Cut-offs belong to a label and are tunable in Research; calibration changes need no rescan
(head streams are written on ML analysis only).
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from nomarr.components.ml.calibration.ml_calibration_comp import SHIPPED_TIER_CUTOFFS
from nomarr.components.ml.calibration.ml_calibration_state_comp import (
    load_cutoff_overrides,
    load_cutoffs,
    save_cutoff_override,
)
from nomarr.facades.calibration import CalibrationFacade
from nomarr.helpers.dataclasses.tier_cutoffs_dataclass import TierCutoffs

pytestmark = pytest.mark.unit
_F = "nomarr.facades.calibration"
_HAPPY = "mood_happy-msd-musicnn-1"
_HEADS = [
    SimpleNamespace(name=_HAPPY, backbone="musicnn", labels=["Cheerful", "Not happy"]),
    SimpleNamespace(name="my-own-head", backbone="musicnn", labels=["Loud", "Quiet"]),
]


def _facade(*, running: bool = False) -> tuple[CalibrationFacade, MagicMock]:
    pipeline = MagicMock()
    pipeline.is_calibration_apply_running.return_value = running
    pipeline.start_calibration_apply.return_value = True
    return CalibrationFacade(MagicMock(), models_dir="/m", pipeline=pipeline), pipeline


def _db_with(stored: dict) -> MagicMock:
    """A database whose stored cut-off document is *stored* and follows what is saved."""
    db = MagicMock()
    db.app.get_head_thresholds.side_effect = lambda: dict(stored)
    db.app.set_head_thresholds.side_effect = lambda document: (stored.clear(), stored.update(document))
    return db


@pytest.mark.spec("20261224-131634-moods-are-always-derived-from-the-stored-raw-scores-and-raw-scores-are-n")
@pytest.mark.proves(
    "so a change to calibration or to a head's thresholds re-decides every affected song without loading models or audio"
)
def test_saving_requeues_songs_and_starts_apply() -> None:
    facade, pipeline = _facade()
    with (
        patch(f"{_F}.discover_heads", return_value=_HEADS),
        patch(f"{_F}.load_cutoff_overrides", return_value={}),
        patch(f"{_F}.save_cutoff_override") as save,
        patch(f"{_F}.bulk_set_not_calibrated") as requeue,
    ):
        assert facade.set_cutoffs(_HAPPY, 1, {"loose": 0.5, "regular": 0.6, "strict": 0.7}) is True
    assert save.call_args.args[1] == (_HAPPY, 1)
    assert save.call_args.args[2].strict == 0.7
    requeue.assert_called_once()
    pipeline.start_calibration_apply.assert_called_once()


@pytest.mark.spec("20261225-230618-a-request-refused-for-bad-input-changes-nothing")
@pytest.mark.proves("A request refused for bad input changes nothing.")
@pytest.mark.spec("20261223-194624-generating-calibration-and-applying-it-do-not-run-at-the-same-time")
@pytest.mark.proves("Changing a head's thresholds is refused while songs are being brought up to date.")
@pytest.mark.parametrize(
    ("head", "index", "values", "running", "error"),
    [
        ("nope", 0, {}, False, LookupError),
        ("my-own-head", 0, {"loose": 0.5, "regular": 0.6, "strict": 0.7}, False, LookupError),  # nothing shipped
        (_HAPPY, 2, {"loose": 0.5, "regular": 0.6, "strict": 0.7}, False, LookupError),
        (_HAPPY, 0, {"loose": 0.9, "regular": 0.5, "strict": 0.95}, False, ValueError),
        (_HAPPY, 0, {"loose": 0.5, "regular": 0.6, "strict": 0.7}, True, RuntimeError),
    ],
)
def test_rejected_changes_store_nothing(
    head: str, index: int, values: dict[str, float], running: bool, error: type[Exception]
) -> None:
    facade, pipeline = _facade(running=running)
    with (
        patch(f"{_F}.discover_heads", return_value=_HEADS),
        patch(f"{_F}.load_cutoff_overrides", return_value={}),
        patch(f"{_F}.save_cutoff_override") as save,
        pytest.raises(error),
    ):
        facade.set_cutoffs(head, index, values)
    save.assert_not_called()
    pipeline.start_calibration_apply.assert_not_called()


@pytest.mark.spec("20261221-073411-a-head-s-tier-is-decided-by-its-own-cut-offs-and-limited-by-its-own-stab")
@pytest.mark.proves("Research can change the cut-offs of a label.")
def test_an_override_changes_one_label_and_leaves_the_other_label_and_other_heads_shipped() -> None:
    mine = TierCutoffs(loose=0.5, regular=0.6, strict=0.7)
    stored: dict = {}
    db = _db_with(stored)
    save_cutoff_override(db, (_HAPPY, 1), mine)

    assert stored == {_HAPPY: {"1": {"loose": 0.5, "regular": 0.6, "strict": 0.7}}}  # by index, never by label text
    assert load_cutoff_overrides(db) == {(_HAPPY, 1): mine}
    in_force = load_cutoffs(db)
    assert in_force[_HAPPY, 1] == mine
    assert {key: value for key, value in in_force.items() if key != (_HAPPY, 1)} == {
        key: value for key, value in SHIPPED_TIER_CUTOFFS.items() if key != (_HAPPY, 1)
    }

    facade = CalibrationFacade(db, models_dir="/m", pipeline=MagicMock())
    with patch(f"{_F}.discover_heads", return_value=_HEADS):
        listed = {(item["head"], item["output_index"]): item for item in facade.list_cutoffs()}
    assert [item["is_default"] for item in listed.values()] == [True, False]
    assert listed[_HAPPY, 1]["cutoffs"] == mine.to_dict()
    assert listed[_HAPPY, 1]["shipped"] == SHIPPED_TIER_CUTOFFS[_HAPPY, 1].to_dict()

    save_cutoff_override(db, (_HAPPY, 1), None)
    assert stored == {}  # the reset leaves nothing behind


@pytest.mark.spec("20261221-073411-calibration-rescales-a-raw-score-linearly-between-p5-and-p95")
@pytest.mark.proves("Each label of each head has its own pair, measured once over the pooled scores of 46,668 songs")
def test_the_shipped_calibration_is_shown_under_the_labels_the_heads_have_now() -> None:
    """A renamed label keeps its numbers, and a head without a shipped calibration is not listed."""
    facade, _pipeline = _facade()
    heads = [
        SimpleNamespace(name="mood_happy-msd-musicnn-1", labels=["Cheerful", "Not happy"]),
        SimpleNamespace(name="my-own-head", labels=["Loud", "Quiet"]),
    ]
    with patch(f"{_F}.discover_heads", return_value=heads):
        shown = facade.shipped_calibration()

    assert shown["songs"] == 46_668
    assert [(o["label"], o["p5"], o["p95"]) for o in shown["outputs"]] == [
        ("Cheerful", 0.001, 0.9546),
        ("Not happy", 0.0453, 0.9989),
    ]
    assert all(sum(output["spread"]) == 46_668 for output in shown["outputs"])


@pytest.mark.spec("20261223-194624-generating-calibration-and-applying-it-do-not-run-at-the-same-time")
@pytest.mark.proves("the second is refused while the first one's update runs")
def test_two_changes_made_together_are_taken_one_at_a_time() -> None:
    import threading

    facade, pipeline = _facade()
    updating = threading.Event()
    pipeline.is_calibration_apply_running.side_effect = updating.is_set
    pipeline.start_calibration_apply.side_effect = lambda: updating.set() or True
    first_saving = threading.Event()
    release = threading.Event()
    saved: list[object] = []
    outcomes: list[object] = []

    def save(_db: object, key: object, _cutoffs: object) -> None:
        saved.append(key)
        if len(saved) == 1:
            first_saving.set()
            release.wait(timeout=5.0)

    def change(index: int) -> None:
        try:
            outcomes.append(facade.set_cutoffs(_HAPPY, index, {"loose": 0.5, "regular": 0.6, "strict": 0.7}))
        except RuntimeError as refused:
            outcomes.append(refused)

    with (
        patch(f"{_F}.discover_heads", return_value=_HEADS),
        patch(f"{_F}.save_cutoff_override", side_effect=save),
        patch(f"{_F}.bulk_set_not_calibrated"),
    ):
        first = threading.Thread(target=change, args=(0,))
        second = threading.Thread(target=change, args=(1,))
        first.start()
        assert first_saving.wait(timeout=5.0)
        second.start()
        second.join(timeout=0.3)  # waits for the first change to reach its mood update
        release.set()
        first.join(timeout=5.0)
        second.join(timeout=5.0)

    assert saved == [(_HAPPY, 0)]
    assert [type(o) for o in outcomes] == [bool, RuntimeError]
