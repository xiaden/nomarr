"""Saving a head's thresholds re-decides every song's tiers from stored head streams.

Thresholds belong to a classifier and are tunable in Research; calibration changes need no rescan
(head streams are written on ML analysis only).
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from nomarr.facades.calibration import CalibrationConfig, CalibrationFacade

pytestmark = pytest.mark.unit
_F = "nomarr.facades.calibration"


def _facade(*, running: bool = False) -> tuple[CalibrationFacade, MagicMock]:
    pipeline = MagicMock()
    pipeline.is_calibration_generation_running.return_value = running
    pipeline.is_calibration_apply_running.return_value = False
    pipeline.reapply_calibration.return_value = True
    return CalibrationFacade(MagicMock(), CalibrationConfig(models_dir="/m", namespace="nom"), pipeline), pipeline


@pytest.mark.spec("20261221-073411-setting-a-head-s-thresholds-sends-every-song-back-to-calibration-and-sta")
@pytest.mark.proves("sends every song back to not-calibrated and starts a calibration apply")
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
    pipeline.reapply_calibration.assert_called_once()


@pytest.mark.spec("20261221-073411-setting-a-head-s-thresholds-sends-every-song-back-to-calibration-and-sta")
@pytest.mark.proves("None resets to defaults")
def test_reset_stores_none() -> None:
    facade, _ = _facade()
    with (
        patch(f"{_F}.discover_heads", return_value=[SimpleNamespace(name="mood_happy")]),
        patch(f"{_F}.save_head_thresholds") as save,
        patch(f"{_F}.bulk_set_not_calibrated"),
    ):
        facade.set_head_thresholds("mood_happy", None)
    assert save.call_args.args[2] is None


@pytest.mark.spec("20261221-073411-setting-a-head-s-thresholds-sends-every-song-back-to-calibration-and-sta")
@pytest.mark.parametrize(
    ("head", "values", "running", "error"),
    [
        ("nope", {}, False, LookupError),
        ("mood_happy", {"loose": 0.9, "regular": 0.5, "strict": 0.95}, False, ValueError),
        ("mood_happy", {}, True, RuntimeError),
    ],
)
@pytest.mark.proves("refused with nothing stored and no apply started for an unknown head")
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
    pipeline.reapply_calibration.assert_not_called()
