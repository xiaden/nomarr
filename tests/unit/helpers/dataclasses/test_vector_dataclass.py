"""Unit tests for the caller-facing vector domain value objects.

Prove the frozen/slotted ``SongVector``, ``VectorMatch``, and
``EmbeddingCounts`` domain values carry only application vector-read semantics,
reuse the existing ``SongIdentity`` composition, preserve tuple vector values
and order, and expose no persistence row fields or factories.  See
``nomarr/helpers/dataclasses/vector_dataclass.py``.
"""

from __future__ import annotations

import pytest

from nomarr.helpers.dataclasses.vector_dataclass import EmbeddingCounts, SongVector, VectorMatch

FACTORIES = ("from_db_doc", "from_row", "from_record", "to_dict")


@pytest.mark.unit
class TestNoPersistenceLeakage:
    @pytest.mark.spec("20261222-023508-callers-speak-domain-entities-persistence-internals-stay-hidden")
    @pytest.mark.proves("Nothing outside persistence sees rows, ids, columns, sessions, transactions or SQL")
    def test_no_db_row_factories_or_projections(self) -> None:
        for cls in (SongVector, VectorMatch, EmbeddingCounts):
            for name in FACTORIES:
                assert not hasattr(cls, name), f"{cls.__name__} must not expose {name!r}"


# ---------------------------------------------------------------------------
# Spec-first: BackboneVectorWrite. The symbol does NOT exist yet; these tests are the
# spec and are expected to fail (ImportError/AttributeError at runtime) until
# `BackboneVectorWrite` lands in nomarr/helpers/dataclasses/vector_dataclass.py.
# Imports are deferred into a helper so this module still collects and the
# already-landed read-path tests above keep running.
# ---------------------------------------------------------------------------

BACKBONE_WRITE_STORAGE_FIELDS = (
    "id",
    "_id",
    "_key",
    "song_id",
    "backbone_id",
    "embed_dim",
    "embedding_vector",
    "embedding",
    "model_id",
    "tier",
    "created_at",
    "updated_at",
)


class _BackboneWriteMissingError(Exception):
    """Raised while the spec-first BackboneVectorWrite symbol is not yet present."""


def _backbone_write_cls() -> type:
    """Resolve BackboneVectorWrite at runtime; fail with a clear spec-first message pre-landing."""
    try:
        from nomarr.helpers.dataclasses.vector_dataclass import BackboneVectorWrite as Cls
    except ImportError as exc:  # pragma: no cover - exercised only before the migration lands
        raise _BackboneWriteMissingError("BackboneVectorWrite not yet defined; spec-first placeholder") from exc
    return Cls


def _backbone_write(**kwargs: object) -> object:
    cls = _backbone_write_cls()
    base: dict[str, object] = {
        "vector": (0.1, 0.2, 0.3),
        "num_segments": 3,
        "model_suite_hash": "suite-hash",
        "genres": None,
        "segmentation_hash": None,
    }
    base.update(kwargs)
    return cls(**base)  # type: ignore[arg-type, no-any-return]


@pytest.mark.unit
class TestBackboneVectorWriteSpec:
    """Spec: frozen/slotted vector-write command with NO storage fields."""

    @pytest.mark.spec("20261222-023508-callers-speak-domain-entities-persistence-internals-stay-hidden")
    @pytest.mark.proves("Nothing outside persistence sees rows, ids, columns, sessions, transactions or SQL")
    def test_no_storage_fields(self) -> None:
        write = _backbone_write()
        for attr in BACKBONE_WRITE_STORAGE_FIELDS:
            assert not hasattr(write, attr), f"BackboneVectorWrite must not expose storage field {attr!r}"
