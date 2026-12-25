"""Saving a head's thresholds re-decides every song's tiers from stored head streams.

Thresholds belong to a classifier and are tunable in Research; calibration changes need no rescan
(head streams are written on ML analysis only).
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from nomarr.facades.calibration import CalibrationFacade

pytestmark = pytest.mark.unit
_F = "nomarr.facades.calibration"


def _facade(*, running: bool = False) -> tuple[CalibrationFacade, MagicMock]:
    pipeline = MagicMock()
    pipeline.is_calibration_apply_running.return_value = running
    pipeline.start_calibration_apply.return_value = True
    return CalibrationFacade(MagicMock(), models_dir="/m", pipeline=pipeline), pipeline


@pytest.mark.spec("20261224-131634-moods-are-always-derived-from-the-stored-raw-scores-and-raw-scores-are-n")
@pytest.mark.proves(
    "so a change to calibration or to a head's thresholds re-decides every affected song without loading models or audio"
)
def test_saving_requeues_songs_and_starts_apply() -> None:
    facade, pipeline = _facade()
    with (
        patch(f"{_F}.discover_heads", return_value=[SimpleNamespace(name="mood_happy")]),
        patch(f"{_F}.save_head_thresholds") as save,
        patch(f"{_F}.bulk_set_not_calibrated") as requeue,
    ):
        assert facade.set_head_thresholds("mood_happy", {"loose": 0.5, "regular": 0.6, "strict": 0.7}) is True
    assert save.call_args.args[1] == "mood_happy"
    assert save.call_args.args[2].strict == 0.7
    requeue.assert_called_once()
    pipeline.start_calibration_apply.assert_called_once()


@pytest.mark.spec("20261221-101950-a-refused-or-failed-write-changes-nothing")
@pytest.mark.proves("A request refused for bad input changes nothing.")
@pytest.mark.spec("20261223-194624-generating-calibration-and-applying-it-do-not-run-at-the-same-time")
@pytest.mark.proves("Changing a head's thresholds is refused while songs are being brought up to date.")
@pytest.mark.parametrize(
    ("head", "values", "running", "error"),
    [
        ("nope", {}, False, LookupError),
        ("mood_happy", {"loose": 0.9, "regular": 0.5, "strict": 0.95}, False, ValueError),
        ("mood_happy", {}, True, RuntimeError),
    ],
)
def test_rejected_changes_store_nothing(
    head: str, values: dict[str, float], running: bool, error: type[Exception]
) -> None:
    facade, pipeline = _facade(running=running)
    with (
        patch(f"{_F}.discover_heads", return_value=[SimpleNamespace(name="mood_happy")]),
        patch(f"{_F}.save_head_thresholds") as save,
        pytest.raises(error),
    ):
        facade.set_head_thresholds(head, values)
    save.assert_not_called()
    pipeline.start_calibration_apply.assert_not_called()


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
