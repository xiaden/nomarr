"""Unit tests for extracted private helpers in discovery_worker."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, call, patch

import pytest

from nomarr.helpers.constants.file_states import (
    STATE_CALIBRATED,
    STATE_ERRORED,
    STATE_NOT_CALIBRATED,
    STATE_NOT_ERRORED,
    STATE_NOT_PROCESSED,
    STATE_PROCESSED,
    STATE_VECTORS_EXTRACTED,
)
from nomarr.helpers.dataclasses.ml_output_stream_dataclass import OutputStreamWrite
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.vector_dataclass import BackboneInferenceWrite, BackboneVectorWrite
from nomarr.helpers.dto.processing_dto import (
    DeferredBackboneVectorWrite,
    DeferredFileWrites,
    DeferredOutputStreamWrite,
)

pytestmark = [pytest.mark.unit, pytest.mark.mocked]

_MODULE = "nomarr.services.workers.discovery_worker"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_worker_self(worker_id: str = "worker:tag:0") -> MagicMock:
    """Build a minimal mock that satisfies DiscoveryWorker private-method self."""
    mock_self = MagicMock()
    mock_self.worker_id = worker_id
    mock_self._stop_event = MagicMock()
    mock_self._stop_event.is_set.return_value = False
    return mock_self


def _song(normalized_path: str = "song.flac") -> SongIdentity:
    """Semantic identity the worker resolves a claimed handle to before ML writes."""
    return SongIdentity(
        library=LibraryIdentity(library_uuid="2621ebfb-71ff-5168-a812-5342ca310e8c", name="music", root_path="/music"),
        normalized_path=normalized_path,
    )


def _vector_command(*, vector=(0.25, 0.25), suite="suite-hash", num_segments=3) -> BackboneVectorWrite:
    """Typed backbone write command used to build deferred payloads."""
    return BackboneVectorWrite(
        vector=tuple(vector),
        model_suite_hash=suite,
        num_segments=num_segments,
    )


class TestDatabaseUrlValidation:
    """Invalid inherited configuration must not reach SQLAlchemy engine setup."""

    @pytest.mark.spec("20261221-073411-a-worker-accepts-only-a-postgresql-url-with-a-database-name")
    @pytest.mark.parametrize("database_url", ["", "sqlite:///worker.db", "postgresql://user@host"])
    def test_rejects_invalid_database_url(self, database_url: str):
        from nomarr.services.workers.discovery_worker import _validate_database_url

        with pytest.raises(ValueError):
            _validate_database_url(database_url)

    @pytest.mark.spec("20261221-073411-a-worker-accepts-only-a-postgresql-url-with-a-database-name")
    def test_rejects_malformed_database_url(self):
        from sqlalchemy.exc import ArgumentError

        from nomarr.services.workers.discovery_worker import _validate_database_url

        with pytest.raises(ArgumentError):
            _validate_database_url("not-a-url")

    @pytest.mark.spec("20261221-073411-a-worker-accepts-only-a-postgresql-url-with-a-database-name")
    def test_accepts_postgresql_url_with_database_name(self):
        from nomarr.services.workers.discovery_worker import _validate_database_url

        _validate_database_url("postgresql+psycopg2://user:password@host:5432/nomarr")


# ---------------------------------------------------------------------------
# _evict_idle_cache
# ---------------------------------------------------------------------------


class TestEvictIdleCache:
    """Tests for DiscoveryWorker._evict_idle_cache."""

    def _call(self, mock_self: MagicMock, onnx_cache, last_work_time, cache_warmed):
        from nomarr.services.workers.discovery_worker import DiscoveryWorker

        return DiscoveryWorker._evict_idle_cache(mock_self, onnx_cache, last_work_time, cache_warmed)

    @pytest.mark.spec("20261221-073411-a-worker-idle-for-more-than-40-seconds-drops-its-onnx-cache")
    @pytest.mark.unit
    @patch(f"{_MODULE}.internal_s")
    def test_returns_cache_unchanged_when_not_idle_long_enough(self, mock_time):
        """When idle duration <= CACHE_IDLE_TIMEOUT_S (40), cache is kept."""
        from nomarr.helpers.time_helper import InternalSeconds

        mock_time.return_value = InternalSeconds(100)
        mock_self = _make_worker_self()
        mock_cache = MagicMock()

        # diff = 100 - 80 = 20, which is <= 40
        result = self._call(mock_self, mock_cache, 80.0, True)

        assert result == (mock_cache, True)

    @pytest.mark.spec("20261221-073411-a-worker-idle-for-more-than-40-seconds-drops-its-onnx-cache")
    @pytest.mark.unit
    @patch(f"{_MODULE}._malloc_trim")
    @patch(f"{_MODULE}.internal_s")
    def test_evicts_cache_when_idle_timeout_exceeded(self, mock_time, mock_trim):
        """When idle duration > CACHE_IDLE_TIMEOUT_S, cache is cleared."""
        from nomarr.helpers.time_helper import InternalSeconds

        mock_time.return_value = InternalSeconds(100)
        mock_self = _make_worker_self()
        mock_cache = MagicMock()

        # diff = 100 - 50 = 50 > 40  → evict
        result = self._call(mock_self, mock_cache, 50.0, True)

        assert result == (None, False)
        assert mock_cache.warm is False
        mock_trim.assert_called_once()


# ---------------------------------------------------------------------------
# _handle_process_error
# ---------------------------------------------------------------------------


class TestHandleProcessError:
    """Tests for DiscoveryWorker._handle_process_error."""

    _PATCH_RELEASE = "nomarr.components.workers.worker_discovery_comp.release_claim"

    def _call(self, mock_self, db, song, error, consecutive_errors):
        from nomarr.services.workers.discovery_worker import DiscoveryWorker

        return DiscoveryWorker._handle_process_error(mock_self, db, song, error, consecutive_errors)

    @pytest.mark.spec("20261221-061019-use-durable-claims-and-bounded-recovery-for-background-workers")
    @pytest.mark.unit
    @patch("nomarr.components.library.library_song_state_comp.transition_song_state")
    @patch(_PATCH_RELEASE)
    def test_sets_file_state_errored(self, mock_release, mock_transition_file_state):
        """Should mark the file as errored in the database."""
        mock_self = _make_worker_self()
        mock_db = MagicMock()

        self._call(mock_self, mock_db, _song(), ValueError("bad"), 0)

        mock_transition_file_state.assert_called_once_with(
            mock_db,
            [_song()],
            STATE_NOT_ERRORED,
            STATE_ERRORED,
        )

    @pytest.mark.spec("20261221-061019-use-durable-claims-and-bounded-recovery-for-background-workers")
    @pytest.mark.unit
    @patch(_PATCH_RELEASE)
    def test_releases_claim_on_error(self, mock_release):
        """Should release the file claim regardless of error type."""
        mock_self = _make_worker_self()
        mock_db = MagicMock()

        self._call(mock_self, mock_db, _song(), RuntimeError("x"), 0)

        mock_release.assert_called_once_with(mock_db, _song(), "worker:tag:0")

    @pytest.mark.spec("20261221-061019-use-durable-claims-and-bounded-recovery-for-background-workers")
    @pytest.mark.unit
    @patch(
        "nomarr.components.library.library_song_state_comp.transition_song_state",
        side_effect=RuntimeError("db down"),
    )
    @patch(_PATCH_RELEASE)
    def test_releases_claim_even_when_set_errored_fails(self, mock_release, mock_transition_file_state):
        """Claim must be released even if state transition helper raises."""
        mock_self = _make_worker_self()
        mock_db = MagicMock()

        self._call(mock_self, mock_db, _song(), RuntimeError("x"), 0)

        mock_transition_file_state.assert_called_once_with(
            mock_db,
            [_song()],
            STATE_NOT_ERRORED,
            STATE_ERRORED,
        )
        mock_release.assert_called_once_with(mock_db, _song(), "worker:tag:0")


# ---------------------------------------------------------------------------
# _check_resource_headroom
# ---------------------------------------------------------------------------


class TestCheckResourceHeadroom:
    """Tests for DiscoveryWorker._check_resource_headroom."""

    _PATCH_CHECK = "nomarr.components.platform.resource_monitor_comp.check_resource_headroom"
    _PATCH_RELEASE = "nomarr.components.workers.worker_discovery_comp.release_claim"

    def _call(self, mock_self, db, song, rm_config):
        from nomarr.services.workers.discovery_worker import DiscoveryWorker

        return DiscoveryWorker._check_resource_headroom(mock_self, db, song, rm_config)

    @pytest.mark.spec("20261221-073411-a-worker-whose-vram-and-ram-headroom-checks-both-fail-releases-its-claim")
    @pytest.mark.unit
    @patch(f"{_MODULE}.internal_s")
    @patch(_PATCH_RELEASE)
    @patch(_PATCH_CHECK)
    def test_releases_claim_and_enters_recovery_when_vram_and_ram_exhausted(
        self, mock_check_headroom, mock_release_claim, mock_internal_s
    ):
        mock_self = _make_worker_self()
        mock_db = MagicMock()
        mock_rm = MagicMock()
        mock_rm.enabled = True
        mock_rm.vram_budget_mb = 8192
        mock_rm.ram_budget_mb = 16384
        mock_rm.ram_detection_mode = "rss"
        mock_check_headroom.return_value = MagicMock(
            vram_ok=False,
            ram_ok=False,
            vram_used_mb=9000,
            ram_used_mb=17000,
        )
        mock_internal_s.return_value = MagicMock(value=100.0)

        result = self._call(mock_self, mock_db, _song(), mock_rm)

        assert result == 130.0
        assert mock_self._current_status == "recovering"
        mock_check_headroom.assert_called_once_with(
            vram_budget_mb=8192,
            ram_budget_mb=16384,
            vram_estimate_mb=8192,
            ram_estimate_mb=2048,
            ram_detection_mode="rss",
        )
        mock_release_claim.assert_called_once_with(mock_db, _song(), "worker:tag:0")

    @pytest.mark.spec("20261221-073411-a-worker-whose-vram-and-ram-headroom-checks-both-fail-releases-its-claim")
    @pytest.mark.unit
    @patch(_PATCH_RELEASE)
    @patch(_PATCH_CHECK)
    def test_returns_none_without_releasing_claim_when_only_vram_under_pressure(
        self, mock_check_headroom, mock_release_claim
    ):
        mock_self = _make_worker_self()
        mock_db = MagicMock()
        mock_rm = MagicMock()
        mock_rm.enabled = True
        mock_rm.vram_budget_mb = 8192
        mock_rm.ram_budget_mb = 16384
        mock_rm.ram_detection_mode = "rss"
        mock_check_headroom.return_value = MagicMock(
            vram_ok=False,
            ram_ok=True,
            vram_used_mb=9000,
            ram_used_mb=12000,
        )

        result = self._call(mock_self, mock_db, _song(), mock_rm)

        assert result is None
        mock_release_claim.assert_not_called()


# ---------------------------------------------------------------------------
# _process_claimed_file
# ---------------------------------------------------------------------------


class TestProcessClaimedFile:
    """Tests for DiscoveryWorker._process_claimed_file.

    The worker addresses the claimed song by its semantic ``SongIdentity``
    locator end-to-end: it loads the located song via ``db.library.get_song``,
    passes that same identity to the workflow as ``song=``, and uses the locator
    for the claim/state lifecycle. No integer handle or resolver is involved.
    """

    _PATCH_RELEASE = "nomarr.components.workers.worker_discovery_comp.release_claim"
    _PATCH_PROCESS = "nomarr.workflows.processing.process_file_wf.process_file_workflow"
    _PATCH_TRANSITION = "nomarr.components.library.library_song_state_comp.transition_song_state"
    _PATCH_UPDATE_TAGGED = f"{_MODULE}.update_last_tagged_at"
    _PATCH_GETSIZE = f"{_MODULE}.os.path.getsize"
    _PATCH_MALLOC_TRIM = f"{_MODULE}._malloc_trim"

    def _call(self, mock_self, db, song, config, onnx_cache, pending_write, write_executor):
        from nomarr.services.workers.discovery_worker import DiscoveryWorker

        return DiscoveryWorker._process_claimed_file(
            mock_self, db, song, config, onnx_cache, pending_write, write_executor
        )

    def _deferred_writes(self) -> DeferredFileWrites:
        return DeferredFileWrites(
            song=_song(),
            path="D:/music/song.mp3",
            db_tags={"nom:genre": ["rock"]},
            namespace="nom",
            tagger_version="v-test",
            chromaprint="fp",
            raw_output_streams=[DeferredOutputStreamWrite(output_id="out-0", values=[0.1, 0.9], output_index=0)],
            backbone_vectors=[DeferredBackboneVectorWrite(backbone="bb1", vectors=[_vector_command()])],
        )

    def _located_song(self) -> SimpleNamespace:
        return SimpleNamespace(path="D:/music/song.mp3")

    @pytest.mark.spec("20261221-061019-use-durable-claims-and-bounded-recovery-for-background-workers")
    @pytest.mark.unit
    @patch(_PATCH_RELEASE)
    @patch(_PATCH_PROCESS)
    @patch(_PATCH_TRANSITION)
    def test_missing_locator_releases_claim_without_workflow(
        self, mock_transition_file_state, mock_process_file_workflow, mock_release_claim
    ):
        """A locator with no persisted song is the negative path: no ML write and
        no state transition, just the locator-addressed claim release."""
        mock_self = _make_worker_self()
        mock_db = MagicMock()
        mock_db.library.get_song.return_value = None
        pending_write = MagicMock()

        result = self._call(
            mock_self,
            mock_db,
            _song(),
            MagicMock(),
            MagicMock(),
            pending_write,
            MagicMock(),
        )

        assert result == (pending_write, False)
        mock_process_file_workflow.assert_not_called()
        mock_transition_file_state.assert_not_called()
        mock_release_claim.assert_called_once_with(mock_db, _song(), "worker:tag:0")

    @pytest.mark.spec("20261221-061056-represent-independent-file-processing-dimensions-as-persisted-state-axes")
    @pytest.mark.spec("20261221-061019-use-durable-claims-and-bounded-recovery-for-background-workers")
    @pytest.mark.unit
    @patch(_PATCH_TRANSITION)
    @patch(_PATCH_UPDATE_TAGGED)
    @patch(_PATCH_RELEASE)
    @patch(_PATCH_MALLOC_TRIM)
    @patch(_PATCH_GETSIZE)
    @patch(_PATCH_PROCESS)
    def test_sets_tagged_and_releases_claim_when_all_heads_skipped(
        self,
        mock_process_file_workflow,
        mock_getsize,
        mock_malloc_trim,
        mock_release_claim,
        mock_update_tagged,
        mock_transition_file_state,
    ):
        mock_self = _make_worker_self()
        mock_db = MagicMock()
        mock_db.library.get_song.return_value = self._located_song()
        mock_getsize.return_value = 1234
        pending_write = MagicMock()
        mock_process_file_workflow.return_value = MagicMock(
            heads_processed=0,
            tags_written=0,
            deferred_writes=None,
        )

        result = self._call(
            mock_self,
            mock_db,
            _song(),
            MagicMock(),
            MagicMock(),
            pending_write,
            MagicMock(),
        )

        assert result == (None, True)
        pending_write.result.assert_called_once_with()
        mock_process_file_workflow.assert_called_once()
        assert mock_process_file_workflow.call_args.kwargs["song"] == _song()
        mock_transition_file_state.assert_called_once_with(
            mock_db,
            [_song()],
            STATE_NOT_PROCESSED,
            STATE_PROCESSED,
        )
        mock_release_claim.assert_called_once_with(mock_db, _song(), "worker:tag:0")
        mock_malloc_trim.assert_called_once_with()

    @pytest.mark.spec("20261221-061019-canonical-filesystem-facts-separate-path-resolution-i-o-outcomes-and-abs")
    @pytest.mark.unit
    def test_real_workflow_not_found_preserves_song_row(self):
        """The real worker and workflow preserve a row on a not-found result."""
        from pathlib import Path

        from nomarr.helpers.dto.path_dto import LibraryPath
        from nomarr.services.workers.discovery_worker import DiscoveryWorker

        mock_self = _make_worker_self()
        mock_db = MagicMock()
        mock_db.library.get_song.return_value = self._located_song()
        missing_path = LibraryPath(
            relative="song.flac",
            absolute=Path("/music/song.flac"),
            library_id="music",
            status="not_found",
            reason="file missing on disk",
        )
        config = SimpleNamespace()
        with patch("nomarr.workflows.processing.process_file_wf.build_library_path_from_db", return_value=missing_path):
            returned = DiscoveryWorker._process_claimed_file(
                mock_self, mock_db, _song(), config, MagicMock(), None, MagicMock()
            )

        assert returned[1] is True
        assert returned[0] is None
        mock_db.library.remove_song_by_path.assert_not_called()

    @pytest.mark.spec("20261221-061019-use-durable-claims-and-bounded-recovery-for-background-workers")
    @pytest.mark.unit
    @patch(_PATCH_RELEASE)
    @patch(_PATCH_MALLOC_TRIM)
    @patch(_PATCH_GETSIZE)
    @patch(_PATCH_PROCESS)
    def test_releases_decoder_crash_for_retry(
        self, mock_process_file_workflow, mock_getsize, mock_malloc_trim, mock_release_claim
    ):
        mock_self = _make_worker_self()
        mock_db = MagicMock()
        mock_db.library.get_song.return_value = self._located_song()
        mock_getsize.return_value = 1234
        mock_process_file_workflow.return_value = MagicMock(
            heads_processed=0,
            tags_written=0,
            head_results={"_crash": {"status": "crash", "reason": "decoder unavailable"}},
            deferred_writes=None,
        )

        result = self._call(
            mock_self,
            mock_db,
            _song(),
            MagicMock(),
            MagicMock(),
            None,
            MagicMock(),
        )

        assert result == (None, False)
        mock_release_claim.assert_called_once_with(mock_db, _song(), "worker:tag:0")
        mock_malloc_trim.assert_called_once_with()

    @pytest.mark.spec("20261221-061019-use-durable-claims-and-bounded-recovery-for-background-workers")
    @pytest.mark.unit
    @patch(_PATCH_RELEASE)
    @patch(_PATCH_MALLOC_TRIM)
    @patch(_PATCH_GETSIZE)
    @patch(_PATCH_PROCESS)
    def test_releases_claim_and_returns_pending_write_when_no_deferred_writes(
        self, mock_process_file_workflow, mock_getsize, mock_malloc_trim, mock_release_claim
    ):
        mock_self = _make_worker_self()
        mock_db = MagicMock()
        mock_db.library.get_song.return_value = self._located_song()
        mock_getsize.return_value = 9876
        mock_process_file_workflow.return_value = MagicMock(
            heads_processed=1,
            tags_written=2,
            deferred_writes=None,
        )

        result = self._call(
            mock_self,
            mock_db,
            _song(),
            MagicMock(),
            MagicMock(),
            None,
            MagicMock(),
        )

        assert result == (None, True)
        mock_release_claim.assert_called_once_with(mock_db, _song(), "worker:tag:0")
        mock_malloc_trim.assert_called_once_with()


class TestExecuteDeferredWrites:
    """Focused tests for ``_execute_deferred_writes`` routing typed commands
    through the semantic aggregate.

    The deferred payload carries ``song: SongIdentity`` plus typed
    ``BackboneVectorWrite``/``OutputStreamWrite`` commands. The worker addresses
    the ML aggregate and every lifecycle intent (tags / chromaprint / state /
    claim release) by the same semantic locator — no integer claim handle or
    storage key crosses this boundary.
    """

    _PATCH_PARSE = "nomarr.components.tagging.tag_parsing_comp.parse_tag_values"
    _PATCH_SAVE_TAGS = "nomarr.components.library.song_sync_comp.save_song_tags"
    _PATCH_CHROMAPRINT = "nomarr.components.library.library_song_mutation_comp.set_chromaprint"
    _PATCH_TRANSITION = "nomarr.components.library.library_song_state_comp.transition_song_state"
    _PATCH_RELEASE = "nomarr.components.workers.worker_discovery_comp.release_claim"
    _PATCH_UPDATE_TAGGED = f"{_MODULE}.update_last_tagged_at"

    def _call(self, db, writes, *, chromaprint_side_effect=None, transition_side_effect=None):
        """Invoke ``_execute_deferred_writes`` with component deps mocked."""
        from nomarr.services.workers.discovery_worker import _execute_deferred_writes

        with (
            patch(self._PATCH_PARSE, return_value={}),
            patch(self._PATCH_SAVE_TAGS),
            patch(self._PATCH_CHROMAPRINT, side_effect=chromaprint_side_effect),
            patch(self._PATCH_TRANSITION, side_effect=transition_side_effect) as mock_transition,
            patch(self._PATCH_RELEASE) as mock_release,
            patch(self._PATCH_UPDATE_TAGGED),
        ):
            _execute_deferred_writes(db, writes, "worker:tag:0")
        return mock_transition, mock_release

    @pytest.mark.spec("20261221-073411-a-song-s-inference-results-are-durable-before-it-is-marked-processed")
    def test_full_stage_relative_order_tag_scalar_ml_state(self) -> None:
        """The deferred executor runs the tag -> chromaprint scalar -> ML aggregate
        (every backbone in one write) -> PROCESSED/state -> update_last_tagged_at ->
        VECTORS_EXTRACTED stages in exactly that relative order.

        Each stage is instrumented to append a marker to one shared list, so the
        assertion is call-ordering based (no sleeps or timing)."""
        from nomarr.services.workers.discovery_worker import _execute_deferred_writes

        db = MagicMock()
        writes = self._writes(with_vectors=True, with_streams=True)
        order: list[str] = []

        def _record_save_tags(_db, _song, _tags):
            order.append("tags")

        def _record_chromaprint(_db, _song, _chromaprint):
            order.append("chromaprint")

        def _record_aggregate(song, *, output_streams, backbones):
            order.append("ml:" + "+".join(part.backbone for part in backbones))

        def _record_transition(_db, _songs, _from_state, to_state):
            order.append(f"state:{to_state}")

        def _record_update_tagged(_db, _song):
            order.append("update_last_tagged_at")

        db.ml.replace_song_analysis_results.side_effect = _record_aggregate
        with (
            patch(self._PATCH_PARSE, return_value={"genre": ["rock"]}),
            patch(self._PATCH_SAVE_TAGS, side_effect=_record_save_tags),
            patch(self._PATCH_CHROMAPRINT, side_effect=_record_chromaprint),
            patch(self._PATCH_TRANSITION, side_effect=_record_transition),
            patch(self._PATCH_RELEASE),
            patch(self._PATCH_UPDATE_TAGGED, side_effect=_record_update_tagged),
        ):
            _execute_deferred_writes(db, writes, "worker:tag:0")

        assert order == [
            "tags",
            "chromaprint",
            "ml:bb1",
            f"state:{STATE_NOT_CALIBRATED}",
            f"state:{STATE_PROCESSED}",
            "update_last_tagged_at",
            f"state:{STATE_VECTORS_EXTRACTED}",
        ]

    @pytest.mark.spec("20261221-073411-a-song-s-inference-results-are-durable-before-it-is-marked-processed")
    @pytest.mark.parametrize("with_outputs", [True, False])
    def test_new_outputs_send_the_song_back_to_calibration(self, with_outputs: bool) -> None:
        """A re-analysed song that stays calibrated is skipped by apply, and keeps tags decided from its
        replaced outputs.

        Saving a song's model outputs moves it calibrated -> not_calibrated so apply decides
        its moods and shares again; a write that saves no outputs leaves calibration alone.
        """
        writes = self._writes(with_vectors=with_outputs, with_streams=with_outputs)
        mock_transition, _ = self._call(MagicMock(), writes)
        moves = [(c.args[2], c.args[3]) for c in mock_transition.call_args_list]
        assert ((STATE_CALIBRATED, STATE_NOT_CALIBRATED) in moves) is with_outputs

    def _writes(self, *, with_vectors: bool = True, with_streams: bool = True) -> DeferredFileWrites:
        return DeferredFileWrites(
            song=_song(),
            path="/music/a.flac",
            db_tags={"nom:genre": ["rock"]},
            namespace="nom",
            tagger_version="v-test",
            chromaprint="fp",
            raw_output_streams=(
                [DeferredOutputStreamWrite(output_id="out-0", values=[0.1, 0.9], output_index=0)]
                if with_streams
                else []
            ),
            backbone_vectors=(
                [DeferredBackboneVectorWrite(backbone="bb1", vectors=[_vector_command()])] if with_vectors else []
            ),
        )

    @staticmethod
    def _part(backbone: str = "bb1", *, suite: str = "suite-hash", stream=None) -> BackboneInferenceWrite:
        return BackboneInferenceWrite(
            backbone=backbone, vectors=(_vector_command(suite=suite),), embedding_stream=stream
        )

    @pytest.mark.spec("20261221-061019-ml-inference-persistence-atomically-replaces-canonical-output-streams-an")
    @pytest.mark.spec("20261221-061057-ml-persistence-uses-canonical-output-and-embedding-stream-intents")
    def test_routes_typed_vectors_and_streams_through_one_aggregate_call(self) -> None:
        """One call carries the song's streams and every backbone's results."""
        db = MagicMock()
        writes = self._writes()
        _, mock_release = self._call(db, writes)

        db.ml.replace_song_analysis_results.assert_called_once_with(
            _song(),
            output_streams=[OutputStreamWrite(output_id="out-0", values=[0.1, 0.9], output_index=0)],
            backbones=[self._part()],
        )
        db.ml.replace_song_inference_results.assert_not_called()
        mock_release.assert_called_once_with(db, _song(), "worker:tag:0")

    @pytest.mark.spec("20261221-061057-ml-persistence-uses-canonical-output-and-embedding-stream-intents")
    @pytest.mark.spec("20261221-061019-song-application-references-use-mutable-library-scoped-locators-not-gene")
    def test_no_integer_song_key_or_raw_storage_dict_reaches_ml_facade(self) -> None:
        db = MagicMock()
        writes = self._writes()
        self._call(db, writes)

        call = db.ml.replace_song_analysis_results.call_args
        assert call.args == (_song(),)
        assert isinstance(call.args[0], SongIdentity)
        assert "song_id" not in call.kwargs
        assert "file_id" not in call.kwargs
        assert all(isinstance(part, BackboneInferenceWrite) for part in call.kwargs["backbones"])
        assert all(isinstance(v, BackboneVectorWrite) for part in call.kwargs["backbones"] for v in part.vectors)
        assert all(isinstance(s, OutputStreamWrite) for s in call.kwargs["output_streams"])

    @pytest.mark.spec("20261221-061019-ml-inference-persistence-atomically-replaces-canonical-output-streams-an")
    def test_streams_without_backbones_are_still_written(self) -> None:
        db = MagicMock()
        writes = self._writes(with_vectors=False)
        _, mock_release = self._call(db, writes)

        db.ml.replace_song_analysis_results.assert_called_once_with(
            _song(),
            output_streams=[OutputStreamWrite(output_id="out-0", values=[0.1, 0.9], output_index=0)],
            backbones=[],
        )
        mock_release.assert_called_once_with(db, _song(), "worker:tag:0")

    @pytest.mark.spec("20261221-061019-ml-inference-persistence-atomically-replaces-canonical-output-streams-an")
    @pytest.mark.spec("20261221-061057-ml-persistence-uses-canonical-output-and-embedding-stream-intents")
    def test_every_backbone_goes_in_the_same_write(self) -> None:
        """Backbones never erase each other: all of a song's backbones are replaced
        together, with the song's streams once."""
        db = MagicMock()
        writes = DeferredFileWrites(
            song=_song(),
            path="/music/a.flac",
            db_tags={},
            namespace="nom",
            tagger_version="v-test",
            chromaprint=None,
            raw_output_streams=[DeferredOutputStreamWrite(output_id="out-0", values=[0.1, 0.9], output_index=0)],
            backbone_vectors=[
                DeferredBackboneVectorWrite(backbone="bb1", vectors=[_vector_command(suite="h1")]),
                DeferredBackboneVectorWrite(backbone="openl3", vectors=[_vector_command(suite="h2")]),
            ],
        )
        _, mock_release = self._call(db, writes)

        db.ml.replace_song_analysis_results.assert_called_once()
        call = db.ml.replace_song_analysis_results.call_args
        assert call.kwargs["backbones"] == [self._part("bb1", suite="h1"), self._part("openl3", suite="h2")]
        assert call.kwargs["output_streams"] == [
            OutputStreamWrite(output_id="out-0", values=[0.1, 0.9], output_index=0)
        ]
        mock_release.assert_called_once_with(db, _song(), "worker:tag:0")

    @pytest.mark.spec("20261221-061019-ml-inference-persistence-atomically-replaces-canonical-output-streams-an")
    def test_each_backbones_embedding_stream_is_saved_with_its_results(self) -> None:
        """Each backbone's per-patch stream goes into the song's atomic inference write (ADR-038)."""
        from nomarr.helpers.dataclasses.ml_embedding_stream_dataclass import EmbeddingStream

        def stream(backbone: str) -> EmbeddingStream:
            return EmbeddingStream(backbone, 1, 1, 2.0, 1.5, embeddings=b"\x00\x3c", loudness_db=b"\x00\xd4")

        db = MagicMock()
        writes = DeferredFileWrites(
            song=_song(),
            path="/music/a.flac",
            db_tags={},
            namespace="nom",
            tagger_version="v-test",
            chromaprint=None,
            raw_output_streams=[],
            backbone_vectors=[
                DeferredBackboneVectorWrite(backbone="effnet", vectors=[], embedding_stream=stream("effnet")),
                DeferredBackboneVectorWrite(backbone="musicnn", vectors=[], embedding_stream=stream("musicnn")),
            ],
        )
        self._call(db, writes)

        parts = db.ml.replace_song_analysis_results.call_args.kwargs["backbones"]
        assert {part.backbone: part.embedding_stream for part in parts} == {
            "effnet": stream("effnet"),
            "musicnn": stream("musicnn"),
        }

    @pytest.mark.spec("20261221-061019-ml-inference-persistence-atomically-replaces-canonical-output-streams-an")
    def test_backbones_without_streams_replaces_streams_with_none(self) -> None:
        """Backbones present with no streams: output_streams=[] replaces the song's
        streams with none, per the aggregate replace contract."""
        db = MagicMock()
        writes = self._writes(with_vectors=True, with_streams=False)
        _, mock_release = self._call(db, writes)

        db.ml.replace_song_analysis_results.assert_called_once_with(
            _song(), output_streams=[], backbones=[self._part()]
        )
        mock_release.assert_called_once_with(db, _song(), "worker:tag:0")

    @pytest.mark.spec("20261221-061019-use-durable-claims-and-bounded-recovery-for-background-workers")
    def test_chromaprint_failure_sets_errored_and_releases_claim(self) -> None:
        db = MagicMock()
        writes = self._writes()
        mock_transition, mock_release = self._call(db, writes, chromaprint_side_effect=RuntimeError("chromaprint down"))

        mock_transition.assert_called_once_with(db, [_song()], STATE_NOT_ERRORED, STATE_ERRORED)
        mock_release.assert_called_once_with(db, _song(), "worker:tag:0")

    @pytest.mark.spec("20261221-061019-use-durable-claims-and-bounded-recovery-for-background-workers")
    def test_state_failure_sets_errored_and_releases_claim(self) -> None:
        db = MagicMock()
        writes = self._writes()
        mock_transition, mock_release = self._call(
            db, writes, transition_side_effect=[None, RuntimeError("state down"), None]
        )

        # The first transition sends the song back to calibration; the second fails.
        assert mock_transition.call_args_list[1].args == (db, [_song()], STATE_NOT_PROCESSED, STATE_PROCESSED)
        mock_transition.assert_any_call(db, [_song()], STATE_NOT_ERRORED, STATE_ERRORED)
        mock_release.assert_called_once_with(db, _song(), "worker:tag:0")

    @pytest.mark.spec("20261221-061019-use-durable-claims-and-bounded-recovery-for-background-workers")
    def test_aggregate_failure_sets_errored_and_releases_claim(self) -> None:
        db = MagicMock()
        db.ml.replace_song_analysis_results.side_effect = RuntimeError("db down")
        writes = self._writes()
        mock_transition, mock_release = self._call(db, writes)

        mock_transition.assert_any_call(db, [_song()], STATE_NOT_ERRORED, STATE_ERRORED)
        mock_release.assert_called_once_with(db, _song(), "worker:tag:0")

    @pytest.mark.spec("20261221-061019-ml-inference-persistence-atomically-replaces-canonical-output-streams-an")
    @pytest.mark.spec("20261221-061019-use-durable-claims-and-bounded-recovery-for-background-workers")
    def test_a_failed_analysis_write_leaves_no_backbone_half_written(self) -> None:
        """Every backbone is written in one transaction, so a failure stores no
        backbone at all (before, the earlier backbone's separate write stayed
        committed). The processed transitions never run; the song is marked errored
        (retry-eligible) and the claim is released."""
        db = MagicMock()
        db.ml.replace_song_analysis_results.side_effect = RuntimeError("injected failure")
        writes = DeferredFileWrites(
            song=_song(),
            path="/music/a.flac",
            db_tags={},
            namespace="nom",
            tagger_version="v-test",
            chromaprint=None,
            raw_output_streams=[DeferredOutputStreamWrite(output_id="out-0", values=[0.1, 0.9], output_index=0)],
            backbone_vectors=[
                DeferredBackboneVectorWrite(backbone="bb1", vectors=[_vector_command(suite="h1")]),
                DeferredBackboneVectorWrite(backbone="openl3", vectors=[_vector_command(suite="h2")]),
            ],
        )
        mock_transition, mock_release = self._call(db, writes)

        db.ml.replace_song_analysis_results.assert_called_once()  # one atomic write, not one per backbone
        db.ml.replace_song_inference_results.assert_not_called()
        mock_transition.assert_any_call(db, [_song()], STATE_NOT_ERRORED, STATE_ERRORED)
        assert STATE_PROCESSED not in [a.args[-1] for a in mock_transition.call_args_list]
        mock_release.assert_called_once_with(db, _song(), "worker:tag:0")


