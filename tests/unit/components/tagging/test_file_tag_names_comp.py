"""The file names of Nomarr's tags are decided from the registered heads.

"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from nomarr.components.tagging.file_tag_names_comp import load_file_tag_names
from nomarr.helpers.dataclasses.ml_model_output_dataclass import ModelOutput

_HAPPY_MUSICNN = "nom:happy_musicnn_mood_happy-msd-musicnn-1"
_HAPPY_EFFNET = "nom:happy_effnet_mood_happy-discogs-effnet-1"
_SAD = "nom:sad_musicnn_mood_sad-msd-musicnn-1"
_NOT_HAPPY = "nom:not_happy_musicnn_mood_happy-msd-musicnn-1"


def _model(model_id: str, stem: str, *, configured: bool = True) -> SimpleNamespace:
    return SimpleNamespace(id=model_id, model_stem=stem, fully_configured=configured)


def _db(models: list[SimpleNamespace], labels: dict[str, list[str]]) -> SimpleNamespace:
    outputs = {
        model_id: [
            ModelOutput(output_id=f"{model_id}-{i}", label=label, fully_labeled=True) for i, label in enumerate(ls)
        ]
        for model_id, ls in labels.items()
    }
    return SimpleNamespace(
        ml=SimpleNamespace(list_models=lambda: models, list_model_outputs=lambda model_id: outputs.get(model_id, []))
    )


@pytest.mark.spec("20261222-040330-a-head-s-score-is-written-to-files-as-nom-label-with-the-backbone-append")
@pytest.mark.unit
def test_distinct_labels_get_the_plain_label_name() -> None:
    """The production case: every head output has its own label, so no backbone is appended."""
    db = _db(
        [_model("a", "mood_happy"), _model("b", "mood_sad")], {"a": ["happy", "not_happy"], "b": ["sad", "not_sad"]}
    )
    names = load_file_tag_names(db)  # type: ignore[arg-type]
    assert names.file_name(_HAPPY_MUSICNN) == "nom:happy"
    assert names.file_name(_SAD) == "nom:sad"


@pytest.mark.spec("20261222-040330-a-head-s-score-is-written-to-files-as-nom-label-with-the-backbone-append")
@pytest.mark.unit
def test_two_registered_heads_sharing_a_label_both_get_the_backbone() -> None:
    db = _db([_model("a", "mood_happy"), _model("b", "mood_happy_effnet")], {"a": ["happy"], "b": ["happy"]})
    names = load_file_tag_names(db)  # type: ignore[arg-type]
    assert names.file_name(_HAPPY_MUSICNN) == "nom:happy_musicnn"
    assert names.file_name(_HAPPY_EFFNET) == "nom:happy_effnet"
    assert names.file_name(_SAD) == "nom:sad"


@pytest.mark.spec("20261222-040330-a-head-s-score-is-written-to-files-as-nom-label-with-the-backbone-append")
@pytest.mark.unit
def test_a_head_that_is_not_fully_configured_does_not_count() -> None:
    db = _db(
        [_model("a", "mood_happy"), _model("b", "mood_happy_effnet", configured=False)],
        {"a": ["happy"], "b": ["happy"]},
    )
    assert load_file_tag_names(db).file_name(_HAPPY_MUSICNN) == "nom:happy"  # type: ignore[arg-type]


@pytest.mark.spec("20261222-040330-a-head-s-score-is-written-to-files-as-nom-label-with-the-backbone-append")
@pytest.mark.unit
def test_non_labels_count_as_their_not_form() -> None:
    """``non_happy`` is tagged ``not_happy``, so it collides with another head's ``not_happy``."""
    db = _db([_model("a", "mood_happy"), _model("b", "other")], {"a": ["non_happy"], "b": ["not_happy"]})
    assert load_file_tag_names(db).file_name(_NOT_HAPPY) == "nom:not_happy_musicnn"  # type: ignore[arg-type]


@pytest.mark.spec("20261222-040330-a-head-s-score-is-written-to-files-as-nom-label-with-the-backbone-append")
@pytest.mark.unit
def test_a_regression_head_tags_its_mood_terms() -> None:
    """Regression heads name their tags by mood term, not by output label."""
    db = _db(
        [_model("a", "engagement_regression"), _model("b", "mood_engaging")], {"a": ["engagement"], "b": ["engaging"]}
    )
    names = load_file_tag_names(db)  # type: ignore[arg-type]
    key = "nom:engaging_effnet_engagement_regression-discogs-effnet-1"
    assert names.file_name(key) == "nom:engaging_effnet"


@pytest.mark.spec("20261222-040330-a-head-s-score-is-written-to-files-as-nom-label-with-the-backbone-append")
@pytest.mark.unit
def test_registered_display_labels_are_compared_and_named_as_file_labels() -> None:
    """``Not happy`` (two heads) is one file label, ``not_happy``; the key keeps the label as registered."""
    db = _db(
        [_model("a", "mood_happy-msd-musicnn-1"), _model("b", "other-discogs-effnet-1")],
        {"a": ["Happy", "Not happy"], "b": ["Calm", "not_happy"]},
    )
    names = load_file_tag_names(db)  # type: ignore[arg-type]
    assert names.file_name("nom:Not happy_musicnn_mood_happy-msd-musicnn-1") == "nom:not_happy_musicnn"
    assert names.file_name("nom:Happy_musicnn_mood_happy-msd-musicnn-1") == "nom:happy"
