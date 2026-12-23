"""ML persistence sub-facade (``MlDb``).

Groups model, output-stream, vector, and calibration persistence into a single
intent facade wired as ``db.ml``.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, cast

from nomarr.helpers.dataclasses.ml_output_stream_dataclass import OutputStream, OutputStreamWrite
from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
from nomarr.helpers.dataclasses.vector_dataclass import BackboneInferenceWrite, BackboneVectorWrite
from nomarr.helpers.time_helper import now_ms

# This mapper edit accompanies the concurrent ML facade migration: keeping the
# conversion here makes the table repository's storage DTOs unable to escape.
from nomarr.persistence.api.library_map import LibraryMapDb
from nomarr.persistence.database.library_map_repo import LibraryMapRepo
from nomarr.persistence.mappers.calibration_mapper import (
    calibration_history_from_record,
    calibration_state_from_joined_record,
    calibration_state_from_record,
    calibration_state_payload,
)
from nomarr.persistence.mappers.model_mapper import (
    registered_model_from_record,
    registered_model_insert_payload,
)
from nomarr.persistence.mappers.output_mapper import model_output_from_record

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    import numpy as np
    from sqlalchemy.orm import Session, scoped_session

    from nomarr.helpers.dataclasses.calibration_history_dataclass import CalibrationHistorySnapshot
    from nomarr.helpers.dataclasses.calibration_state_dataclass import CalibrationState
    from nomarr.helpers.dataclasses.ml_embedding_stream_dataclass import EmbeddingStream
    from nomarr.helpers.dataclasses.ml_model_dataclass import RegisteredModel
    from nomarr.helpers.dataclasses.ml_model_output_dataclass import ModelOutput
    from nomarr.helpers.dataclasses.season_dataclass import SeasonalFilter
    from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity
    from nomarr.helpers.dataclasses.vector_dataclass import (
        ColdVectors,
        ColdVectorSignature,
        EmbeddingCounts,
        NeighbourBatch,
        SongToEmbed,
        SongVector,
        VectorMatch,
    )
    from nomarr.helpers.dto.model_repo_dto import ModelRecord
    from nomarr.helpers.dto.vector_repo_dto import EmbeddingRecord
    from nomarr.persistence.database.calibration_repo import CalibrationRepo
    from nomarr.persistence.database.embedding_stream_repo import EmbeddingStreamRepository
    from nomarr.persistence.database.ml_inference_repo import MlInferenceRepo
    from nomarr.persistence.database.model_repo import ModelRepo
    from nomarr.persistence.database.output_repo import OutputRepo
    from nomarr.persistence.database.vector_repo import VectorRepo

logger = logging.getLogger(__name__)


class MlMaintenanceDb:
    """Destructive whole-table resets for ``db.ml.maintenance``.

    Calibration state/history truncation is an explicit maintenance act and is
    therefore kept out of the routine calibration intent surface on ``MlDb``.
    """

    def __init__(self, calibration_repo: CalibrationRepo) -> None:
        self._calibration_repo = calibration_repo

    def truncate_calibration_states(self) -> None:
        """Truncate all calibration states (whole-table reset)."""
        self._calibration_repo.truncate_states()

    def truncate_calibration_history(self) -> None:
        """Truncate all calibration history snapshots (whole-table reset)."""
        self._calibration_repo.truncate_history()


class MlDb:
    """Persistence sub-facade for ML model, stream, vector, and calibration operations.

    Routine callers use the normalized ML intent methods on this facade.
    Destructive whole-table resets for calibration state/history live under
    ``maintenance`` (``db.ml.maintenance.truncate_calibration_states``,
    ``db.ml.maintenance.truncate_calibration_history``).
    """

    def __init__(
        self,
        *,
        session: scoped_session[Session],
        vector_repo: VectorRepo | None = None,
        model_repo: ModelRepo | None = None,
        output_repo: OutputRepo | None = None,
        calibration_repo: CalibrationRepo | None = None,
        embedding_stream_repo: EmbeddingStreamRepository | None = None,
        ml_inference_repo: MlInferenceRepo | None = None,
        library_map_repo: LibraryMapRepo | None = None,
    ) -> None:
        """Initialise the ML persistence facade.

        All repository parameters are ``Optional`` to support the phased
        migration to PostgreSQL — ``db.py`` wires SQL repos
        incrementally.  ``vector_repo``, ``model_repo``, and ``calibration_repo``
        are required by the routine top-level API and are validated during
        construction.

        Destructive calibration resets live under ``maintenance``
        (``db.ml.maintenance.truncate_calibration_states`` and
        ``db.ml.maintenance.truncate_calibration_history``).
        """
        self._vector_repo = vector_repo
        self._model_repo = model_repo
        self._output_repo = output_repo
        self._calibration_repo = calibration_repo
        self._embedding_stream_repo = embedding_stream_repo
        self._ml_inference_repo = ml_inference_repo
        self._session = session
        if vector_repo is None:
            raise ValueError("VectorRepo is required")
        if model_repo is None:
            raise ValueError("ModelRepo is required")
        if calibration_repo is None:
            raise ValueError("CalibrationRepo is required")
        assert calibration_repo is not None, "CalibrationRepo not wired"
        self.maintenance = MlMaintenanceDb(calibration_repo)
        self.library_map = LibraryMapDb(library_map_repo or LibraryMapRepo(session))

    # ------------------------------------------------------------------
    # Canonical routine top-level methods aligned with the DD contract
    # ------------------------------------------------------------------

    def list_vector_collection_names(self) -> list[str]:
        """Return registered backbone identifiers used by vector storage.

        PostgreSQL stores all vectors in one table, so these are logical
        collection names rather than table names. Model registrations are the
        authoritative source for available backbone identifiers.
        """
        assert self._model_repo is not None, "ModelRepo not wired"
        return sorted({model.backbone_id for model in self.list_models()})

    def list_output_streams_for_song(self, song: SongIdentity) -> tuple[OutputStream, ...]:
        """Return canonical streams for a semantic song locator.

        Missing or stale locators return an empty tuple. Persistence resolves
        storage identifiers privately and owns deterministic ordering.
        """
        assert self._output_repo is not None, "OutputRepo not wired"
        # Concurrent ML output-stream work also touches this boundary; this mapper
        # is intentionally kept here so callers never depend on repository rows.
        return tuple(
            OutputStream(
                output_id=record["output_id"],
                output_index=record["output_index"],
                values=record["values"],
            )
            for record in self._output_repo.list_output_streams_for_song(song)
        )

    def list_output_stream_values(self, output_id: str) -> list[list[float]]:
        """Return every song's raw stream for one model output (calibration input)."""
        assert self._output_repo is not None, "OutputRepo not wired"
        return self._output_repo.list_stream_values_for_output(output_id)

    # Legacy dependency gate (RETAINED — NOT the corrected read surface):
    # ``list_song_vectors`` is kept only as a dependency gate for the
    # out-of-scope caller ``ml_vector_registry_comp`` (see manager retirement
    # inventory). Corrected callers use the typed ``get_song_vector`` /
    # ``search_similar_vectors`` / ``embedding_counts`` intents below. It
    # becomes a removal candidate once that out-of-scope caller migrates.
    def list_song_vectors(self, collection_name: str, song_id: int, *, tier: str = "cold") -> list[EmbeddingRecord]:
        """Return embedding records for one song, backbone, and tier.

        ``collection_name`` is the backbone identifier. PostgreSQL uses a single
        ``embeddings`` table with a ``backbone_id`` column.
        """
        assert self._vector_repo is not None, "VectorRepo not wired"
        return self._vector_repo.get_embeddings_for_song(song_id, collection_name, tier)

    # ------------------------------------------------------------------
    # Typed vector-read intents — the corrected caller-facing surface
    # ------------------------------------------------------------------
    # These are the ONLY approved caller-facing vector-read methods. They take
    # natural SongIdentity/LibraryIdentity values, return domain
    # SongVector/VectorMatch/EmbeddingCounts objects, and are thin delegations
    # to the matching typed VectorRepo methods. No raw persistence DTO, row
    # mapping, integer storage id, table name, or session crosses MlDb here.

    def get_song_vector(self, backbone: str, song: SongIdentity, *, include_hot: bool = False) -> SongVector | None:
        """Return the single cold-tier stored vector for a ``(backbone, song)`` (hot too with *include_hot*).

        Thin delegation to :meth:`VectorRepo.get_song_vector`. *song* is a
        natural :class:`SongIdentity` (never an integer storage id); an
        unresolved song returns ``None``. Cold-only selection, identity
        resolution, and row mapping stay in the repository. Returns a domain
        :class:`SongVector` carrying the actual stored embedding.
        """
        assert self._vector_repo is not None, "VectorRepo not wired"
        return self._vector_repo.get_song_vector(backbone, song, include_hot=include_hot)

    def has_song_vector(self, backbone: str, song: SongIdentity, model_tag: str) -> bool:
        """Whether *song* has a *backbone* vector, hot or cold, made by model version *model_tag*."""
        assert self._vector_repo is not None, "VectorRepo not wired"
        return self._vector_repo.has_song_vector(backbone, song, model_tag)

    def search_similar_vectors(
        self,
        backbone: str,
        query_vector: Sequence[float],
        *,
        limit: int,
        min_score: float = 0.0,
        include_vector: bool = False,
        seasonal: SeasonalFilter | None = None,
    ) -> tuple[VectorMatch, ...]:
        """Return nearest-neighbour matches as domain :class:`VectorMatch` values.

        ``seasonal`` narrows the songs by their season mark (:class:`SeasonalFilter`).

        Thin delegation to :meth:`VectorRepo.search_similar_vectors`. Keeps the
        exact keyword-only signature/defaults (``limit`` required, ``min_score``
        default ``0.0``, ``include_vector`` default ``False``). Each match
        carries a natural :class:`SongIdentity` and the cosine score; vectors
        are included only when requested.
        """
        assert self._vector_repo is not None, "VectorRepo not wired"
        return self._vector_repo.search_similar_vectors(
            backbone,
            query_vector,
            limit=limit,
            min_score=min_score,
            include_vector=include_vector,
            seasonal=seasonal,
        )

    def search_neighbours_batch(
        self, backbone: str, queries: np.ndarray, *, limit: int, seasonal: SeasonalFilter | None = None
    ) -> NeighbourBatch:
        """The *limit* nearest cold songs of each query vector (rows of *queries*), their vectors, in one read.

        ``seasonal`` narrows the songs by their season mark before the limit applies (:class:`SeasonalFilter`).
        """
        assert self._vector_repo is not None, "VectorRepo not wired"
        return self._vector_repo.search_neighbours_batch(backbone, queries, limit=limit, seasonal=seasonal)

    def cold_vector_signature(self, backbone: str) -> ColdVectorSignature:
        """Count and newest change time of *backbone*'s cold vectors; a cache key for indexes built from them."""
        assert self._vector_repo is not None, "VectorRepo not wired"
        return self._vector_repo.cold_vector_signature(backbone)

    def list_cold_vectors(self, backbone: str) -> ColdVectors:
        """Every song's cold vector for *backbone* in one read (float32 matrix, songs in a stable order)."""
        assert self._vector_repo is not None, "VectorRepo not wired"
        return self._vector_repo.list_cold_vectors(backbone)

    def embedding_counts(
        self,
        backbone: str,
        library: LibraryIdentity | None = None,
    ) -> EmbeddingCounts:
        """Return hot/cold embedding tallies for a backbone, optionally by library.

        Thin delegation to :meth:`VectorRepo.get_embedding_counts`. *library* is
        a natural :class:`LibraryIdentity` (never an integer storage id); an
        unresolved/name-only library in a scoped query yields zero counts (the
        repository never raises). Returns a domain :class:`EmbeddingCounts`.
        """
        assert self._vector_repo is not None, "VectorRepo not wired"
        return self._vector_repo.get_embedding_counts(backbone, library=library)

    def get_model(self, model_id: str) -> RegisteredModel | None:
        """Return the registered model for ``model_id``, or None if absent."""
        assert self._model_repo is not None, "ModelRepo not wired"
        record = self._model_repo.get_model(model_id)
        return registered_model_from_record(record) if record else None

    def get_model_by_path(self, path: str) -> RegisteredModel | None:
        """Return the registered model for ``path``, or None if absent."""
        assert self._model_repo is not None, "ModelRepo not wired"
        record = self._model_repo.get_model_by_path(path)
        return registered_model_from_record(record) if record else None

    def get_model_by_type(self, model_type: str) -> RegisteredModel | None:
        """Return the registered model whose ``model_type`` matches."""
        assert self._model_repo is not None, "ModelRepo not wired"
        record = self._model_repo.get_model_by_type(model_type)
        return registered_model_from_record(record) if record else None

    def register_model(
        self,
        *,
        path: str,
        backbone: str,
        head_type: str,
        model_stem: str,
        output_count: int,
        source: str = "discovered",
        head_release_date: str = "",
        embedder_release_date: str = "",
    ) -> RegisteredModel:
        """Insert or update one registered model and return its domain object.

        The model's stable identity is derived from ``path``.  User-state flags
        (``fully_configured``/``is_known``) are preserved across re-registration.
        """
        assert self._model_repo is not None, "ModelRepo not wired"
        timestamp = now_ms().value
        existing = self._model_repo.get_model_by_path(path)
        if existing is None:
            fully_configured = False
            is_known = False
            registered_at: int | None = timestamp
        else:
            fully_configured = bool(existing.get("fully_configured", False))
            is_known = bool(existing.get("is_known", False))
            registered_at = existing.get("registered_at", timestamp)
        payload = registered_model_insert_payload(
            path=path,
            model_id=existing.get("id") if existing is not None else None,
            backbone=backbone,
            head_type=head_type,
            model_stem=model_stem,
            output_count=output_count,
            source=source,
            head_release_date=head_release_date,
            embedder_release_date=embedder_release_date,
            fully_configured=fully_configured,
            is_known=is_known,
            registered_at=registered_at,
        )
        record = self._model_repo.upsert_model(payload)
        return registered_model_from_record(record)

    def mark_model_fully_configured(self, model_id: str, value: bool) -> None:
        """Set the ``fully_configured`` flag on one registered model.

        Silently no-ops when the model is absent (preserves prior behaviour).
        """
        assert self._model_repo is not None, "ModelRepo not wired"
        if self._model_repo.get_model(model_id) is None:
            return
        self._model_repo.update_model(model_id, {"fully_configured": int(value)})

    def mark_model_known(self, model_id: str, value: bool) -> None:
        """Set the ``is_known`` flag on one registered model.

        Silently no-ops when the model is absent (preserves prior behaviour).
        """
        assert self._model_repo is not None, "ModelRepo not wired"
        if self._model_repo.get_model(model_id) is None:
            return
        self._model_repo.update_model(model_id, {"is_known": int(value)})

    def remove_model(self, model_id: str) -> None:
        """Delete one registered model by id."""
        assert self._model_repo is not None, "ModelRepo not wired"
        self._model_repo.delete_model(model_id)

    def list_models(self) -> list[RegisteredModel]:
        """Return all registered models as domain objects."""
        assert self._model_repo is not None, "ModelRepo not wired"
        return [registered_model_from_record(r) for r in self._model_repo.list_models()]

    def model_output_index_map(self) -> Mapping[str, Mapping[int, str]]:
        """Return ``{model_path: {output_index: output_id}}`` across registered models."""
        result: dict[str, dict[int, str]] = {}
        for model in self.list_models():
            for output in self.list_model_outputs(model.id):
                if output.output_index is not None:
                    result.setdefault(model.path, {})[output.output_index] = output.output_id
        return result

    def count_models(self) -> int:
        """Return the total number of registered models."""
        assert self._model_repo is not None, "ModelRepo not wired"
        return self._model_repo.count_models()

    def get_model_output(self, output_id: str) -> ModelOutput | None:
        """Return one model output by stable output identity, or None.

        Maps the repository row to a domain :class:`ModelOutput` so callers never
        depend on storage row fields (integer PK, raw JSONB blob, timestamps).
        """
        assert self._output_repo is not None, "OutputRepo not wired"
        record = self._output_repo.get_output(output_id)
        return model_output_from_record(record) if record else None

    def list_model_outputs(self, model_id: str) -> list[ModelOutput]:
        """Return all model outputs linked to one model, ordered by index, as domain objects."""
        assert self._output_repo is not None, "OutputRepo not wired"
        return [model_output_from_record(record) for record in self._output_repo.list_model_outputs(model_id)]

    def get_calibration_state_view(self, model_id: str, head_name: str, label: str) -> CalibrationState | None:
        """Return a calibration state by its model, head, and label identity.

        The state is located by the stable model identity and its logical
        head/label calibration identity — never by a storage primary key.
        """
        assert self._calibration_repo is not None, "CalibrationRepo not wired"
        record = self._calibration_repo.get_state_by_identity(model_id, head_name, label)
        return calibration_state_from_record(record) if record else None

    def list_calibration_states(self) -> list[CalibrationState]:
        """Return calibration states as domain objects."""
        assert self._calibration_repo is not None, "CalibrationRepo not wired"
        return [calibration_state_from_record(r) for r in self._calibration_repo.list_states()]

    def list_calibration_history(self, model_id: str, head_name: str, label: str) -> list[CalibrationHistorySnapshot]:
        """Return calibration history snapshots for one model/head/label, newest first.

        Records are mapped through the persistence mapper into domain
        :class:`CalibrationHistorySnapshot` values so no row id, ``event``, or
        JSONB ``data`` envelope is ever surfaced to callers.
        """
        assert self._calibration_repo is not None, "CalibrationRepo not wired"
        return [
            calibration_history_from_record(record)
            for record in self._calibration_repo.list_calibration_history(model_id, head_name, label)
        ]

    def get_latest_calibration_history_snapshot(
        self,
        model_id: str,
        head_name: str,
        label: str,
    ) -> CalibrationHistorySnapshot | None:
        """Return the single newest calibration history snapshot for one identity, or None."""
        assert self._calibration_repo is not None, "CalibrationRepo not wired"
        record = self._calibration_repo.get_latest_calibration_history_snapshot(model_id, head_name, label)
        return calibration_history_from_record(record) if record else None

    def count_calibration_history(self, model_id: str, head_name: str, label: str) -> int:
        """Return the count of calibration history snapshots for one identity.

        Delegates to the repository's database-side count — no Python-side
        fetch-and-len.
        """
        assert self._calibration_repo is not None, "CalibrationRepo not wired"
        return self._calibration_repo.count_calibration_history(model_id, head_name, label)

    def embedding_stream_signature(self, backbone: str) -> tuple[int, int]:
        """Count and newest write time of *backbone*'s embedding streams; a cache key for indexes built from them."""
        assert self._embedding_stream_repo is not None, "EmbeddingStreamRepository not wired"
        return self._embedding_stream_repo.stream_signature(backbone)

    def get_embedding_stream(self, song: SongIdentity, backbone: str) -> EmbeddingStream | None:
        """The song's per-patch embedding stream for *backbone*, or ``None``."""
        assert self._embedding_stream_repo is not None, "EmbeddingStreamRepository not wired"
        return self._embedding_stream_repo.get_stream(song, backbone)

    def replace_song_inference_results(
        self,
        song: SongIdentity,
        backbone: str,
        *,
        vectors: Sequence[BackboneVectorWrite],
        output_streams: Sequence[OutputStreamWrite],
        embedding_stream: EmbeddingStream | None = None,
    ) -> None:
        """Atomically replace a song's output streams, a backbone's vectors and its embedding stream.

        Sole live aggregate intent for ML inference persistence. Delegates the
        whole replacement to :class:`MlInferenceRepo`, which owns the transaction.
        No facade-level transaction wrapper is used (AR-SDR-4).

        The facade is the typed boundary: *song* is a natural
        :class:`SongIdentity` (never an integer storage key), and *vectors* /
        *output_streams* are typed commands (:class:`BackboneVectorWrite` /
        :class:`OutputStreamWrite`). Raw vector dictionaries and integer song
        keys are rejected here with ``TypeError`` rather than laundered. Vector
        replacement is scoped to ``(song, backbone)`` so sequentially-persisted
        backbones preserve one another's vectors.

        Args:
            song: Song whose output streams are replaced and whose vectors
                (scoped to *backbone*) are replaced.
            backbone: Authoritative backbone identifier scoping vector
                deletion and insertion.
            vectors: Typed :class:`BackboneVectorWrite` commands to persist for
                *backbone*.
            output_streams: Typed :class:`OutputStreamWrite` commands describing
                the output streams to replace.
            embedding_stream: The backbone's per-patch embedding stream, stored
                in the same transaction (ADR-038: the stream is the source of truth).
        """
        if not isinstance(song, SongIdentity):
            raise TypeError(f"replace_song_inference_results song must be a SongIdentity, got {type(song).__name__}")
        for cmd in vectors:
            if not isinstance(cmd, BackboneVectorWrite):
                raise TypeError("replace_song_inference_results vectors must be BackboneVectorWrite commands")
        for stream in output_streams:
            if not isinstance(stream, OutputStreamWrite):
                raise TypeError("replace_song_inference_results output_streams must be OutputStreamWrite commands")
        assert self._ml_inference_repo is not None, "MlInferenceRepo not wired"
        self._ml_inference_repo.replace_song_inference_results(
            song=song,
            backbone=backbone,
            vectors=vectors,
            output_streams=output_streams,
            embedding_stream=embedding_stream,
        )

    def replace_song_analysis_results(
        self,
        song: SongIdentity,
        *,
        output_streams: Sequence[OutputStreamWrite],
        backbones: Sequence[BackboneInferenceWrite],
    ) -> None:
        """Atomically replace a song's output streams and each backbone's vectors and embedding stream.

        One transaction for a whole analysed song: what one
        :meth:`replace_song_inference_results` call per backbone stored, with the
        song's streams written once instead of once per backbone.
        """
        if not isinstance(song, SongIdentity):
            raise TypeError(f"replace_song_analysis_results song must be a SongIdentity, got {type(song).__name__}")
        for stream in output_streams:
            if not isinstance(stream, OutputStreamWrite):
                raise TypeError("replace_song_analysis_results output_streams must be OutputStreamWrite commands")
        for part in backbones:
            if not isinstance(part, BackboneInferenceWrite):
                raise TypeError("replace_song_analysis_results backbones must be BackboneInferenceWrite commands")
        assert self._ml_inference_repo is not None, "MlInferenceRepo not wired"
        self._ml_inference_repo.replace_song_analysis_results(song, output_streams=output_streams, backbones=backbones)

    def replace_song_backbone_vector(self, song: SongIdentity, backbone: str, vector: BackboneVectorWrite) -> None:
        """Replace one song's vector for *backbone*, leaving its output streams and other backbones alone."""
        if not isinstance(song, SongIdentity):
            raise TypeError(f"replace_song_backbone_vector song must be a SongIdentity, got {type(song).__name__}")
        if not isinstance(vector, BackboneVectorWrite):
            raise TypeError("replace_song_backbone_vector vector must be a BackboneVectorWrite command")
        assert self._ml_inference_repo is not None, "MlInferenceRepo not wired"
        self._ml_inference_repo.replace_song_backbone_vector(song, backbone, vector)

    def list_songs_missing_vector(self, backbone: str, model_tag: str, limit: int) -> list[SongToEmbed]:
        """Up to *limit* valid, analysed songs with no *backbone* vector made by model version *model_tag*."""
        assert self._vector_repo is not None, "VectorRepo not wired"
        return self._vector_repo.list_songs_missing_vector(backbone, model_tag, limit)

    def count_songs_missing_vector(self, backbone: str, model_tag: str) -> int:
        """How many valid, analysed songs have no *backbone* vector made by model version *model_tag*."""
        assert self._vector_repo is not None, "VectorRepo not wired"
        return self._vector_repo.count_songs_missing_vector(backbone, model_tag)

    def count_songs_missing_vector_among(self, backbone: str, model_tag: str, paths: Sequence[str]) -> int:
        """How many of the songs stored at *paths* still have no *backbone* vector made by *model_tag*."""
        assert self._vector_repo is not None, "VectorRepo not wired"
        return self._vector_repo.count_songs_missing_vector_among(backbone, model_tag, paths)

    def remove_vectors_of_other_models(self, backbone: str, model_tag: str) -> int:
        """Delete *backbone* vectors not made by model version *model_tag* (NULL counts as another); returns the count."""
        assert self._vector_repo is not None, "VectorRepo not wired"
        return self._vector_repo.delete_vectors_of_other_models(backbone, model_tag)

    def remove_song_vectors(self, collection_name: str, song_id: int) -> None:
        """Delete one song's vectors for the requested backbone."""
        assert self._vector_repo is not None, "VectorRepo not wired"
        self._vector_repo.delete_embeddings_for_song(song_id, collection_name)

    def remove_vectors_for_songs(self, collection_name: str, song_ids: list[int]) -> None:
        """Delete each song's vectors for the requested backbone.

        .. note::
           TODO: N+1 — loops ``delete_embeddings_for_song`` per song_id.
           VectorRepo has no batch-delete-by-song-ids method yet.  Add a
           single ``DELETE … WHERE song_id = ANY(…)`` to VectorRepo for
           production scaling.
        """
        assert self._vector_repo is not None, "VectorRepo not wired"
        for sid in song_ids:
            self._vector_repo.delete_embeddings_for_song(sid, collection_name)

    def replace_model_output(
        self,
        model_id: str,
        output_id: str,
        *,
        output_index: int | None = None,
        label: str | None = None,
        fully_labeled: bool = False,
    ) -> ModelOutput:
        """Store one model output vertex and return its domain representation.

        ``output_id`` is the stable output identity from the model registry.
        The caller supplies domain metadata only; the raw ``output_data`` JSONB
        blob, integer primary key, and timestamps stay inside persistence.
        """
        assert self._output_repo is not None, "OutputRepo not wired"
        record = self._output_repo.store_model_output(
            model_id=model_id,
            output_id=output_id,
            # output_data is a legacy JSONB column with no domain meaning; the
            # typed metadata lives in the dedicated output_index/label/fully_labeled columns.
            output_data={},
            output_index=output_index,
            label=label,
            fully_labeled=fully_labeled,
        )
        return model_output_from_record(record)

    def remove_model_outputs_for_model(self, model_id: str) -> list[str]:
        """Delete all model outputs for one model and return their stable output_ids."""
        assert self._output_repo is not None, "OutputRepo not wired"
        return self._output_repo.delete_outputs_for_model(model_id)

    def list_calibration_states_with_models(self) -> list[tuple[CalibrationState, RegisteredModel]]:
        """Return each calibration state paired with its owning registered model.

        Both the calibration state and its owning model are returned as domain
        values, keyed by the stable model identity.
        """
        assert self._calibration_repo is not None, "CalibrationRepo not wired"
        return [
            (
                calibration_state_from_joined_record(joined),
                registered_model_from_record(cast("ModelRecord", joined)),
            )
            for joined in self._calibration_repo.list_states_with_models()
        ]

    def replace_calibration_state(self, state: CalibrationState) -> CalibrationState:
        """Create or replace a calibration state using domain semantics."""
        assert self._calibration_repo is not None, "CalibrationRepo not wired"
        record = self._calibration_repo.set_state(state.model_id, state_data=calibration_state_payload(state))
        return calibration_state_from_record(record)

    def remove_calibration_history(
        self,
        model_id: str,
        head_name: str,
        label: str,
        keep_count: int,
    ) -> int:
        """Retain the newest ``keep_count`` snapshots for one identity and delete the rest.

        ``keep_count`` is the number of newest snapshots retained; ``keep_count=0``
        deletes all snapshots for the identity.  A negative ``keep_count`` raises
        ``ValueError`` (mirrors the repository's retention intent).  Returns the
        number of entries removed.
        """
        assert self._calibration_repo is not None, "CalibrationRepo not wired"
        return self._calibration_repo.remove_calibration_history(model_id, head_name, label, keep_count)

    # Legacy dependency gate (RETAINED — NOT the corrected read surface):
    # ``get_embedding_stats`` is kept as a dependency gate for the out-of-scope
    # maintenance/promotion callers (``vector_maintenance_svc``,
    # ``ml_vector_maintenance_comp``, ``ml_vector_idle_promotion_comp``).
    # Corrected callers use the typed ``embedding_counts`` intent above, which
    # returns a domain :class:`EmbeddingCounts` instead of this raw dict.
    def get_embedding_stats(self, backbone_id: str, library_id: int | None = None) -> dict[str, int]:
        """Return hot_count and cold_count for a backbone, optionally by library."""
        assert self._vector_repo is not None, "VectorRepo not wired"
        if library_id is None:
            return self._vector_repo.get_embedding_stats(backbone_id)
        return self._vector_repo.get_embedding_stats(backbone_id, library_id=library_id)

    def has_embedding_index(self) -> bool:
        """Return whether the backbone has an ANN index.

        The partial HNSW index is created once by the schema migration and
        maintained automatically by PostgreSQL — it covers all cold-tier
        rows and is updated on VACUUM.  There is no per-backbone index
        creation or teardown, so this always returns ``True``.
        """
        return True

    def index_backbone_embeddings(self, backbone_id: str) -> int:
        """Drain hot embeddings to cold tier for a backbone.

        PostgreSQL manages the HNSW index automatically.
        Returns the number of rows drained.
        """
        assert self._vector_repo is not None, "VectorRepo not wired"
        return self._vector_repo.drain_hot_to_cold(backbone_id)

    # ------------------------------------------------------------------
    # Vector index management methods (consumer facade)
    # ------------------------------------------------------------------

    def has_vector_index(self, backbone_id: str) -> bool:
        """Whether the backbone's cold-tier HNSW index exists."""
        assert self._vector_repo is not None, "VectorRepo not wired"
        return self._vector_repo.has_cold_hnsw_index(backbone_id)

    def rebuild_vector_index(self, backbone_id: str) -> None:
        """Rebuild (or create) the backbone's cold-tier HNSW index."""
        assert self._vector_repo is not None, "VectorRepo not wired"
        self._vector_repo.rebuild_cold_hnsw_index(backbone_id)
        logger.info("Rebuilt cold HNSW index for backbone %s", backbone_id)

    def backfill_genres(self, backbone_id: str) -> int:
        """Backfill missing genres on cold embeddings for a backbone.

        Returns:
            Number of embedding rows updated with genre data.

        """
        assert self._vector_repo is not None, "VectorRepo not wired"
        count = self._vector_repo.backfill_genres(backbone_id)
        if count > 0:
            logger.info(
                "backfill_genres: updated %d embeddings for backbone '%s'.",
                count,
                backbone_id,
            )
        return count