# ---------------------------------------------------------------------------
# _warm_onnx_cache — typed VramPromise attribute access
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# run() shutdown / cancellation / pending-write drain (lifecycle)
# ---------------------------------------------------------------------------


def _assert_both_pools_drained(mock_executor_cls):
    """The prefetch pool is cancelled and the write pool drained, in that order."""
    assert mock_executor_cls.return_value.shutdown.call_args_list == [
        call(wait=True, cancel_futures=True),
        call(wait=True),
    ]


class TestRunShutdownLifecycle:
    """``DiscoveryWorker.run`` lifecycle closure proof.

    Covers cooperative cancellation before any discovery work and the
    shutdown drain of an in-flight deferred write. Both paths must release the
    worker cleanly, mark health ``stopping``, release any song claimed ahead,
    and shut the prefetch and write executors down without an integer
    Song/storage handle ever entering the loop.
    """

    _PATCH_DISCOVER = "nomarr.components.workers.worker_discovery_comp.discover_and_claim_file"
    _PATCH_SHUTDOWN_AUDIO = "nomarr.components.ml.audio.ml_audio_comp.shutdown_audio_loader"
    _PATCH_SHUTDOWN_HEADS = "nomarr.components.ml.inference.ml_head_pipeline_comp.shutdown_head_pool"
    _PATCH_RELEASE_PROMISES = "nomarr.components.ml.resources.ml_vram_coordinator_comp.release_worker_promises"

    def _run(self, mock_self, setup, discover_result=None):
        from nomarr.services.workers.discovery_worker import DiscoveryWorker

        mock_self._preflight_and_connect.return_value = setup
        with (
            patch(f"{_MODULE}.ThreadPoolExecutor") as mock_executor_cls,
            patch(self._PATCH_SHUTDOWN_AUDIO) as mock_shutdown_audio,
            patch(self._PATCH_SHUTDOWN_HEADS) as mock_shutdown_heads,
            patch(self._PATCH_RELEASE_PROMISES) as mock_release_promises,
            patch(self._PATCH_DISCOVER, return_value=discover_result) as mock_discover,
        ):
            DiscoveryWorker.run(mock_self)
        return mock_executor_cls, mock_discover, mock_release_promises, mock_shutdown_audio, mock_shutdown_heads

    @pytest.mark.spec("20261221-061019-inference-uses-bounded-long-lived-thread-pools-never-per-song-thread-cre")
    @pytest.mark.unit
    def test_run_cancellation_exits_without_discovery(self):
        """A pre-set stop event cancels the loop before any claim/discovery."""
        mock_self = _make_worker_self()
        mock_self._stop_event.is_set.return_value = True
        db = MagicMock()

        mock_executor_cls, mock_discover, _release_promises, _shutdown_audio, _shutdown_heads = self._run(
            mock_self, (db, MagicMock(), None)
        )

        mock_discover.assert_not_called()
        mock_self._drop_prefetched.assert_not_called()  # nothing was claimed ahead
        db.app.update_health.assert_called_once()
        assert db.app.update_health.call_args.kwargs["status"] == "stopping"
        _assert_both_pools_drained(mock_executor_cls)

    @pytest.mark.spec("20261221-073411-a-worker-shutting-down-waits-at-most-30-seconds-for-its-pending-write")
    @pytest.mark.unit
    def test_run_drains_pending_write_on_shutdown(self):
        """An in-flight deferred write is awaited (bounded) before exit."""
        mock_self = _make_worker_self()
        mock_self._stop_event.is_set.side_effect = [False, True]
        mock_self._check_resource_headroom.return_value = None
        mock_self._warm_onnx_cache.return_value = MagicMock()
        pending_write = MagicMock()
        mock_self._process_claimed_file.return_value = (pending_write, True)
        db = MagicMock()

        mock_executor_cls, mock_discover, _release_promises, _shutdown_audio, _shutdown_heads = self._run(
            mock_self, (db, MagicMock(), None), discover_result=_song()
        )

        mock_discover.assert_called_once_with(db, "worker:tag:0")
        pending_write.result.assert_called_once_with(timeout=30)
        db.app.update_health.assert_called_once()
        assert db.app.update_health.call_args.kwargs["status"] == "stopping"
        _assert_both_pools_drained(mock_executor_cls)

    @pytest.mark.spec("20261221-061019-inference-uses-bounded-long-lived-thread-pools-never-per-song-thread-cre")
    @pytest.mark.spec("20261221-061019-ml-workers-admit-model-execution-only-against-measured-or-conservative-r")
    @pytest.mark.unit
    def test_run_suppresses_pending_write_error_and_still_completes_shutdown(self):
        """A deferred write that fails during the finally-path drain is logged and
        suppressed: shutdown still runs the executor drain, health marking, VRAM
        promise release, and audio/head teardown without propagating."""
        mock_self = _make_worker_self()
        mock_self._stop_event.is_set.side_effect = [False, True]
        mock_self._check_resource_headroom.return_value = None
        mock_self._warm_onnx_cache.return_value = MagicMock()
        pending_write = MagicMock()
        pending_write.result.side_effect = RuntimeError("deferred write failed")
        mock_self._process_claimed_file.return_value = (pending_write, True)
        db = MagicMock()

        mock_executor_cls, mock_discover, mock_release_promises, mock_shutdown_audio, mock_shutdown_heads = self._run(
            mock_self, (db, MagicMock(), None), discover_result=_song()
        )

        mock_discover.assert_called_once_with(db, "worker:tag:0")
        pending_write.result.assert_called_once_with(timeout=30)
        # The exception is swallowed; shutdown still completes fully.
        _assert_both_pools_drained(mock_executor_cls)
        db.app.update_health.assert_called_once()
        assert db.app.update_health.call_args.kwargs["status"] == "stopping"
        mock_release_promises.assert_called_once_with(db, "worker:tag:0")
        mock_shutdown_audio.assert_called_once_with()
        mock_shutdown_heads.assert_called_once_with()


