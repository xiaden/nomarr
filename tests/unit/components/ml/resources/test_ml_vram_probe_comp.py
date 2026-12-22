"""Tests for ``nomarr.components.ml.resources.ml_vram_probe_comp``."""

from __future__ import annotations

import sys
from unittest.mock import MagicMock, call, patch

import pytest

from nomarr.components.ml.resources.ml_vram_probe_comp import (
    probe_all_models,
)


@pytest.mark.unit
class TestProbeAllModels:
    @pytest.mark.spec("20261222-034800-ml-workers-admit-models-against-a-promised-measured-or-conservative-vram")
    @pytest.mark.spec("20261221-061057-gpu-capacity-measurements-warm-the-cuda-context-before-attributing-model")
    def test_persists_measurements_via_set_model_vram_limit(self) -> None:
        db = MagicMock()
        backbone = MagicMock()
        backbone._path = "backbone.onnx"
        head = MagicMock()
        head._path = "head.onnx"

        with (
            patch(
                "nomarr.components.ml.resources.ml_vram_probe_comp.discover_backbone_models",
                return_value=[backbone],
            ),
            patch(
                "nomarr.components.ml.resources.ml_vram_probe_comp.discover_head_models_no_db",
                return_value=[head],
            ),
            patch(
                "nomarr.components.ml.resources.ml_vram_probe_comp.get_vram_usage_mb",
                return_value={"used_mb": 100, "total_mb": 1000},
            ),
            patch("nomarr.components.ml.resources.ml_vram_probe_comp._init_cuda_context"),
            patch(
                "nomarr.components.ml.resources.ml_vram_probe_comp._make_probe_waveform",
                return_value="waveform",
            ),
            patch(
                "nomarr.components.ml.resources.ml_vram_probe_comp._probe_single_model",
                side_effect=[100, None],
            ),
        ):
            probe_all_models(db, "models")

        assert db.app.set_model_vram_limit.call_args_list == [
            call("backbone.onnx", 110),
            call("head.onnx", sys.maxsize),
        ]


@pytest.mark.spec("20261222-023508-the-production-image-holds-only-what-runs-and-is-built-from-pinned-sourc")
@pytest.mark.unit
class TestWarmupModelShipsWithPackage:
    def test_warmup_model_lives_in_the_package_not_tests(self) -> None:
        # Spec: the production image does not carry tests/, so the CUDA warm-up
        # model must ship inside the nomarr package or every probe skips warm-up.
        from pathlib import Path

        import nomarr
        from nomarr.components.ml.resources import ml_vram_probe_comp

        path = ml_vram_probe_comp._WARMUP_FIXTURE_PATH
        assert path.is_file()
        assert path.resolve().is_relative_to(Path(nomarr.__file__).resolve().parent)
