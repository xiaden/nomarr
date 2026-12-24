"""The mood mix candidate gate: a song carries a mood when its mood tags say so.

Proves that the gate reads the label the tagger registered for the mood head's mood class (not a guessed
word), from the inclusive ``nom:mood-regular`` tier (regular or stronger), by exact value ("Happy" never
matches "Not happy"), and reports an unknown label instead of guessing.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from nomarr.components.tagging import mood_gate_comp
from nomarr.helpers.dataclasses.ml_model_output_dataclass import ModelOutput


def _db(outputs: list[ModelOutput], stem: str = "mood_party-msd-musicnn-1") -> MagicMock:
    db = MagicMock()
    model = MagicMock(model_stem=stem)
    model.id = "m1"
    db.ml.list_models.return_value = [model]
    db.ml.list_model_outputs.return_value = outputs
    return db


@pytest.mark.spec("20261221-061020-mood-mixes-rank-mood-carriers-by-the-similarity-of-their-mood-head-contr")
@pytest.mark.unit
@pytest.mark.proves("hold the registered output label for that mood")
def test_the_label_is_the_registered_label_of_the_heads_mood_class() -> None:
    # mood_party: output 1 is the mood class (output 0 is "Not party-like")
    db = _db(
        [
            ModelOutput(output_id="a", output_index=0, label="Not party-like"),
            ModelOutput(output_id="b", output_index=1, label="Party-like"),
        ]
    )

    assert mood_gate_comp.mood_label(db, "party") == "Party-like"


@pytest.mark.spec("20261221-061020-mood-mixes-rank-mood-carriers-by-the-similarity-of-their-mood-head-contr")
@pytest.mark.unit
@pytest.mark.proves("if that label is unavailable the mix is unavailable rather than treating every song as a carrier")
def test_an_unregistered_head_has_no_label_and_no_gate() -> None:
    db = _db([ModelOutput(output_id="a", output_index=1, label="Party-like")], stem="some_other_head")

    assert mood_gate_comp.mood_label(db, "party") is None
    assert mood_gate_comp.songs_with_mood(db, "party") is None


@pytest.mark.spec("20261221-061020-mood-mixes-rank-mood-carriers-by-the-similarity-of-their-mood-head-contr")
@pytest.mark.unit
@pytest.mark.proves(
    "its tags in the inclusive regular-or-stronger mood tier hold the registered output label for that mood"
)
def test_songs_come_from_the_regular_tier_by_exact_value(monkeypatch: pytest.MonkeyPatch) -> None:
    db = _db([ModelOutput(output_id="a", output_index=1, label="Party-like")])
    seen: list[tuple[str, str]] = []

    def fake(_db: object, name: str, value: str, namespace: str = "nom") -> set[str]:
        seen.append((name, value))
        return {"song"}

    monkeypatch.setattr(mood_gate_comp, "get_file_ids_with_exact_tag", fake)

    assert mood_gate_comp.songs_with_mood(db, "party") == {"song"}
    assert seen == [("nom:mood-regular", "Party-like")]