# ---------------------------------------------------------------------------
# Claiming and decoding the next song ahead of time (prefetch)
#
# Spec: while one song runs, the worker holds a claim on the next one and decodes
# it on a separate thread, so the decode overlaps the current song's work. The
# prefetched song is processed next with that decode; a claim that will not be
# processed (stop, error exit, missing row) is released.
# ---------------------------------------------------------------------------

_PATCH_RELEASE_CLAIM = "nomarr.components.workers.worker_discovery_comp.release_claim"


def _warm_cache(sample_rate: int = 16000) -> MagicMock:
    cache = MagicMock()
    cache.backbones = {"effnet": SimpleNamespace(preprocess_params=SimpleNamespace(sample_rate=sample_rate))}
    return cache


class TestPrefetch:
    @staticmethod
    def _run_with_lookahead(mock_self, fills, stops_after):
        """Run the loop; each _fill_lookahead call appends the next batch from ``fills``."""
        from nomarr.services.workers.discovery_worker import DiscoveryWorker

        mock_self._stop_event.is_set.side_effect = [False] * stops_after + [True] * 5
        mock_self._check_resource_headroom.return_value = None
        mock_self._warm_onnx_cache.return_value = _warm_cache()
        mock_self._process_claimed_file.return_value = (None, True)
        batches = iter(fills)
        mock_self._fill_lookahead.side_effect = lambda _db, _ex, _cache, ahead: ahead.extend(next(batches, []))
        db = MagicMock()
        mock_self._preflight_and_connect.return_value = (db, MagicMock(), None)
        with (
            patch(f"{_MODULE}.ThreadPoolExecutor") as executor_cls,
            patch("nomarr.components.ml.audio.ml_audio_comp.shutdown_audio_loader"),
            patch("nomarr.components.ml.inference.ml_head_pipeline_comp.shutdown_head_pool"),
            patch("nomarr.components.ml.resources.ml_vram_coordinator_comp.release_worker_promises"),
            patch(
                "nomarr.components.workers.worker_discovery_comp.discover_and_claim_file",
                return_value=_song("first.flac"),
            ) as discover,
        ):
            DiscoveryWorker.run(mock_self)
        return db, discover, executor_cls

    @pytest.mark.spec("20261221-061019-use-durable-claims-and-bounded-recovery-for-background-workers")
    @pytest.mark.unit
    def test_every_song_still_claimed_ahead_is_released_on_stop(self):
        from nomarr.services.workers.discovery_worker import _NextSong

        waiting = [_NextSong(_song(f"{name}.flac"), MagicMock()) for name in "bcde"]
        mock_self = _make_worker_self()
        db, _discover, _ = self._run_with_lookahead(mock_self, [waiting], stops_after=1)

        assert mock_self._drop_prefetched.call_args_list == [call(db, n) for n in waiting]

    @pytest.mark.spec("20261221-061019-use-durable-claims-and-bounded-recovery-for-background-workers")
    @pytest.mark.unit
    def test_claiming_ahead_releases_a_claim_whose_row_is_gone(self):
        from nomarr.services.workers.discovery_worker import DiscoveryWorker

        mock_self = _make_worker_self()
        db = MagicMock()
        db.library.get_song.return_value = None
        executor = MagicMock()
        with (
            patch(
                "nomarr.components.workers.worker_discovery_comp.discover_and_claim_file", return_value=_song("b.flac")
            ),
            patch(_PATCH_RELEASE_CLAIM) as release,
        ):
            assert DiscoveryWorker._claim_and_prefetch(mock_self, db, executor, _warm_cache()) is None

        release.assert_called_once_with(db, _song("b.flac"), "worker:tag:0")
        executor.submit.assert_not_called()

    @pytest.mark.spec("20261221-061019-use-durable-claims-and-bounded-recovery-for-background-workers")
    @pytest.mark.unit
    def test_dropping_a_claim_ahead_waits_for_its_decode_then_releases_it(self):
        from nomarr.services.workers.discovery_worker import PREFETCH_SHUTDOWN_WAIT_S, DiscoveryWorker, _NextSong

        mock_self = _make_worker_self()
        db = MagicMock()
        decode = MagicMock()
        decode.cancel.return_value = False  # already decoding
        with patch(_PATCH_RELEASE_CLAIM) as release:
            DiscoveryWorker._drop_prefetched(mock_self, db, _NextSong(_song("b.flac"), decode))
            DiscoveryWorker._drop_prefetched(mock_self, db, None)

        decode.result.assert_called_once_with(timeout=PREFETCH_SHUTDOWN_WAIT_S)
        release.assert_called_once_with(db, _song("b.flac"), "worker:tag:0")


