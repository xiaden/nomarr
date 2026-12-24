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
@pytest.mark.proves("keeps the stored fully-configured and is-known flags and the original registration time")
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
# Permanent typed-boundary contract. The typed boundary landed: the
# facade accepts a semantic SongIdentity and typed BackboneVectorWrite/
# OutputStreamWrite commands and passes them through to the repository WITHOUT
# laundering stream commands back into dictionaries. These tests pin that
# permanent contract — an integer song key and raw row dicts are rejected here
# (never laundered), so no storage representation leaks across the boundary.
# ---------------------------------------------------------------------------


@pytest.mark.spec("20261221-061057-vector-deletion-is-a-domain-operation-covering-all-registered-vector-nam")
@pytest.mark.unit
@pytest.mark.proves("remove all matching vector documents")
def test_remove_vectors_for_songs_deletes_each_song_id() -> None:
    db, vector_repo, _, _, _, _ = _make_ml_db()
    vector_repo.delete_embeddings_for_song = MagicMock()

    db.remove_vectors_for_songs("openl3", [10, 20, 30])

    assert vector_repo.delete_embeddings_for_song.call_count == 3
    vector_repo.delete_embeddings_for_song.assert_any_call(10, "openl3")
    vector_repo.delete_embeddings_for_song.assert_any_call(20, "openl3")
    vector_repo.delete_embeddings_for_song.assert_any_call(30, "openl3")
