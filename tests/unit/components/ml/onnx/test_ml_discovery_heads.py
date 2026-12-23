"""Only registered, fully configured and fully labelled heads are discovered."""

from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING
from unittest.mock import MagicMock

import pytest

from nomarr.components.ml.onnx.ml_discovery_comp import discover_head_models, discover_heads
from nomarr.helpers.dataclasses.ml_model_output_dataclass import ModelOutput

if TYPE_CHECKING:
    from pathlib import Path

_SPEC = "20261222-034755-only-fully-configured-registered-ml-heads-tag-songs"


def _model(stem: str, *, configured: bool = True, outputs: int = 2) -> SimpleNamespace:
    return SimpleNamespace(
        id=f"id-{stem}",
        backbone="effnet",
        head_type="mood",
        model_stem=stem,
        path=f"effnet/heads/mood/{stem}.onnx",
        fully_configured=configured,
        output_count=outputs,
    )


def _install(models: Path, *stems: str) -> None:
    (models / "effnet" / "embeddings").mkdir(parents=True)
    (models / "effnet" / "embeddings" / "emb.onnx").write_bytes(b"e")
    heads = models / "effnet" / "heads" / "mood"
    heads.mkdir(parents=True)
    for stem in stems:
        (heads / f"{stem}.onnx").write_bytes(b"h")


def _db(models: list[SimpleNamespace], outputs: dict[str, list[ModelOutput]]) -> MagicMock:
    db = MagicMock()
    db.ml.list_models.return_value = models
    db.ml.list_model_outputs.side_effect = lambda model_id: outputs.get(model_id, [])
    return db


def _out(index: int, label: str | None) -> ModelOutput:
    return ModelOutput(output_id=f"o{index}", output_index=index, label=label, fully_labeled=label is not None)


@pytest.mark.spec(_SPEC)
@pytest.mark.unit
def test_a_head_file_without_a_configured_registration_is_not_discovered(tmp_path: Path) -> None:
    _install(tmp_path, "ready", "switched_off", "unregistered")
    db = _db(
        [_model("ready"), _model("switched_off", configured=False)],
        {"id-ready": [_out(0, "a"), _out(1, "b")], "id-switched_off": [_out(0, "a"), _out(1, "b")]},
    )

    found = discover_head_models(str(tmp_path), db)

    assert [m.model_name for m in found] == ["ready"]
    assert found[0].meta.labels == ["a", "b"]


@pytest.mark.spec(_SPEC)
@pytest.mark.unit
def test_a_head_with_an_unlabelled_output_is_skipped_so_labels_never_shift_columns(tmp_path: Path) -> None:
    _install(tmp_path, "partial")
    db = _db([_model("partial", outputs=3)], {"id-partial": [_out(0, None), _out(1, "b"), _out(2, "c")]})

    assert discover_heads(str(tmp_path), db) == []
    assert discover_head_models(str(tmp_path), db) == []


@pytest.mark.spec(_SPEC)
@pytest.mark.unit
def test_labels_are_placed_by_output_index(tmp_path: Path) -> None:
    _install(tmp_path, "shuffled")
    db = _db([_model("shuffled")], {"id-shuffled": [_out(1, "b"), _out(0, "a")]})

    assert discover_heads(str(tmp_path), db)[0].labels == ["a", "b"]
