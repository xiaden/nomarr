"""Unit tests for extracted private helpers in discovery_worker."""

from __future__ import annotations

from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import MagicMock, call, patch

import pytest

from nomarr.components.ml.calibration.ml_calibration_comp import SHIPPED_TIER_CUTOFFS
from nomarr.helpers.constants.file_states import (
    STATE_CALIBRATED,
    STATE_ERRORED,
    STATE_NOT_CALIBRATED,
    STATE_NOT_ERRORED,
    STATE_NOT_PROCESSED,
    STATE_PROCESSED,
    STATE_VECTORS_EXTRACTED,
)
from nomarr.helpers.constants.resource_limits import MIN_RAM_TO_LOAD_MODELS_MB
from nomarr.helpers.dataclasses.ml_output_stream_dataclass import OutputStreamWrite
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.song_tag_dataclass import MoodAssignments, MoodReplacementCommand, SongMoods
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

    @pytest.mark.spec("20261221-101950-postgresql-with-pgvector-is-the-only-database-nomarr-persists-to")
    @pytest.mark.proves("PostgreSQL with pgvector is the only database Nomarr persists to")
    @pytest.mark.parametrize("database_url", ["", "sqlite:///worker.db", "postgresql://user@host"])
    def test_rejects_invalid_database_url(self, database_url: str):
        from nomarr.services.workers.discovery_worker import _validate_database_url

        with pytest.raises(ValueError):
            _validate_database_url(database_url)

    @pytest.mark.spec("20261221-101950-postgresql-with-pgvector-is-the-only-database-nomarr-persists-to")
    @pytest.mark.proves("PostgreSQL with pgvector is the only database Nomarr persists to")
    def test_rejects_malformed_database_url(self):
        from sqlalchemy.exc import ArgumentError

        from nomarr.services.workers.discovery_worker import _validate_database_url

        with pytest.raises(ArgumentError):
            _validate_database_url("not-a-url")

    @pytest.mark.spec("20261221-101950-postgresql-with-pgvector-is-the-only-database-nomarr-persists-to")
    @pytest.mark.proves("PostgreSQL with pgvector is the only database Nomarr persists to")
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

    @pytest.mark.spec("20261224-131634-analysis-leaves-the-host-machine-usable")
    @pytest.mark.proves("drop models they have not used for a while")
    @pytest.mark.unit
    @patch(f"{_MODULE}.internal_s")
    def test_returns_cache_unchanged_when_not_idle_long_enough(self, mock_time):
        """When idle duration <= CACHE_IDLE_TIMEOUT_S, cache is kept."""
        from nomarr.helpers.time_helper import InternalSeconds

        mock_time.return_value = InternalSeconds(1000)
        mock_self = _make_worker_self()
        mock_cache = MagicMock()

        # diff = 1000 - 900 = 100, which is <= CACHE_IDLE_TIMEOUT_S
        result = self._call(mock_self, mock_cache, 900.0, True)

        assert result == (mock_cache, True)

    @pytest.mark.spec("20261224-131634-analysis-leaves-the-host-machine-usable")
    @pytest.mark.proves("drop models they have not used for a while")
    @pytest.mark.unit
    @patch(f"{_MODULE}._malloc_trim")
    @patch(f"{_MODULE}.internal_s")
    def test_evicts_cache_when_idle_timeout_exceeded(self, mock_time, mock_trim):
        """When idle duration > CACHE_IDLE_TIMEOUT_S, cache is cleared."""
        from nomarr.helpers.time_helper import InternalSeconds

        mock_time.return_value = InternalSeconds(1000)
        mock_self = _make_worker_self()
        mock_cache = MagicMock()

        # diff = 1000 - 300 = 700 > CACHE_IDLE_TIMEOUT_S  → evict
        result = self._call(mock_self, mock_cache, 300.0, True)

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

    @pytest.mark.spec("20261222-034755-a-song-is-worked-on-by-one-background-worker-at-a-time-and-pending-work-")
    @pytest.mark.proves("A song's claim is held by one worker, released on success and failure")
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
# RAM before loading the models, and the way back to the GPU
# ---------------------------------------------------------------------------


