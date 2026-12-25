"""Tests for ``nomarr.components.ml.onnx.ml_known_models_comp``.

Verifies that the label index ordering in KNOWN_MODELS matches the upstream
MTG Essentia model metadata.  These tests guard against accidental re-reversal
of the class orderings.

The output order is each model's own metadata file
(https://essentia.upf.edu/models/classification-heads/<name>/<stem>.json, "classes"),
not the prose class lists in ``docs/upstream/modelsinfo.md``: that page writes
"party, non_party", "relaxed, non_relaxed" and "sad, non_sad", while the metadata
lists the negative class first for those three and for approachability. Checked on the
shipped ONNX files over 600 songs: mood_relaxed's index 0 rises with "aggressive"
(r = +0.74) and mood_party's index 0 falls with the danceability head's first class (r = -0.59).
"""

from __future__ import annotations

import pytest

from nomarr.components.ml.onnx.ml_known_models_comp import (
    KNOWN_MODELS,
    OPPONENT_MAP,
)


@pytest.mark.unit
class TestKnownModelsLabelOrdering:
    """Guard tests for class-index ordering in KNOWN_MODELS.

    Each test pins the label at index 0 for a specific model stem to prevent
    silent re-reversal of the bug fixed in this PR.  The authoritative class
    lists come from ``docs/upstream/modelsinfo.md``.
    """

    def _label_at(self, stem: str, index: int) -> str:
        outputs = KNOWN_MODELS[stem]
        label = next((label for idx, label in outputs if idx == index), None)
        assert label is not None, f"No output at index {index} for model '{stem}'"
        return label

    # -- voice/instrumental (upstream: "instrumental, voice") ----------------

    @pytest.mark.spec("20261221-073411-each-shipped-head-s-output-labels-come-from-that-head-s-own-essentia-met")
    @pytest.mark.proves("The order differs from head to head: some list the positive class first, some last.")
    def test_voice_instrumental_index0_is_instrumental(self) -> None:
        """Index 0 of voice_instrumental is the *instrumental* class."""
        assert self._label_at("voice_instrumental-msd-musicnn-1", 0) == "Instrumental only"

    # -- engagement (upstream model: idx0=low-engagement, idx1=captivating)

    @pytest.mark.spec("20261221-073411-each-shipped-head-s-output-labels-come-from-that-head-s-own-essentia-met")
    @pytest.mark.proves("The order differs from head to head: some list the positive class first, some last.")
    def test_engagement_2c_index0_is_not_captivating(self) -> None:
        """Index 0 of engagement_2c is the *low-engagement* class."""
        assert self._label_at("engagement_2c-discogs-effnet-1", 0) == "Not captivating"

    # -- mood models: metadata order differs per head -------------------------

    @pytest.mark.spec("20261221-073411-each-shipped-head-s-output-labels-come-from-that-head-s-own-essentia-met")
    @pytest.mark.proves("The order differs from head to head: some list the positive class first, some last.")
    def test_mood_happy_index0_is_happy(self) -> None:
        """Metadata: ["happy", "non_happy"]."""
        assert self._label_at("mood_happy-msd-musicnn-1", 0) == "Happy"

    @pytest.mark.spec("20261221-073411-each-shipped-head-s-output-labels-come-from-that-head-s-own-essentia-met")
    @pytest.mark.proves("The order differs from head to head: some list the positive class first, some last.")
    def test_mood_aggressive_is_aggressive_then_not_aggressive(self) -> None:
        """Metadata: ["aggressive", "not_aggressive"]; not "Relaxed", which is mood_relaxed's class."""
        assert self._label_at("mood_aggressive-msd-musicnn-1", 0) == "Aggressive"
        assert self._label_at("mood_aggressive-msd-musicnn-1", 1) == "Not aggressive"

    @pytest.mark.spec("20261221-073411-each-shipped-head-s-output-labels-come-from-that-head-s-own-essentia-met")
    @pytest.mark.proves("The order differs from head to head: some list the positive class first, some last.")
    def test_mood_party_index0_is_not_party(self) -> None:
        """Metadata: ["non_party", "party"]."""
        assert self._label_at("mood_party-msd-musicnn-1", 0) == "Not party-like"
        assert self._label_at("mood_party-msd-musicnn-1", 1) == "Party-like"

    @pytest.mark.spec("20261221-073411-each-shipped-head-s-output-labels-come-from-that-head-s-own-essentia-met")
    @pytest.mark.proves("The order differs from head to head: some list the positive class first, some last.")
    def test_mood_relaxed_index0_is_not_relaxed(self) -> None:
        """Metadata: ["non_relaxed", "relaxed"]."""
        assert self._label_at("mood_relaxed-msd-musicnn-1", 0) == "Not relaxed"
        assert self._label_at("mood_relaxed-msd-musicnn-1", 1) == "Relaxed"

    @pytest.mark.spec("20261221-073411-each-shipped-head-s-output-labels-come-from-that-head-s-own-essentia-met")
    @pytest.mark.proves("The order differs from head to head: some list the positive class first, some last.")
    def test_mood_sad_index0_is_not_sad(self) -> None:
        """Metadata: ["non_sad", "sad"]."""
        assert self._label_at("mood_sad-msd-musicnn-1", 0) == "Not sad"
        assert self._label_at("mood_sad-msd-musicnn-1", 1) == "Sad"

    @pytest.mark.spec("20261221-073411-each-shipped-head-s-output-labels-come-from-that-head-s-own-essentia-met")
    @pytest.mark.proves("The order differs from head to head: some list the positive class first, some last.")
    def test_approachability_index0_is_not_mainstream(self) -> None:
        """Metadata: ["not approachable", "approachable"]."""
        assert self._label_at("approachability_2c-discogs-effnet-1", 0) == "Not mainstream"
        assert self._label_at("approachability_2c-discogs-effnet-1", 1) == "Mainstream"

    # -- other models --------------------------------------------------------

    @pytest.mark.spec("20261221-073411-each-shipped-head-s-output-labels-come-from-that-head-s-own-essentia-met")
    @pytest.mark.proves("The order differs from head to head: some list the positive class first, some last.")
    def test_gender_index0_is_high_pitch(self) -> None:
        """Index 0 is the *female/high-pitch* class (upstream: "female, male")."""
        assert self._label_at("gender-msd-musicnn-1", 0) == "High-pitch vocal"

    @pytest.mark.spec("20261221-073411-each-shipped-head-s-output-labels-come-from-that-head-s-own-essentia-met")
    @pytest.mark.proves("The order differs from head to head: some list the positive class first, some last.")
    def test_timbre_index0_is_bright(self) -> None:
        """Index 0 is the *bright* class (upstream: "bright, dark")."""
        assert self._label_at("timbre-discogs-effnet-1", 0) == "Bright timbre"


