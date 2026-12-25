"""UI preferences: Simple by default, partial updates, validated values (docs/dev/ui-design.md)."""

from __future__ import annotations

from typing import Any

import pytest

from nomarr.facades.preferences import PreferencesFacade


class _FakeApp:
    def __init__(self) -> None:
        self.stored: dict[str, Any] = {}

    def get_ui_preferences(self) -> dict[str, Any]:
        return dict(self.stored)

    def set_ui_preferences(self, preferences: dict[str, Any]) -> None:
        self.stored = dict(preferences)


class _FakeDb:
    def __init__(self) -> None:
        self.app = _FakeApp()


@pytest.mark.spec("20261225-230657-everyday-controls-are-visible-and-rare-ones-are-folded-away")
@pytest.mark.proves(
    "Everyday controls are visible in Simple mode; controls for rare or expert use are folded or shown in Expert."
)
@pytest.mark.unit
def test_new_install_starts_simple_and_updates_are_partial() -> None:
    facade = PreferencesFacade(_FakeDb())  # type: ignore[arg-type]
    assert facade.get().mode == "simple"

    facade.update({"seen_intros": ["calibration", "calibration"]})
    updated = facade.update({"mode": "expert"})

    assert updated.mode == "expert"
    assert updated.seen_intros == ["calibration"]


@pytest.mark.spec("20261225-230618-a-request-refused-for-bad-input-changes-nothing")
@pytest.mark.proves("A request refused for bad input changes nothing.")
@pytest.mark.unit
@pytest.mark.parametrize("changes", [{"mode": "wizard"}, {"open_layers": "explain"}, {"seen_intros": [1]}])
def test_invalid_preferences_are_rejected(changes: dict[str, Any]) -> None:
    facade = PreferencesFacade(_FakeDb())  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        facade.update(changes)
