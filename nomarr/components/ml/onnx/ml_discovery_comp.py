"""Discovery module — finds and organises model files using folder structure.

Structure: ``models/<backbone>/embeddings/*.onnx`` and
``models/<backbone>/heads/<type>/*.onnx``.

When a :class:`~nomarr.persistence.db.Database` is available,
:func:`discover_heads` resolves labels and release dates from
``ml_models`` / ``ml_model_outputs`` tables.  JSON sidecar files are
**not** read at runtime — they are irrelevant for ONNX-only deployments.
"""

from __future__ import annotations

import glob
import hashlib
import logging
import os
from typing import TYPE_CHECKING

from nomarr.helpers.constants.text_search import VIBE_BACKBONE, VIBE_MODEL_DIR
from nomarr.helpers.tag_key_mapping import build_head_key

if TYPE_CHECKING:
    from nomarr.components.ml.onnx.ml_backbone import ONNXBackboneModel
    from nomarr.components.ml.onnx.ml_head import ONNXHeadModel
    from nomarr.persistence.db import Database

logger = logging.getLogger(__name__)


class HeadInfo:
    """Container for a head model with its associated embedding model info.

    All metadata is sourced from the ``ml_models`` / ``ml_model_outputs``
    DB rows (or from JSON sidecars as a fallback when no DB handle is
    available).  Structured metadata eliminates fragile substring matching
    in tag keys.
    """

    def __init__(
        self,
        *,
        name: str,
        labels: list[str],
        backbone: str,
        head_type: str,
        model_stem: str,
        model_path: str,
        embedding_graph: str,
        is_regression_head: bool = False,
    ) -> None:
        self.name = name
        self._labels = list(labels)
        self.backbone = backbone
        self.head_type = head_type
        self.model_stem = model_stem
        self.model_path = model_path
        self.embedding_graph = embedding_graph
        self.is_regression_head = is_regression_head

    @property
    def kind(self) -> str:
        """Return head kind: 'regression', 'multilabel', 'multiclass', or 'embedding'."""
        head_type_lower = self.head_type.lower()
        if "regression" in head_type_lower:
            return "regression"
        if "multilabel" in head_type_lower:
            return "multilabel"
        if "multiclass" in head_type_lower or "classification" in head_type_lower:
            return "multiclass"
        return "multiclass"

    @property
    def labels(self) -> list[str]:
        """Return output labels."""
        return self._labels

    def build_versioned_tag_key(
        self,
        label: str,
        calib_method: str = "none",
        calib_version: int = 0,
    ) -> tuple[str, str]:
        """Build a tag key from model metadata.

        Format:
        - model_key: ``{label}_{backbone}_{model_stem}``
        - calibration_id: ``{calib_method}_{calib_version}``

        Args:
            label: Friendly label (e.g., ``"happy"``, ``"approachable"``)
            calib_method: Calibration method (``"platt"``, ``"isotonic"``, ``"none"``)
            calib_version: Calibration version number

        Returns:
            Tuple of ``(model_tag_key, calibration_id)``

        """
        model_key = build_head_key(label, self.backbone, self.model_stem)
        calibration_id = f"{calib_method}_{calib_version}"
        return (model_key, calibration_id)


# Known regression heads (output continuous values, not class labels)
_REGRESSION_HEADS = {"approachability_regression", "engagement_regression"}


def _resolve_embedding_graph(models_dir: str, backbone: str) -> str | None:
    """Find the ONNX embedding graph for *backbone*.

    Checks ``embeddings/`` then ``embedding/`` (musicnn convention).
    Returns the first ``.onnx`` file found, or ``None``.
    """
    backbone_dir = os.path.join(models_dir, backbone)
    for embed_folder in ("embeddings", "embedding"):
        embed_dir = os.path.join(backbone_dir, embed_folder)
        if not os.path.isdir(embed_dir):
            continue
        onnx_files = sorted(glob.glob(os.path.join(embed_dir, "*.onnx")))
        if onnx_files:
            return onnx_files[0]
    return None