# ---------------------------------------------------------------------------
# Worker processes start with one BLAS thread
#
# Spec: numpy's OpenBLAS pool (one thread per core, spinning after each call)
# starved worker threads once the mel moved to a matrix multiply; measured 108%
# system CPU per worker with the GPU at 2%. Spawned workers therefore start with
# OPENBLAS_NUM_THREADS=1 unless the operator set it; the parent keeps its own.
# ---------------------------------------------------------------------------


class TestWorkerThreadEnv:
    @pytest.mark.spec("20261221-073411-spawned-workers-start-with-openblas-num-threads-1-unless-the-operator-se")
    @pytest.mark.unit
    def test_the_worker_is_spawned_with_one_blas_thread_and_the_parent_is_untouched(self, monkeypatch):
        import os

        from nomarr.services.workers.discovery_worker import DiscoveryWorker

        monkeypatch.delenv("OPENBLAS_NUM_THREADS", raising=False)
        seen: dict[str, str] = {}
        with patch("multiprocessing.Process.start", lambda _self: seen.update(os.environ)):
            DiscoveryWorker("worker:tag:0", "postgresql://db/x", "", {}).start()

        assert seen["OPENBLAS_NUM_THREADS"] == "1"
        assert "OPENBLAS_NUM_THREADS" not in os.environ

    @pytest.mark.spec("20261221-073411-spawned-workers-start-with-openblas-num-threads-1-unless-the-operator-se")
    @pytest.mark.unit
    def test_an_operator_setting_wins(self, monkeypatch):
        import os

        from nomarr.services.workers.discovery_worker import DiscoveryWorker

        monkeypatch.setenv("OPENBLAS_NUM_THREADS", "4")
        seen: dict[str, str] = {}
        with patch("multiprocessing.Process.start", lambda _self: seen.update(os.environ)):
            DiscoveryWorker("worker:tag:0", "postgresql://db/x", "", {}).start()

        assert seen["OPENBLAS_NUM_THREADS"] == "4"
        assert os.environ["OPENBLAS_NUM_THREADS"] == "4"


# ---------------------------------------------------------------------------
# Where a worker's time goes, in the progress line
#
# Spec: each minute line reports the per-song average of waiting for the decode, the analysis, waiting for the
# previous write, and the write itself.
# ---------------------------------------------------------------------------


@pytest.mark.spec("20261221-073411-decode-and-write-threads-use-nomarr-io-thread-nice-clamped-to-20-19")
@pytest.mark.unit
@pytest.mark.parametrize(
    ("raw", "expected"), [(None, None), ("", None), ("0", 0), ("-30", -20), ("25", 19), ("x", None)]
)
def test_io_thread_nice_comes_from_the_environment(monkeypatch, raw, expected) -> None:
    """The decode and write threads take NOMARR_IO_THREAD_NICE when set (clamped to Linux's range), else
    inherit.
    """
    from nomarr.services.workers.discovery_worker import io_thread_nice

    if raw is None:
        monkeypatch.delenv("NOMARR_IO_THREAD_NICE", raising=False)
    else:
        monkeypatch.setenv("NOMARR_IO_THREAD_NICE", raw)
    assert io_thread_nice() == expected
