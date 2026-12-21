"""Tests for ml_capacity_probe_comp.py."""

from __future__ import annotations

import os
import tempfile
from unittest.mock import MagicMock, patch

import pytest

from nomarr.components.ml.resources.ml_capacity_probe_comp import (
    CapacityEstimate,
    compute_model_set_hash,
    get_or_run_capacity_probe,
)

pytestmark = pytest.mark.unit


class TestComputeModelSetHash:
    """Tests for compute_model_set_hash()."""

    @pytest.mark.spec("20261221-061019-ml-workers-admit-model-execution-only-against-measured-or-conservative-r")
    def test_hash_is_deterministic(self):
        """Same models directory produces same hash."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # Create fake model files
            os.makedirs(os.path.join(tmpdir, "effnet", "heads"))
            model_file = os.path.join(tmpdir, "effnet", "heads", "genre.onnx")
            with open(model_file, "wb") as f:
                f.write(b"fake model data")

            hash1 = compute_model_set_hash(tmpdir)
            hash2 = compute_model_set_hash(tmpdir)

            assert hash1 == hash2
            # Verify we actually hashed file content, not empty input
            empty_hash = compute_model_set_hash(tempfile.mkdtemp())
            assert hash1 != empty_hash

    @pytest.mark.spec("20261221-061019-ml-workers-admit-model-execution-only-against-measured-or-conservative-r")
    def test_hash_changes_with_different_files(self):
        """Hash changes when model files change."""
        with tempfile.TemporaryDirectory() as tmpdir1, tempfile.TemporaryDirectory() as tmpdir2:
            # First dir with one model
            os.makedirs(os.path.join(tmpdir1, "effnet"))
            with open(os.path.join(tmpdir1, "effnet", "model.onnx"), "wb") as f:
                f.write(b"model1")

            # Second dir with different model
            os.makedirs(os.path.join(tmpdir2, "effnet"))
            with open(os.path.join(tmpdir2, "effnet", "model.onnx"), "wb") as f:
                f.write(b"model2_different")

            hash1 = compute_model_set_hash(tmpdir1)
            hash2 = compute_model_set_hash(tmpdir2)

            assert hash1 != hash2
            # Both should have found files (not empty hashes)
            empty_hash = compute_model_set_hash(tempfile.mkdtemp())
            assert hash1 != empty_hash
            assert hash2 != empty_hash


class TestGetOrRunCapacityProbe:
    """Tests for get_or_run_capacity_probe()."""

    @pytest.mark.spec("20261221-061019-ml-workers-admit-model-execution-only-against-measured-or-conservative-r")
    def test_returns_cached_estimate_when_exists(self):
        """Returns cached estimate if it exists for the model hash."""
        mock_db = MagicMock()
        mock_db.app.get_capacity_estimate.return_value = CapacityEstimate(
            model_set_hash="abc123",
            measured_backbone_vram_mb=8000,
            estimated_worker_ram_mb=2000,
            gpu_capable=False,
            is_conservative=False,
        )

        with (
            tempfile.TemporaryDirectory() as tmpdir,
            patch(
                "nomarr.components.ml.resources.ml_capacity_probe_comp.compute_model_set_hash",
                return_value="abc123",
            ),
            patch(
                "nomarr.components.ml.resources.ml_capacity_probe_comp.check_nvidia_gpu_capability",
                return_value=True,
            ),
        ):
            result = get_or_run_capacity_probe(
                db=mock_db,
                models_dir=tmpdir,
                worker_id="worker-1",
            )

        assert result.model_set_hash == "abc123"
        assert result.measured_backbone_vram_mb == 8000
        assert result.is_conservative is False