def discover_backbones(models_dir: str) -> list[str]:
    """Discover available embedding backbones from folder structure.

    A backbone is valid if it has an ``embeddings/`` (or ``embedding/``)
    subdirectory containing at least one ``.onnx`` graph file.

    Structure expected::

        models/<backbone>/embeddings/*.onnx  (or embedding/*.onnx for musicnn)

    Args:
        models_dir: Root directory containing model folders

    Returns:
        Sorted list of backbone identifiers (e.g., ``["effnet", "musicnn"]``)

    """
    backbones: list[str] = []

    for backbone_dir in glob.glob(os.path.join(models_dir, "*")):
        if not os.path.isdir(backbone_dir):
            continue

        backbone = os.path.basename(backbone_dir)

        # Try both "embeddings" (plural) and "embedding" (singular) for compatibility
        embeddings_dir = os.path.join(backbone_dir, "embeddings")
        if not os.path.isdir(embeddings_dir):
            embeddings_dir = os.path.join(backbone_dir, "embedding")

        if not os.path.isdir(embeddings_dir):
            continue

        # Require at least one .onnx graph file
        if glob.glob(os.path.join(embeddings_dir, "*.onnx")):
            backbones.append(backbone)

    return sorted(backbones)


def discover_vector_backbones(models_dir: str) -> list[str]:
    """Every backbone that stores vectors: the audio backbones, and ``vibe`` when text search's model is installed."""
    from nomarr.components.ml.text_search.ml_vibe_text_comp import find_vibe_model

    backbones = discover_backbones(models_dir)
    if find_vibe_model(models_dir) is not None:
        backbones.append(VIBE_BACKBONE)
    return backbones


# ---------------------------------------------------------------------------
# discover_heads — DB-first with filesystem fallback
# ---------------------------------------------------------------------------


def _discover_heads_from_db(models_dir: str, db: Database) -> list[HeadInfo]:
    """Build :class:`HeadInfo` objects from ``ml_models`` / ``ml_model_outputs``.

    Only models with ``fully_configured`` truthy (non-zero) are returned.
    Embedding graph paths are resolved from the filesystem so that the
    returned objects are ready for inference.
    """
    heads: list[HeadInfo] = []
    all_models = db.ml.list_models()

    for doc in all_models:
        if not doc.fully_configured:
            continue

        backbone: str = doc.backbone
        head_type: str = doc.head_type
        model_stem: str = doc.model_stem
        model_path: str = doc.path

        embedding_graph = _resolve_embedding_graph(models_dir, backbone)
        if not embedding_graph:
            logger.warning(
                "[discovery] Skipping %s: no embedding graph found for backbone %s",
                model_stem,
                backbone,
            )
            continue

        # Label i must belong to output i: a head with a missing or unlabelled output does not run.
        model_id: str = doc.id
        by_index = {od.output_index: od for od in db.ml.list_model_outputs(model_id) if od.output_index is not None}
        ordered = [by_index.get(i) for i in range(doc.output_count)]
        if any(od is None or not od.fully_labeled or od.label is None for od in ordered):
            logger.warning("[discovery] Skipping %s: not every output is labelled", model_stem)
            continue
        labels = [od.label for od in ordered if od is not None and od.label is not None]

        heads.append(
            HeadInfo(
                name=model_stem,
                labels=labels,
                backbone=backbone,
                head_type=head_type,
                model_stem=model_stem,
                model_path=model_path,
                embedding_graph=embedding_graph,
                is_regression_head=model_stem in _REGRESSION_HEADS,
            )
        )

    heads.sort(key=lambda h: h.name)
    return heads