_NAMED_BY_WHAT_IS_HEARD = {"gender-msd-musicnn-1", "timbre-discogs-effnet-1", "voice_instrumental-msd-musicnn-1"}
"""The vocal and timbre pairs: both classes name something heard, so both keep their own names."""


@pytest.mark.unit
class TestNotLabels:
    """The class that only says a quality was not found is that quality's label after ``Not``."""

    @pytest.mark.spec("20261221-073411-each-shipped-head-s-output-labels-come-from-that-head-s-own-essentia-met")
    @pytest.mark.proves(
        "A class that only says a quality was not found is named Not and the label of that quality "
        "(Not captivating, Not mainstream), never a word of its own: such a word reads as a finding the head did not make."
    )
    @pytest.mark.parametrize("stem", sorted(set(KNOWN_MODELS) - _NAMED_BY_WHAT_IS_HEARD))
    def test_the_negative_class_is_not_and_the_quality(self, stem: str) -> None:
        labels = [label for _, label in KNOWN_MODELS[stem]]
        assert len(labels) == 2
        negatives = [label for label in labels if label.startswith("Not ")]
        assert len(negatives) == 1, f"{stem}: exactly one class says the quality was not found, got {labels}"
        quality = next(label for label in labels if label not in negatives)
        assert negatives[0] == f"Not {quality[0].lower()}{quality[1:]}"


@pytest.mark.unit
class TestBuildOpponentMap:
    """Tests for ``build_opponent_map``."""

    @pytest.mark.spec("20261221-073410-opposing-mood-labels-are-derived-from-the-known-models-table")
    @pytest.mark.proves("Labels that are the two classes of one known head are opponents")
    def test_has_vocals_and_instrumental_only_are_opponents(self) -> None:
        assert "Instrumental only" in OPPONENT_MAP.get("Has vocals", set())
        assert "Has vocals" in OPPONENT_MAP.get("Instrumental only", set())

    @pytest.mark.spec("20261221-073410-opposing-mood-labels-are-derived-from-the-known-models-table")
    @pytest.mark.proves("Labels that are the two classes of one known head are opponents")
    def test_not_captivating_and_captivating_are_opponents(self) -> None:
        assert "Captivating" in OPPONENT_MAP.get("Not captivating", set())
        assert "Not captivating" in OPPONENT_MAP.get("Captivating", set())