@pytest.mark.spec("20261225-230703-a-song-is-given-back-when-its-worker-has-too-little-free-ram")
@pytest.mark.proves("A worker with too little free RAM for its models gives the song back and tries again later.")
@pytest.mark.parametrize(
    ("available_mb", "too_little"), [(MIN_RAM_TO_LOAD_MODELS_MB - 1, True), (4096, False), (None, False)]
)
def test_only_a_ram_reading_below_the_minimum_keeps_the_models_from_loading(available_mb, too_little):
    from nomarr.services.workers.discovery_worker import DiscoveryWorker

    with patch("nomarr.components.platform.resource_monitor_comp.get_available_ram_mb", return_value=available_mb):
        assert DiscoveryWorker._too_little_ram_to_load_models(_make_worker_self()) is too_little


@pytest.mark.spec("20261223-201016-models-that-went-to-the-cpu-for-lack-of-gpu-memory-go-back-to-the-gpu-wh")
@pytest.mark.proves("Models that are on the CPU for another reason, such as a CUDA that does not work, stay there.")
@pytest.mark.parametrize(
    ("needed_mb", "room", "expected"), [(500.0, True, True), (500.0, False, False), (None, True, False)]
)
def test_models_return_to_the_gpu_when_the_spilled_ones_fit(needed_mb, room, expected):
    from nomarr.services.workers.discovery_worker import DiscoveryWorker

    cache = MagicMock()
    cache.gpu_return_need_mb.return_value = needed_mb
    with patch("nomarr.components.ml.resources.ml_vram_coordinator_comp.gpu_has_room", return_value=room):
        assert DiscoveryWorker._can_return_to_gpu(_make_worker_self(), MagicMock(), cache) is expected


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
    _PATCH_PUBLISH = "nomarr.components.tagging.mood_publication_comp.publish_song_moods"
    _PATCH_GETSIZE = f"{_MODULE}.os.path.getsize"
    _PATCH_MALLOC_TRIM = f"{_MODULE}._malloc_trim"

    def _call(self, mock_self, db, song, config, onnx_cache, pending_write, write_executor):
        from nomarr.services.workers.discovery_worker import DiscoveryWorker

        return DiscoveryWorker._process_claimed_file(
            mock_self, db, song, config, onnx_cache, pending_write, write_executor
        )

    def _located_song(self) -> SimpleNamespace:
        return SimpleNamespace(path="D:/music/song.mp3")

    @pytest.mark.spec("20261222-034755-a-song-is-worked-on-by-one-background-worker-at-a-time-and-pending-work-")
    @pytest.mark.proves("A song's claim is held by one worker, released on success and failure")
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

    @pytest.mark.spec("20261225-230613-a-song-too-short-for-one-patch-still-counts-as-analysed")
    @pytest.mark.proves("the song's heads are reported skipped, and the song still counts as analysed")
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

    # Releasing a crashed file without a mark re-claims it at once, ~750 retries an hour per
    # undecodable file.
    @pytest.mark.spec("20261222-034755-a-failure-is-recorded-against-the-song-backbone-or-head-that-failed-and-")
    @pytest.mark.proves(
        "The song stays in the library and is marked errored until its file changes or someone retries it."
    )
    @pytest.mark.unit
    @patch(_PATCH_TRANSITION)
    @patch(_PATCH_RELEASE)
    @patch(_PATCH_MALLOC_TRIM)
    @patch(_PATCH_GETSIZE)
    @patch(_PATCH_PROCESS)
    def test_marks_decoder_crash_errored_and_releases(
        self, mock_process_file_workflow, mock_getsize, mock_malloc_trim, mock_release_claim, mock_transition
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
        mock_transition.assert_called_once_with(mock_db, [_song()], STATE_NOT_ERRORED, STATE_ERRORED)
        mock_release_claim.assert_called_once_with(mock_db, _song(), "worker:tag:0")
        mock_malloc_trim.assert_called_once_with()

    @pytest.mark.spec("20261224-131634-a-song-is-marked-errored-only-for-its-own-fault-never-for-an-outage")
    @pytest.mark.proves("the work waits or its run ends as failed, and the songs in hand are left as they were")
    @pytest.mark.unit
    @patch("nomarr.components.infrastructure.path_comp.any_library_folder_unavailable", return_value=True)
    @patch(_PATCH_TRANSITION)
    @patch(_PATCH_RELEASE)
    @patch(_PATCH_MALLOC_TRIM)
    @patch(_PATCH_GETSIZE)
    @patch(_PATCH_PROCESS)
    def test_a_decode_failure_in_an_unavailable_library_does_not_error_the_song(
        self, mock_process, mock_getsize, _mock_trim, mock_release_claim, mock_transition, _mock_unavailable
    ):
        from nomarr.services.workers.discovery_worker import _LibraryUnavailableError

        mock_db = MagicMock()
        mock_db.library.get_song.return_value = self._located_song()
        mock_getsize.return_value = -1
        mock_process.return_value = MagicMock(
            heads_processed=0, tags_written=0, head_results={"_crash": {"status": "crash"}}, deferred_writes=None
        )

        with pytest.raises(_LibraryUnavailableError):
            self._call(_make_worker_self(), mock_db, _song(), MagicMock(), MagicMock(), None, MagicMock())

        mock_transition.assert_not_called()
        mock_release_claim.assert_called_once_with(mock_db, _song(), "worker:tag:0")

    @pytest.mark.spec("20261222-034755-a-song-is-worked-on-by-one-background-worker-at-a-time-and-pending-work-")
    @pytest.mark.proves("A song's claim is held by one worker, released on success and failure")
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

    _PATCH_CHROMAPRINT = "nomarr.components.library.library_song_mutation_comp.set_chromaprint"
    _PATCH_TRANSITION = "nomarr.components.library.library_song_state_comp.transition_song_state"
    _PATCH_RELEASE = "nomarr.components.workers.worker_discovery_comp.release_claim"
    _PATCH_UPDATE_TAGGED = f"{_MODULE}.update_last_tagged_at"
    _PATCH_PUBLISH = "nomarr.components.tagging.mood_publication_comp.publish_song_moods"

    def _call(self, db, writes, *, chromaprint_side_effect=None, transition_side_effect=None):
        """Invoke ``_execute_deferred_writes`` with component deps mocked."""
        from nomarr.services.workers.discovery_worker import _execute_deferred_writes

        with (
            patch(self._PATCH_CHROMAPRINT, side_effect=chromaprint_side_effect),
            patch(self._PATCH_TRANSITION, side_effect=transition_side_effect) as mock_transition,
            patch(self._PATCH_RELEASE) as mock_release,
            patch(self._PATCH_UPDATE_TAGGED),
        ):
            _execute_deferred_writes(db, writes, "worker:tag:0")
        return mock_transition, mock_release

    @pytest.mark.spec("20261221-073411-a-song-s-inference-results-are-durable-before-it-is-marked-processed")
    @pytest.mark.proves("The tags, the fingerprint and the results are written first and the state last")
    def test_full_stage_relative_order_tag_scalar_ml_state(self) -> None:
        """The deferred executor runs the chromaprint scalar -> ML aggregate
        (every backbone in one write) -> PROCESSED/state -> update_last_tagged_at ->
        VECTORS_EXTRACTED stages in exactly that relative order.

        Each stage is instrumented to append a marker to one shared list, so the
        assertion is call-ordering based (no sleeps or timing)."""
        from nomarr.services.workers.discovery_worker import _execute_deferred_writes

        db = MagicMock()
        writes = self._writes(with_vectors=True, with_streams=True)
        order: list[str] = []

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
            patch(self._PATCH_CHROMAPRINT, side_effect=_record_chromaprint),
            patch(self._PATCH_TRANSITION, side_effect=_record_transition),
            patch(self._PATCH_RELEASE),
            patch(self._PATCH_UPDATE_TAGGED, side_effect=_record_update_tagged),
        ):
            _execute_deferred_writes(db, writes, "worker:tag:0")

        assert order == [
            "chromaprint",
            "ml:bb1",
            f"state:{STATE_NOT_CALIBRATED}",
            f"state:{STATE_PROCESSED}",
            "update_last_tagged_at",
            f"state:{STATE_VECTORS_EXTRACTED}",
        ]

    @pytest.mark.spec("20261226-024250-analysis-measures-the-sound-of-every-file-that-has-no-source-record")
    @pytest.mark.proves("Files that are never converted would otherwise never be checked.")
    @pytest.mark.parametrize("fails", [False, True])
    def test_what_analysis_measured_is_stored_as_the_first_record_and_its_failure_costs_nothing(
        self, fails: bool
    ) -> None:
        """A song whose record cannot be stored is analysed all the same; the next analysis measures it again."""
        writes = replace(self._writes(), conversion_source="mp3 128k 44.1kHz, lowpass 16.0kHz")
        record = "nomarr.components.conversion.conversion_record_comp.record_first_assessment"
        db = MagicMock()

        with patch(record, side_effect=RuntimeError("db gone") if fails else None) as stored:
            _transition, mock_release = self._call(db, writes)

        stored.assert_called_once_with(db, writes.song, source="mp3 128k 44.1kHz, lowpass 16.0kHz")
        db.ml.replace_song_analysis_results.assert_called_once()  # the results are stored whatever happened
        mock_release.assert_called_once()

    @pytest.mark.spec("20261225-230713-a-song-s-moods-and-the-scores-they-came-from-are-replaced-together")
    @pytest.mark.proves("Analysing a song again replaces its moods together with the scores they came from.")
    @pytest.mark.parametrize("with_outputs", [True, False])
    def test_replaced_scores_take_the_old_moods_out_of_date(self, with_outputs: bool) -> None:
        """Until the new moods are stored the song has none that count; a write without scores changes nothing."""
        writes = self._writes(with_vectors=with_outputs, with_streams=with_outputs)
        mock_transition, _ = self._call(MagicMock(), writes)
        moves = [(c.args[2], c.args[3]) for c in mock_transition.call_args_list]
        assert ((STATE_CALIBRATED, STATE_NOT_CALIBRATED) in moves) is with_outputs

    @pytest.mark.spec("20261222-034755-a-failure-is-recorded-against-the-song-backbone-or-head-that-failed-and-")
    @pytest.mark.proves(
        "the failure is recorded against what failed and the other backbones, heads and songs still run."
    )
    def test_a_song_missing_one_backbone_is_stored_and_marked_errored(self) -> None:
        """What worked is kept, and the song shows up under Retry errored, after its results are stored."""
        writes = replace(self._writes(), failed_backbones={"bb2": "CUDA error"})
        db = MagicMock()
        mock_transition, _ = self._call(db, writes)
        moves = [(c.args[2], c.args[3]) for c in mock_transition.call_args_list]
        db.ml.replace_song_analysis_results.assert_called_once()
        assert (STATE_NOT_PROCESSED, STATE_PROCESSED) in moves
        assert moves[-1] == (STATE_NOT_ERRORED, STATE_ERRORED)

    @pytest.mark.spec("20261222-034755-a-failure-is-recorded-against-the-song-backbone-or-head-that-failed-and-")
    @pytest.mark.proves(
        "The song stays in the library and is marked errored until its file changes or someone retries it."
    )
    def test_a_song_with_a_failed_head_is_stored_and_marked_errored(self) -> None:
        """A head that failed while its backbone worked is recorded like a failed backbone."""
        writes = replace(self._writes(), failed_heads={"mood_sad": "CUDA failure"})
        db = MagicMock()
        mock_transition, _ = self._call(db, writes)
        moves = [(c.args[2], c.args[3]) for c in mock_transition.call_args_list]
        db.ml.replace_song_analysis_results.assert_called_once()
        assert moves[-1] == (STATE_NOT_ERRORED, STATE_ERRORED)

    @pytest.mark.spec("20261222-034755-a-song-is-worked-on-by-one-background-worker-at-a-time-and-pending-work-")
    @pytest.mark.proves("A song's claim is held by one worker, released on success and failure")
    def test_a_claim_release_that_fails_is_tried_again(self) -> None:
        """A database that is briefly away must not leave the song claimed by a worker that lives on."""
        with patch(f"{_MODULE}.time.sleep") as sleep:
            _transition, mock_release = self._call_with_release_failures(2)

        assert mock_release.call_count == 3  # two refusals, then released
        assert sleep.call_count == 2

    @pytest.mark.spec("20261222-034755-a-song-is-worked-on-by-one-background-worker-at-a-time-and-pending-work-")
    @pytest.mark.proves("A song's claim is held by one worker, released on success and failure")
    def test_a_claim_that_cannot_be_released_says_so_after_the_last_try(self, caplog: pytest.LogCaptureFixture) -> None:
        from nomarr.helpers.constants.worker_limits import CLAIM_RELEASE_ATTEMPTS

        with patch(f"{_MODULE}.time.sleep"):
            _transition, mock_release = self._call_with_release_failures(CLAIM_RELEASE_ATTEMPTS + 3)

        assert mock_release.call_count == CLAIM_RELEASE_ATTEMPTS
        assert any("Could not release the claim" in r.message for r in caplog.records)

    def _call_with_release_failures(self, failures: int):
        db = MagicMock()
        with (
            patch(self._PATCH_CHROMAPRINT),
            patch(self._PATCH_TRANSITION) as mock_transition,
            patch(self._PATCH_RELEASE, side_effect=[RuntimeError("db away")] * failures + [None]) as mock_release,
            patch(self._PATCH_UPDATE_TAGGED),
        ):
            from nomarr.services.workers.discovery_worker import _execute_deferred_writes

            _execute_deferred_writes(db, self._writes(), "worker:tag:0")
        return mock_transition, mock_release

    @pytest.mark.spec("20261224-131634-a-calibration-ends-applied-to-every-waiting-song-or-is-shown-as-failed")
    @pytest.mark.proves("Analysing a song decides its moods and scores in the same step, from the first song on")
    def test_a_songs_moods_are_stored_with_its_analysis_before_it_counts_as_analysed(self) -> None:
        db = MagicMock()
        db.app.get_calibration_version.return_value = "a" * 32
        db.app.get_head_thresholds.return_value = {}
        moods = SongMoods(MoodAssignments(strict=("Happy",)))
        order: list[object] = []
        with patch(self._PATCH_PUBLISH, side_effect=lambda _db, commands: order.append(commands)):
            mock_transition, _ = self._call(
                db,
                replace(self._writes(), moods=moods),
                transition_side_effect=lambda _db, _songs, _from, to: order.append(to),
            )
        assert order[:3] == [
            STATE_NOT_CALIBRATED,
            [MoodReplacementCommand(_song(), moods.assignments, "a" * 32)],
            STATE_PROCESSED,
        ]
        assert mock_transition.call_count == 3  # and the cut-offs did not change meanwhile

    @pytest.mark.spec("20261221-061056-calibration-freshness-is-tracked-by-a-global-calibration-hash-and-null-s")
    @pytest.mark.proves(
        "an analysis that read the old thresholds reads them again after it has published, and sends its own song back when they changed."
    )
    def test_cutoffs_changed_during_the_analysis_send_the_song_back(self) -> None:
        db = MagicMock()
        db.app.get_calibration_version.return_value = "a" * 32
        db.app.get_head_thresholds.return_value = {
            "mood_happy-msd-musicnn-1": {"0": {"loose": 0.5, "regular": 0.6, "strict": 0.7}}
        }
        writes = replace(self._writes(with_streams=False, with_vectors=False), moods=SongMoods(None))
        with patch(self._PATCH_PUBLISH):
            mock_transition, _ = self._call(db, writes)
        assert mock_transition.call_args_list[0].args == (db, [_song()], STATE_CALIBRATED, STATE_NOT_CALIBRATED)

    @pytest.mark.spec("20261225-230658-songs-whose-moods-cannot-be-decided-are-reported-not-retried")
    @pytest.mark.proves("A song that cannot be decided stays waiting")
    def test_moods_that_cannot_be_stored_do_not_cost_the_analysis(self) -> None:
        db = MagicMock()
        db.app.get_calibration_version.return_value = "a" * 32
        with patch(self._PATCH_PUBLISH, side_effect=RuntimeError("db down")):
            mock_transition, mock_release = self._call(db, replace(self._writes(), moods=SongMoods(None)))
        moves = [(c.args[2], c.args[3]) for c in mock_transition.call_args_list]
        assert (STATE_NOT_PROCESSED, STATE_PROCESSED) in moves
        assert (STATE_NOT_ERRORED, STATE_ERRORED) not in moves
        mock_release.assert_called_once_with(db, _song(), "worker:tag:0")

    def _writes(self, *, with_vectors: bool = True, with_streams: bool = True) -> DeferredFileWrites:
        return DeferredFileWrites(
            song=_song(),
            path="/music/a.flac",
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
            cutoffs=dict(SHIPPED_TIER_CUTOFFS),  # the ones the moods were decided with
        )

    @staticmethod
    def _part(backbone: str = "bb1", *, suite: str = "suite-hash", stream=None) -> BackboneInferenceWrite:
        return BackboneInferenceWrite(
            backbone=backbone, vectors=(_vector_command(suite=suite),), embedding_stream=stream
        )

    @pytest.mark.spec("20261222-023508-callers-speak-domain-entities-persistence-internals-stay-hidden")
    @pytest.mark.proves("talk to persistence only in shared domain entities")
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
    @pytest.mark.proves("Processing one backbone never erases another backbone's vectors")
    def test_every_backbone_goes_in_the_same_write(self) -> None:
        """Backbones never erase each other: all of a song's backbones are replaced
        together, with the song's streams once."""
        db = MagicMock()
        writes = DeferredFileWrites(
            song=_song(),
            path="/music/a.flac",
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

    @pytest.mark.spec("20261222-034755-a-song-is-worked-on-by-one-background-worker-at-a-time-and-pending-work-")
    @pytest.mark.proves("A song's claim is held by one worker, released on success and failure")
    def test_chromaprint_failure_sets_errored_and_releases_claim(self) -> None:
        db = MagicMock()
        writes = self._writes()
        mock_transition, mock_release = self._call(db, writes, chromaprint_side_effect=RuntimeError("chromaprint down"))

        mock_transition.assert_called_once_with(db, [_song()], STATE_NOT_ERRORED, STATE_ERRORED)
        mock_release.assert_called_once_with(db, _song(), "worker:tag:0")

    @pytest.mark.spec("20261222-034755-a-song-is-worked-on-by-one-background-worker-at-a-time-and-pending-work-")
    @pytest.mark.proves("A song's claim is held by one worker, released on success and failure")
    def test_state_failure_sets_errored_and_releases_claim(self) -> None:
        db = MagicMock()
        writes = self._writes()
        mock_transition, mock_release = self._call(
            db, writes, transition_side_effect=[None, RuntimeError("state down"), None]
        )

        # The first transition takes the old moods out of date; the second fails.
        assert mock_transition.call_args_list[1].args == (db, [_song()], STATE_NOT_PROCESSED, STATE_PROCESSED)
        mock_transition.assert_any_call(db, [_song()], STATE_NOT_ERRORED, STATE_ERRORED)
        mock_release.assert_called_once_with(db, _song(), "worker:tag:0")

    @pytest.mark.spec("20261222-034755-a-song-is-worked-on-by-one-background-worker-at-a-time-and-pending-work-")
    @pytest.mark.proves("A song's claim is held by one worker, released on success and failure")
    def test_aggregate_failure_sets_errored_and_releases_claim(self) -> None:
        db = MagicMock()
        db.ml.replace_song_analysis_results.side_effect = RuntimeError("db down")
        writes = self._writes()
        mock_transition, mock_release = self._call(db, writes)

        mock_transition.assert_any_call(db, [_song()], STATE_NOT_ERRORED, STATE_ERRORED)
        mock_release.assert_called_once_with(db, _song(), "worker:tag:0")

    @pytest.mark.spec("20261221-073411-a-song-s-inference-results-are-durable-before-it-is-marked-processed")
    @pytest.mark.proves("A song is marked analysed only after everything else is stored")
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
    _PATCH_SHUTDOWN_HEADS = "nomarr.components.ml.inference.ml_head_pipeline_comp.shutdown_head_pool"
    _PATCH_RELEASE_PROMISES = "nomarr.components.ml.resources.ml_vram_coordinator_comp.release_worker_promises"

    def _run(self, mock_self, setup, discover_result=None):
        from nomarr.services.workers.discovery_worker import DiscoveryWorker

        mock_self._preflight_and_connect.return_value = setup
        with (
            patch(f"{_MODULE}.ThreadPoolExecutor") as mock_executor_cls,
            patch(self._PATCH_SHUTDOWN_HEADS) as mock_shutdown_heads,
            patch(self._PATCH_RELEASE_PROMISES) as mock_release_promises,
            patch(self._PATCH_DISCOVER, return_value=discover_result) as mock_discover,
        ):
            DiscoveryWorker.run(mock_self)
        return mock_executor_cls, mock_discover, mock_release_promises, mock_shutdown_heads

    @pytest.mark.spec("20261221-101950-a-stopped-background-job-ends-as-cancelled-and-starts-no-further-work")
    @pytest.mark.proves("No further item is started")
    @pytest.mark.unit
    def test_run_cancellation_exits_without_discovery(self):
        """A pre-set stop event cancels the loop before any claim/discovery."""
        mock_self = _make_worker_self()
        mock_self._stop_event.is_set.return_value = True
        db = MagicMock()

        mock_executor_cls, mock_discover, _release_promises, _shutdown_heads = self._run(mock_self, (db, MagicMock()))

        mock_discover.assert_not_called()
        mock_self._drop_prefetched.assert_not_called()  # nothing was claimed ahead
        db.app.update_health.assert_called_once()
        assert db.app.update_health.call_args.kwargs["status"] == "stopping"
        _assert_both_pools_drained(mock_executor_cls)

    @pytest.mark.spec("20261222-034755-shutdown-finishes-local-teardown-whether-or-not-the-database-is-reachabl")
    @pytest.mark.proves("Watchers, workers, jobs and monitors are told to stop and are waited for only a bounded time")
    @pytest.mark.unit
    def test_run_drains_pending_write_on_shutdown(self):
        """An in-flight deferred write is awaited (bounded) before exit."""
        mock_self = _make_worker_self()
        mock_self._stop_event.is_set.side_effect = [False, True]
        mock_self._too_little_ram_to_load_models.return_value = False
        mock_self._can_return_to_gpu.return_value = False
        mock_self._warm_onnx_cache.return_value = MagicMock()
        pending_write = MagicMock()
        mock_self._process_claimed_file.return_value = (pending_write, True)
        db = MagicMock()

        mock_executor_cls, mock_discover, _release_promises, _shutdown_heads = self._run(
            mock_self, (db, MagicMock()), discover_result=_song()
        )

        mock_discover.assert_called_once_with(db, "worker:tag:0")
        pending_write.result.assert_called_once_with(timeout=30)
        db.app.update_health.assert_called_once()
        assert db.app.update_health.call_args.kwargs["status"] == "stopping"
        _assert_both_pools_drained(mock_executor_cls)

    @pytest.mark.spec("20261222-034755-shutdown-finishes-local-teardown-whether-or-not-the-database-is-reachabl")
    @pytest.mark.proves("A failure during any of it is logged and the shutdown or restart completes.")
    @pytest.mark.unit
    def test_run_suppresses_pending_write_error_and_still_completes_shutdown(self):
        """A deferred write that fails during the finally-path drain is logged and
        suppressed: shutdown still runs the executor drain, health marking, VRAM
        promise release, and audio/head teardown without propagating."""
        mock_self = _make_worker_self()
        mock_self._stop_event.is_set.side_effect = [False, True]
        mock_self._too_little_ram_to_load_models.return_value = False
        mock_self._can_return_to_gpu.return_value = False
        mock_self._warm_onnx_cache.return_value = MagicMock()
        pending_write = MagicMock()
        pending_write.result.side_effect = RuntimeError("deferred write failed")
        mock_self._process_claimed_file.return_value = (pending_write, True)
        db = MagicMock()

        mock_executor_cls, mock_discover, mock_release_promises, mock_shutdown_heads = self._run(
            mock_self, (db, MagicMock()), discover_result=_song()
        )

        mock_discover.assert_called_once_with(db, "worker:tag:0")
        pending_write.result.assert_called_once_with(timeout=30)
        # The exception is swallowed; shutdown still completes fully.
        _assert_both_pools_drained(mock_executor_cls)
        db.app.update_health.assert_called_once()
        assert db.app.update_health.call_args.kwargs["status"] == "stopping"
        mock_release_promises.assert_called_once_with(db, "worker:tag:0")
        mock_shutdown_heads.assert_called_once_with()

    @pytest.mark.spec("20261225-230703-a-song-is-given-back-when-its-worker-has-too-little-free-ram")
    @pytest.mark.proves("A worker with too little free RAM for its models gives the song back and tries again later.")
    @pytest.mark.unit
    def test_too_little_ram_releases_the_song_and_backs_off(self):
        """The song goes back to the queue, no model is loaded, and nothing is claimed during the back-off."""
        mock_self = _make_worker_self()
        mock_self._stop_event.is_set.side_effect = [False, False, False, True, True]
        mock_self._too_little_ram_to_load_models.return_value = True
        db = MagicMock()

        with patch(_PATCH_RELEASE_CLAIM) as release, patch(f"{_MODULE}.time.sleep"):
            _executors, discover, _release_promises, _shutdown_heads = self._run(
                mock_self, (db, MagicMock()), discover_result=_song()
            )

        release.assert_called_once_with(db, _song(), "worker:tag:0")
        discover.assert_called_once()
        mock_self._warm_onnx_cache.assert_not_called()
        mock_self._process_claimed_file.assert_not_called()
        assert mock_self._current_status == "recovering"

    @pytest.mark.spec("20261223-201016-models-that-went-to-the-cpu-for-lack-of-gpu-memory-go-back-to-the-gpu-wh")
    @pytest.mark.proves("The worker looks at a fixed interval while it analyses.")
    @pytest.mark.unit
    def test_models_are_loaded_anew_once_the_gpu_has_room(self):
        """Checked at an interval, not for every song: with the interval at 0 every song after the first checks."""
        mock_self = _make_worker_self()
        mock_self._stop_event.is_set.side_effect = [False, False, False, True, True]
        mock_self._too_little_ram_to_load_models.return_value = False
        mock_self._can_return_to_gpu.side_effect = [True, False]
        mock_self._fill_lookahead.side_effect = lambda *_a: None
        first, second = _warm_cache(), _warm_cache()
        mock_self._warm_onnx_cache.side_effect = [first, second]
        mock_self._process_claimed_file.return_value = (None, True)

        with patch(f"{_MODULE}.GPU_RETURN_CHECK_S", 0):
            self._run(mock_self, (MagicMock(), MagicMock()), discover_result=_song())

        assert mock_self._warm_onnx_cache.call_count == 2
        assert first.warm is False  # its GPU memory and promises are given back before the new load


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
        mock_self._too_little_ram_to_load_models.return_value = False
        mock_self._can_return_to_gpu.return_value = False
        mock_self._warm_onnx_cache.return_value = _warm_cache()
        mock_self._process_claimed_file.return_value = (None, True)
        batches = iter(fills)
        mock_self._fill_lookahead.side_effect = lambda _db, _ex, _cache, ahead: ahead.extend(next(batches, []))
        db = MagicMock()
        mock_self._preflight_and_connect.return_value = (db, MagicMock())
        with (
            patch(f"{_MODULE}.ThreadPoolExecutor") as executor_cls,
            patch("nomarr.components.ml.inference.ml_head_pipeline_comp.shutdown_head_pool"),
            patch("nomarr.components.ml.resources.ml_vram_coordinator_comp.release_worker_promises"),
            patch(
                "nomarr.components.workers.worker_discovery_comp.discover_and_claim_file",
                return_value=_song("first.flac"),
            ) as discover,
        ):
            DiscoveryWorker.run(mock_self)
        return db, discover, executor_cls

    @pytest.mark.spec("20261222-034755-a-song-is-worked-on-by-one-background-worker-at-a-time-and-pending-work-")
    @pytest.mark.proves("A song's claim is held by one worker, released on success and failure")
    @pytest.mark.unit
    def test_every_song_still_claimed_ahead_is_released_on_stop(self):
        from nomarr.services.workers.discovery_worker import _NextSong

        waiting = [_NextSong(_song(f"{name}.flac"), MagicMock()) for name in "bcde"]
        mock_self = _make_worker_self()
        db, _discover, _ = self._run_with_lookahead(mock_self, [waiting], stops_after=1)

        assert mock_self._drop_prefetched.call_args_list == [call(db, n) for n in waiting]

    @pytest.mark.spec("20261222-034755-a-song-is-worked-on-by-one-background-worker-at-a-time-and-pending-work-")
    @pytest.mark.proves("A song's claim is held by one worker, released on success and failure")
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

    @pytest.mark.spec("20261222-034755-a-song-is-worked-on-by-one-background-worker-at-a-time-and-pending-work-")
    @pytest.mark.proves("A song's claim is held by one worker, released on success and failure")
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
    @pytest.mark.spec("20261224-131634-analysis-leaves-the-host-machine-usable")
    @pytest.mark.proves("use one BLAS thread per process")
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

    @pytest.mark.spec("20261224-131634-analysis-leaves-the-host-machine-usable")
    @pytest.mark.proves("use one BLAS thread per process")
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
# Spec: each minute line reports the per-song average of waiting for the
# decode, the analysis, waiting for the previous write, and the write itself.
# ---------------------------------------------------------------------------


@pytest.mark.spec("20261224-131634-analysis-leaves-the-host-machine-usable")
@pytest.mark.proves("can be given a lower priority by the operator")
@pytest.mark.unit
@pytest.mark.parametrize(
    ("raw", "expected"), [(None, None), ("", None), ("0", 0), ("-30", -20), ("25", 19), ("x", None)]
)
def test_io_thread_nice_comes_from_the_environment(monkeypatch, raw, expected) -> None:
    """The decode and write threads take NOMARR_IO_THREAD_NICE when set (clamped to Linux's range),
    else inherit.
    """
    from nomarr.services.workers.discovery_worker import io_thread_nice

    if raw is None:
        monkeypatch.delenv("NOMARR_IO_THREAD_NICE", raising=False)
    else:
        monkeypatch.setenv("NOMARR_IO_THREAD_NICE", raw)
    assert io_thread_nice() == expected
