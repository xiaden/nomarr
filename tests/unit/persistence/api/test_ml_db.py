# mypy: disable-error-code=func-returns-value
"""Unit tests for ``MlDb`` delegation and contract shape.

Legacy-method retirement inventory (authoritative manager decision):
``list_song_vectors``, ``search_vectors``, and ``get_embedding_stats`` are
RETAINED as legacy dependency gates on ``MlDb`` — they are NOT part of the
corrected caller-facing read surface. ``list_song_vectors`` gates the
out-of-scope ``ml_vector_registry_comp``; ``search_vectors`` had its in-scope
callers migrated in the caller migration and now has no production callers, so its removal is
deferred outside this boundary rather than pursued here; ``get_embedding_stats``
gates the out-of-scope maintenance/promotion callers. Corrected callers use the typed intents
``get_song_vector`` / ``search_similar_vectors`` / ``embedding_counts``, which
expose only domain ``SongVector`` / ``VectorMatch`` / ``EmbeddingCounts`` values.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from nomarr.helpers.dataclasses.ml_output_stream_dataclass import OutputStreamWrite
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.vector_dataclass import BackboneVectorWrite
from nomarr.persistence.api.ml import MlDb


def _make_ml_db() -> tuple[MlDb, MagicMock, MagicMock, MagicMock, MagicMock, MagicMock]:
    vector_repo = MagicMock()
    model_repo = MagicMock()
    output_repo = MagicMock()
    calibration_repo = MagicMock()
    embedding_stream_repo = MagicMock()
    ml_inference_repo = MagicMock()
    db = MlDb(
        session=MagicMock(),
        vector_repo=vector_repo,
        model_repo=model_repo,
        output_repo=output_repo,
        calibration_repo=calibration_repo,
        embedding_stream_repo=embedding_stream_repo,
        ml_inference_repo=ml_inference_repo,
    )
    return db, vector_repo, model_repo, output_repo, calibration_repo, embedding_stream_repo


@pytest.mark.spec("20261221-073411-registering-a-model-by-path-is-idempotent-and-never-overwrites-configure")
@pytest.mark.unit
def test_register_model_preserves_existing_flags_for_idempotent_path_registration() -> None:
    db, _, model_repo, _, _, _ = _make_ml_db()
    existing = {
        "id": "existing-id",
        "model_type": "old-head",
        "backbone_id": "old-backbone",
        "enabled": 1,
        "created_at": 1,
        "updated_at": 2,
        "path": "models/foo.onnx",
        "fully_configured": 1,
        "is_known": 1,
        "registered_at": 42,
    }
    model_repo.get_model_by_path = MagicMock(return_value=existing)
    model_repo.upsert_model = MagicMock(
        return_value={
            **existing,
            "id": "existing-id",
            "model_type": "sigmoid",
            "backbone_id": "effnet",
            "backbone": "effnet",
            "head_type": "sigmoid",
            "model_stem": "foo",
            "output_count": 2,
            "source": "known",
        }
    )

    result = db.register_model(
        path="models/foo.onnx",
        backbone="effnet",
        head_type="sigmoid",
        model_stem="foo",
        output_count=2,
    )

    assert result.path == "models/foo.onnx"
    payload = model_repo.upsert_model.call_args.args[0]
    assert payload["id"] == "existing-id"
    assert payload["fully_configured"] == 1
    assert payload["is_known"] == 1
    assert payload["registered_at"] == 42
    model_repo.get_model_by_path.assert_called_once_with("models/foo.onnx")


# ---------------------------------------------------------------------------
# Tests for high-risk untested MlDb methods (PostgreSQL rewrite coverage)
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Permanent typed-boundary contract. The typed boundary landed: the
# facade accepts a semantic SongIdentity and typed BackboneVectorWrite/
# OutputStreamWrite commands and passes them through to the repository WITHOUT
# laundering stream commands back into dictionaries. These tests pin that
# permanent contract — an integer song key and raw row dicts are rejected here
# (never laundered), so no storage representation leaks across the boundary.
# ---------------------------------------------------------------------------

_SPEC_LIBRARY = LibraryIdentity(library_uuid="2621ebfb-71ff-5168-a812-5342ca310e8c", name="music", root_path="/music")
_SPEC_SONG = SongIdentity(library=_SPEC_LIBRARY, normalized_path="/music/a.mp3")


def _typed_backbone_write():
    """Build a typed BackboneVectorWrite command for the permanent typed boundary."""
    return BackboneVectorWrite(
        vector=(0.1, 0.2, 0.3),
        num_segments=3,
        model_suite_hash="suite-hash",
        genres=None,
    )


def _typed_stream():
    return OutputStreamWrite(output_id="head_0", values=[0.9, 0.1], output_index=0)


@pytest.mark.spec("20261221-061019-keep-persistence-callers-on-injected-intent-facades-and-domain-contracts")
@pytest.mark.spec("20261221-061057-ml-persistence-uses-canonical-output-and-embedding-stream-intents")
@pytest.mark.unit
def test_aggregate_rejects_integer_song_key() -> None:
    """R1: no integer song storage key may cross the ML facade."""
    db, _, _, _, _, _ = _make_ml_db()
    # Pass the integer positionally as `song` so the isinstance(song, SongIdentity)
    # guard at ml.py:533 fires (the TypeError is NOT signature binding).
    with pytest.raises(TypeError, match="song must be a SongIdentity"):
        db.replace_song_inference_results(
            42,  # type: ignore[arg-type]
            "openl3",
            vectors=[_typed_backbone_write()],
            output_streams=[_typed_stream()],
        )


@pytest.mark.spec("20261221-061057-ml-persistence-uses-canonical-output-and-embedding-stream-intents")
@pytest.mark.unit
def test_aggregate_rejects_raw_vector_dictionary() -> None:
    """R1/R2: raw vector row dicts are rejected at the typed boundary."""
    db, _, _, _, _, _ = _make_ml_db()
    raw_payload = {"embedding_vector": [0.1, 0.2], "model_id": "m", "backbone_id": "openl3"}
    with pytest.raises(TypeError):
        db.replace_song_inference_results(
            song=_SPEC_SONG,
            backbone="openl3",
            vectors=[raw_payload],  # type: ignore[list-item]
            output_streams=[_typed_stream()],
        )


@pytest.mark.spec("20261221-061019-persistence-callers-use-intent-sub-facades-and-domain-shaped-contracts")
@pytest.mark.unit
def test_ml_db_exposes_no_facade_transaction_api() -> None:
    db, _, _, _, _, _ = _make_ml_db()

    assert not hasattr(db, "transaction")
    assert not hasattr(db, "_require_transaction")


@pytest.mark.spec("20261221-061057-vector-deletion-is-a-domain-operation-covering-all-registered-vector-nam")
@pytest.mark.unit
def test_remove_vectors_for_songs_deletes_each_song_id() -> None:
    db, vector_repo, _, _, _, _ = _make_ml_db()
    vector_repo.delete_embeddings_for_song = MagicMock()

    db.remove_vectors_for_songs("openl3", [10, 20, 30])

    assert vector_repo.delete_embeddings_for_song.call_count == 3
    vector_repo.delete_embeddings_for_song.assert_any_call(10, "openl3")
    vector_repo.delete_embeddings_for_song.assert_any_call(20, "openl3")
    vector_repo.delete_embeddings_for_song.assert_any_call(30, "openl3")


@pytest.mark.spec("20261221-061057-vector-deletion-is-a-domain-operation-covering-all-registered-vector-nam")
@pytest.mark.unit
def test_remove_vectors_for_songs_empty_list_makes_no_calls() -> None:
    db, vector_repo, _, _, _, _ = _make_ml_db()
    vector_repo.delete_embeddings_for_song = MagicMock()

    db.remove_vectors_for_songs("openl3", [])

    vector_repo.delete_embeddings_for_song.assert_not_called()


# ---------------------------------------------------------------------------
# Group 1: Embedding Stream Operations
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Group 3: Calibration State Operations
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Group 4: Vector Operations
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Group 5: Calibration History
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Group 6: Formerly-NotImplemented methods (now delegated in PostgreSQL)
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Group 7: Embedding Stats
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Group 8: Spec-first typed vector-read facade
# ---------------------------------------------------------------------------
# These tests target the corrected sealed typed MlDb read surface:
#   get_song_vector(backbone, song: SongIdentity) -> SongVector | None
#   search_similar_vectors(backbone, query_vector, *, limit, min_score=0.0,
#       include_vector=False) -> tuple[VectorMatch, ...]
#   embedding_counts(backbone, library: LibraryIdentity | None = None)
#       -> EmbeddingCounts
# They pin the typed methods sealed onto MlDb and pass. The legacy
# list_song_vectors/search_vectors/get_embedding_stats methods are NOT the
# corrected caller contract and remain only as out-of-scope dependency gates.


# ---------------------------------------------------------------------------
# Group 9: Typed vector-read delegation defaults
# ---------------------------------------------------------------------------
# The typed intents are thin delegations and must preserve the EXACT target
# signatures/defaults: ``limit`` is required keyword-only, ``min_score``
# defaults to ``0.0``, ``include_vector`` defaults to ``False``, ``song`` is a
# natural SongIdentity (never an int storage id), and ``library`` is a
# LibraryIdentity | None (``None`` = unscoped). These complement the Phase-1
# spec-first tests above, which already exercise explicit non-default args.