def discover_heads_no_db(models_dir: str) -> list[HeadInfo]:
    """Discover heads WITHOUT a database by walking ``*.onnx`` files.

    **For capacity probing and model-suite hashing only.**  Returns
    :class:`HeadInfo` objects with empty labels — label data requires a
    live database.  Inference-path code must use :func:`discover_heads`
    with a real :class:`Database` handle.

    JSON sidecar files are **not** read; they do not exist for ONNX-only
    deployments.
    """
    heads: list[HeadInfo] = []

    for backbone_dir in sorted(glob.glob(os.path.join(models_dir, "*"))):
        if not os.path.isdir(backbone_dir):
            continue

        backbone = os.path.basename(backbone_dir)

        embedding_graph = _resolve_embedding_graph(models_dir, backbone)
        if not embedding_graph:
            continue

        heads_dir = os.path.join(backbone_dir, "heads")
        if not os.path.isdir(heads_dir):
            continue

        for head_type_dir in sorted(glob.glob(os.path.join(heads_dir, "*"))):
            if not os.path.isdir(head_type_dir):
                continue

            head_type = os.path.basename(head_type_dir)

            for onnx_path in sorted(glob.glob(os.path.join(head_type_dir, "*.onnx"))):
                model_stem = os.path.splitext(os.path.basename(onnx_path))[0]
                is_reg = "regression" in head_type.lower()
                heads.append(
                    HeadInfo(
                        name=model_stem,
                        labels=[],
                        backbone=backbone,
                        head_type=head_type,
                        model_stem=model_stem,
                        model_path=onnx_path,
                        embedding_graph=embedding_graph,
                        is_regression_head=is_reg,
                    )
                )

    heads.sort(key=lambda h: h.name)
    return heads


def discover_heads(
    models_dir: str,
    db: Database,
) -> list[HeadInfo]:
    """Discover all classification/regression heads from the database.

    Queries ``ml_models`` (filtered to ``fully_configured`` truthy) and
    ``ml_model_outputs`` for labels and release dates, producing a list of
    :class:`HeadInfo` objects ready for inference.

    Use :func:`discover_heads_no_db` for capacity-probe / hashing paths
    that do not have access to a database handle.

    Args:
        models_dir: Root directory containing model folders.
        db: Database handle.  Required.

    Returns:
        Sorted list of :class:`HeadInfo` objects.

    """
    return _discover_heads_from_db(models_dir, db)


def compute_model_suite_hash(
    models_dir: str,
) -> str:
    """Compute a deterministic hash representing the installed ML model suite.

    This hash changes when:
    - Model files are added/removed
    - A model file is replaced with different weights (file size changes)

    Hashes sorted ``(relative_path, file_size)`` tuples for every ``*.onnx``
    file under *models_dir*.  No database connection or sidecar files required.

    Args:
        models_dir: Directory containing model files.

    Returns:
        Short hex hash (12 chars) representing the model suite version.
        Returns ``"unknown"`` if no models found or discovery fails.

    """
    try:
        entries: list[tuple[str, int]] = []
        for root, _dirs, files in sorted(os.walk(models_dir)):
            if os.path.relpath(root, models_dir).split(os.sep)[0] == VIBE_MODEL_DIR:
                continue  # text search's model makes no tags: adding it must not queue a re-analysis
            for filename in sorted(files):
                if filename.endswith(".onnx"):
                    filepath = os.path.join(root, filename)
                    rel_path = os.path.relpath(filepath, models_dir)
                    entries.append((rel_path, os.path.getsize(filepath)))
        if not entries:
            return "unknown"
        sig_str = "|".join(f"{p}:{s}" for p, s in entries)
        return hashlib.md5(sig_str.encode("utf-8"), usedforsecurity=False).hexdigest()[:12]

    except OSError:
        return "unknown"


def discover_backbone_models(models_dir: str) -> list[ONNXBackboneModel]:
    """Discover backbone ONNX models and return ready-to-use ONNXBackboneModel instances.

    Walks ``models/<backbone>/embeddings/*.onnx`` (``embedding/`` variant for
    musicnn) and constructs one :class:`ONNXBackboneModel` per ``.onnx`` file
    found.  Only ``.onnx`` files are considered — ``.pb`` falls outside the
    scope of the new model classes.

    Args:
        models_dir: Root directory containing backbone sub-directories.

    Returns:
        List of :class:`ONNXBackboneModel` instances sorted by backbone name.

    """
    from nomarr.components.ml.onnx.ml_backbone import ONNXBackboneModel

    models: list[ONNXBackboneModel] = []

    for backbone_dir in glob.glob(os.path.join(models_dir, "*")):
        if not os.path.isdir(backbone_dir):
            continue

        # Try both "embeddings" (plural) and "embedding" (singular for musicnn)
        embeddings_dir = os.path.join(backbone_dir, "embeddings")
        if not os.path.isdir(embeddings_dir):
            embeddings_dir = os.path.join(backbone_dir, "embedding")

        if not os.path.isdir(embeddings_dir):
            continue

        models.extend(
            ONNXBackboneModel(onnx_path) for onnx_path in sorted(glob.glob(os.path.join(embeddings_dir, "*.onnx")))
        )

    models.sort(key=lambda m: m.backbone_name)
    return models


