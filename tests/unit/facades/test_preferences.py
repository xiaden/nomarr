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


@pytest.mark.spec("20261221-073412-ui-preferences-start-simple-update-partially-and-refuse-malformed-values")
@pytest.mark.unit
@pytest.mark.proves('A new install\'s UI mode is "simple"; an update changes only the supplied fields')
def test_new_install_starts_simple_and_updates_are_partial() -> None:
    facade = PreferencesFacade(_FakeDb())  # type: ignore[arg-type]
    assert facade.get().mode == "simple"

    facade.update({"seen_intros": ["calibration", "calibration"]})
    updated = facade.update({"mode": "expert"})

    assert updated.mode == "expert"
    assert updated.seen_intros == ["calibration"]


@pytest.mark.spec("20261221-073412-ui-preferences-start-simple-update-partially-and-refuse-malformed-values")
@pytest.mark.unit
@pytest.mark.parametrize("changes", [{"mode": "wizard"}, {"open_layers": "explain"}, {"seen_intros": [1]}])
@pytest.mark.proves(
    "A mode other than simple or expert, a non-list open_layers or seen_intros, or a list with non-string items is refused with ValueError"
)
def test_invalid_preferences_are_rejected(changes: dict[str, Any]) -> None:
    facade = PreferencesFacade(_FakeDb())  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        facade.update(changes)
