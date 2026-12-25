"""The cut-offs of one label: where its calibrated score reaches the loose, regular and strict tier."""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields
from typing import Any


@dataclass(frozen=True)
class TierCutoffs:
    """A label reaches ``loose`` / ``regular`` / ``strict`` when its calibrated score is at or above that value.

    Each is in (0, 1] and they do not fall: loose <= regular <= strict.
    """

    loose: float
    regular: float
    strict: float

    def __post_init__(self) -> None:
        for item in fields(self):
            value = getattr(self, item.name)
            if not isinstance(value, int | float) or isinstance(value, bool) or not 0.0 < float(value) <= 1.0:
                msg = f"{item.name} must be a number in (0, 1], got {value!r}"
                raise ValueError(msg)
        if not self.loose <= self.regular <= self.strict:
            msg = "tier cut-offs must rise: loose <= regular <= strict"
            raise ValueError(msg)

    def to_dict(self) -> dict[str, float]:
        return {key: float(value) for key, value in asdict(self).items()}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TierCutoffs:
        """Raises ``ValueError`` for a missing or unknown field, or a value out of range or order."""
        known = {item.name for item in fields(cls)}
        if set(data) != known:
            msg = f"cut-offs need exactly the fields {sorted(known)}, got {sorted(data)}"
            raise ValueError(msg)
        return cls(**{key: float(value) for key, value in data.items()})