def discover_head_models_no_db(models_dir: str) -> list[ONNXHeadModel]:
    """Discover head ONNX models with empty labels — no database required.

    Walks ``models/<backbone>/heads/<type>/*.onnx`` and constructs one
    :class:`ONNXHeadModel` per ``.onnx`` file found, with no labels or
    release dates populated.

    **For VRAM probing and capacity checks only.**  Inference-path code
    must use :func:`discover_head_models` with a real database handle.

    Args:
        models_dir: Root directory containing backbone sub-directories.

    Returns:
        List of :class:`ONNXHeadModel` instances sorted by
        ``(backbone_name, head_type, model_name)``.

    """
    from nomarr.components.ml.onnx.ml_head import ONNXHeadModel

    models: list[ONNXHeadModel] = []

    for backbone_dir in glob.glob(os.path.join(models_dir, "*")):
        if not os.path.isdir(backbone_dir):
            continue

        heads_dir = os.path.join(backbone_dir, "heads")
        if not os.path.isdir(heads_dir):
            continue

        for head_type_dir in sorted(glob.glob(os.path.join(heads_dir, "*"))):
            if not os.path.isdir(head_type_dir):
                continue

            models.extend(
                ONNXHeadModel(onnx_path) for onnx_path in sorted(glob.glob(os.path.join(head_type_dir, "*.onnx")))
            )

    models.sort(key=lambda m: (m.backbone_name, m.head_type, m.model_name))
    return models


def discover_head_models(
    models_dir: str,
    db: Database,
) -> list[ONNXHeadModel]:
    """Discover head ONNX models with labels sourced from the database.

    Walks ``models/<backbone>/heads/<type>/*.onnx`` and constructs one
    :class:`ONNXHeadModel` per file that is registered, fully configured and
    fully labelled.  Labels and release dates are injected from the database
    via :func:`discover_heads`; any other file is left out.

    Use :func:`discover_head_models_no_db` for VRAM probing and capacity
    checks that do not require label data.

    Args:
        models_dir: Root directory containing backbone sub-directories.
        db: Database handle.  Required for label injection.

    Returns:
        List of :class:`ONNXHeadModel` instances sorted by
        ``(backbone_name, head_type, model_name)``.

    """
    from pathlib import Path as _Path

    from nomarr.components.ml.onnx.ml_head import ONNXHeadModel

    # Build metadata lookup from HeadInfo (DB-backed).
    head_info_map: dict[tuple[str, str], HeadInfo] = {
        (hi.backbone, hi.model_stem): hi for hi in discover_heads(models_dir, db)
    }

    models: list[ONNXHeadModel] = []

    for backbone_dir in glob.glob(os.path.join(models_dir, "*")):
        if not os.path.isdir(backbone_dir):
            continue

        heads_dir = os.path.join(backbone_dir, "heads")
        if not os.path.isdir(heads_dir):
            continue

        for head_type_dir in sorted(glob.glob(os.path.join(heads_dir, "*"))):
            if not os.path.isdir(head_type_dir):
                continue

            for onnx_path in sorted(glob.glob(os.path.join(head_type_dir, "*.onnx"))):
                info = head_info_map.get((os.path.basename(backbone_dir), _Path(onnx_path).stem))
                if info is None:
                    continue  # not registered, not fully configured or not fully labelled: it must not tag songs
                models.append(
                    ONNXHeadModel(
                        onnx_path,
                        meta=info,  # type: ignore[arg-type]  # ml_discovery_comp.HeadInfo vs ml_head_dto.HeadInfo
                    )
                )

    models.sort(key=lambda m: (m.backbone_name, m.head_type, m.model_name))
    return models
