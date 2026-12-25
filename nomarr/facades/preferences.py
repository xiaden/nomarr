"""Web UI preferences: the Simple/Expert mode, intros already seen, layers left open."""

from __future__ import annotations

import threading
from dataclasses import asdict, dataclass, field
from typing import TYPE_CHECKING, Any, Literal

if TYPE_CHECKING:
    from nomarr.persistence.db import Database

Mode = Literal["simple", "expert"]


@dataclass
class UiPreferences:
    """The account's UI preferences. New installs start in Simple mode."""

    mode: Mode = "simple"
    seen_intros: list[str] = field(default_factory=list)
    open_layers: list[str] = field(default_factory=list)


class PreferencesFacade:
    """Read and update the stored UI preferences."""

    def __init__(self, db: Database) -> None:
        self._db = db
        # An update reads the stored preferences, changes them and writes them all back: two made together
        # must not each start from the same stored values and drop the other's change.
        self._lock = threading.Lock()

    def get(self) -> UiPreferences:
        stored = self._db.app.get_ui_preferences()
        mode = stored.get("mode")
        return UiPreferences(
            mode=mode if mode in ("simple", "expert") else "simple",
            seen_intros=[str(v) for v in stored.get("seen_intros", []) if isinstance(v, str)],
            open_layers=[str(v) for v in stored.get("open_layers", []) if isinstance(v, str)],
        )

    def update(self, changes: dict[str, Any]) -> UiPreferences:
        """Apply a partial update (only known fields) and return the result.

        Raises:
            ValueError: A field has the wrong type or an unknown mode.

        """
        with self._lock:
            return self._update(changes)

    def _update(self, changes: dict[str, Any]) -> UiPreferences:
        current = asdict(self.get())
        if "mode" in changes:
            if changes["mode"] not in ("simple", "expert"):
                raise ValueError("mode must be 'simple' or 'expert'")
            current["mode"] = changes["mode"]
        for key in ("seen_intros", "open_layers"):
            if key in changes:
                values = changes[key]
                if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
                    raise ValueError(f"{key} must be a list of strings")
                current[key] = list(dict.fromkeys(values))
        self._db.app.set_ui_preferences(current)
        return self.get()
