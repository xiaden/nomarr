"""Tests for ``nomarr.components.ml.onnx.ml_model_registry_comp``."""

from __future__ import annotations

import hashlib
from unittest.mock import MagicMock

import pytest

from nomarr.components.ml.onnx.ml_model_registry_comp import (
    ensure_model_outputs,
    list_fully_labeled_model_outputs,
    update_model_output_label,
)
from nomarr.helpers.dataclasses.ml_model_output_dataclass import ModelOutput


@pytest.mark.unit
class TestListFullyLabeledModelOutputs:
    """Tests for ``list_fully_labeled_model_outputs``."""

    @pytest.mark.spec("20261222-034755-only-fully-configured-registered-ml-heads-tag-songs")
    @pytest.mark.proves("A head runs only when every output is registered and labelled")
    def test_filters_to_only_fully_labeled(self) -> None:
        mock_db = MagicMock()
        mock_db.ml.list_model_outputs.return_value = [
            ModelOutput(output_id="a", output_index=0, fully_labeled=True, label="mood"),
            ModelOutput(output_id="b", output_index=1, fully_labeled=False),
            ModelOutput(output_id="c", output_index=2, fully_labeled=True, label="genre"),
        ]

        result = list_fully_labeled_model_outputs(mock_db, "model-1")

        assert result == [
            ModelOutput(output_id="a", output_index=0, fully_labeled=True, label="mood"),
            ModelOutput(output_id="c", output_index=2, fully_labeled=True, label="genre"),
        ]


@pytest.mark.unit
class TestEnsureModelOutputs:
    """Tests for ``ensure_model_outputs``."""

    @pytest.mark.spec("20261222-034755-only-fully-configured-registered-ml-heads-tag-songs")
    @pytest.mark.proves("every output is registered and labelled")
    def test_inserts_missing_output_and_preserves_domain_metadata(self) -> None:
        mock_db = MagicMock()
        output_key = hashlib.sha256(b"model-1:0").hexdigest()[:16]
        mock_db.ml.get_model_output.return_value = None
        mock_db.ml.list_model_outputs.return_value = [ModelOutput(output_id=output_key, output_index=0)]

        result = ensure_model_outputs(mock_db, model_id="model-1", output_count=1)

        assert result == [ModelOutput(output_id=output_key, output_index=0)]
        mock_db.ml.replace_model_output.assert_called_once_with(
            "model-1",
            output_key,
            output_index=0,
            label=None,
            fully_labeled=False,
        )

    @pytest.mark.spec("20261221-073411-registering-a-model-by-path-is-idempotent-and-never-overwrites-configure")
    @pytest.mark.proves("re-registering outputs keeps an output's existing label and fully-labeled flag")
    def test_preserves_existing_label_and_fully_labeled_flag(self) -> None:
        mock_db = MagicMock()
        output_key = hashlib.sha256(b"model-1:0").hexdigest()[:16]
        existing = ModelOutput(output_id=output_key, output_index=0, label="existing", fully_labeled=True)
        mock_db.ml.get_model_output.return_value = existing
        mock_db.ml.list_model_outputs.return_value = [existing]

        result = ensure_model_outputs(mock_db, model_id="model-1", output_count=1)

        assert result == [existing]
        mock_db.ml.replace_model_output.assert_called_once_with(
            "model-1",
            output_key,
            output_index=0,
            label="existing",
            fully_labeled=True,
        )


@pytest.mark.unit
class TestUpdateModelOutputLabel:
    """Tests for ``update_model_output_label``."""

    @pytest.mark.spec("20261222-034755-only-fully-configured-registered-ml-heads-tag-songs")
    @pytest.mark.proves("every output is registered and labelled")
    def test_updates_existing_output(self) -> None:
        mock_db = MagicMock()
        existing = ModelOutput(output_id="output-1", output_index=7)
        mock_db.ml.get_model_output.return_value = existing

        update_model_output_label(mock_db, model_id="model-1", output_id="output-1", label="mood")

        mock_db.ml.replace_model_output.assert_called_once_with(
            "model-1",
            "output-1",
            output_index=7,
            label="mood",
            fully_labeled=True,
        )
