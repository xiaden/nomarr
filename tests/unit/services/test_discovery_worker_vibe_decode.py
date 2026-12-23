"""The analysis worker's decode ahead (both rates in one pass) and its wait for the vibe backfill to leave the GPU."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import MagicMock, call, patch

import pytest

from nomarr.helpers.constants.text_search import (
    VIBE_BACKFILL_WORKER_ID,
    VIBE_BACKFILL_YIELD_WAIT_SECONDS,
    VIBE_SAMPLE_RATE,
)
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.services.workers.discovery_worker import BACKFILL_YIELD_POLL_S, DiscoveryWorker
from nomarr.workflows.processing.process_file_wf import song_needs_vibe_vector

pytestmark = [pytest.mark.unit, pytest.mark.mocked]

_MODULE = "nomarr.services.workers.discovery_worker"
_DECODE_SPEC = "20261223-060106-every-newly-analysed-song-gets-a-vibe-vector-in-its-analysis-and-a-vibe-"
_YIELD_SPEC = "20261223-060106-a-background-backfill-makes-the-vibe-vector-of-every-song-that-lacks-a-c"
_SONG = SongIdentity(
    library=LibraryIdentity(library_uuid="2621ebfb-71ff-5168-a812-5342ca310e8c", name="music", root_path="/music"),
    normalized_path="a.flac",
)


def _worker_self() -> MagicMock:
    worker = MagicMock()
    worker.worker_id = "worker:tag:0"
    worker._stop_event.is_set.return_value = False
    return worker


def _cache(*, vibe_device: str | None = "gpu") -> MagicMock:
    cache = MagicMock()
    cache.backbones = {"effnet": SimpleNamespace(preprocess_params=SimpleNamespace(sample_rate=16000))}
    cache.vibe = SimpleNamespace(tag="vibe:t", device=vibe_device)
    return cache


# --- the decision, made once ---------------------------------------------------------------------------------


@pytest.mark.spec(_DECODE_SPEC)
@pytest.mark.parametrize(
    ("vibe", "fingerprint_stored", "has_vector", "expected", "song"),
    [
        (
            SimpleNamespace(tag="t", device="gpu"),
            False,
            True,
            True,
            _SONG,
        ),  # unknown audio: the old vector is not trusted
        (SimpleNamespace(tag="t", device="gpu"), True, False, True, _SONG),
        (SimpleNamespace(tag="t", device="gpu"), True, True, False, _SONG),  # current vector stays
        (SimpleNamespace(tag="t", device=None), True, False, False, _SONG),  # model not loaded: the backfill makes it
        (None, True, False, False, _SONG),
        (
            SimpleNamespace(tag="t", device="gpu"),
            False,
            False,
            False,
            None,
        ),  # no song identity: nothing to store it for
    ],
)
def test_a_song_needs_a_vector_only_when_the_model_is_loaded_and_none_is_current(
    vibe, fingerprint_stored, has_vector, expected, song
) -> None:
    db = MagicMock()
    db.ml.has_song_vector.return_value = has_vector
    cache = SimpleNamespace(vibe=vibe, device="gpu")

    assert song_needs_vibe_vector(db, song, cache, fingerprint_stored=fingerprint_stored) is expected  # type: ignore[arg-type]


@pytest.mark.spec(_DECODE_SPEC)
@pytest.mark.parametrize(
    ("cache_device", "vibe_device", "expected"),
    [
        ("gpu", "gpu", True),
        ("gpu", "cpu", False),  # the model moved itself to the CPU (GPU full): the backfill makes the vector
        ("cpu", "cpu", True),  # a CPU-only cache: the CPU is where the model belongs
    ],
)
def test_a_vibe_model_that_moved_to_the_cpu_of_a_gpu_cache_makes_no_vector_during_tagging(
    cache_device, vibe_device, expected
) -> None:
    db = MagicMock()
    db.ml.has_song_vector.return_value = False
    cache = SimpleNamespace(vibe=SimpleNamespace(tag="t", device=vibe_device), device=cache_device)

    assert song_needs_vibe_vector(db, _SONG, cache, fingerprint_stored=True) is expected  # type: ignore[arg-type]


# --- decoding ahead --------------------------------------------------------------------------------------------


def _prefetch(*, needs_vibe: bool) -> tuple[list[int], MagicMock]:
    worker = _worker_self()
    db = MagicMock()
    rates: list[int] = []

    def load(_path: object, wanted: list[int]) -> dict[int, object]:
        rates.extend(wanted)
        return {r: object() for r in wanted}

    with (
        ThreadPoolExecutor(max_workers=1) as executor,
        patch("nomarr.components.workers.worker_discovery_comp.discover_and_claim_file", return_value=_SONG),
        patch("nomarr.components.library.library_song_query_comp.stored_chromaprint", return_value="fp"),
        patch("nomarr.workflows.processing.process_file_wf.song_needs_vibe_vector", return_value=needs_vibe) as decide,
        patch("nomarr.components.ml.audio.ml_audio_comp.load_audio_mono_rates", side_effect=load),
    ):
        next_song = DiscoveryWorker._claim_and_prefetch(worker, db, executor, _cache())
        assert next_song is not None
        assert sorted(next_song.audio.result()) == sorted(rates)
    decide.assert_called_once()
    return rates, decide


@pytest.mark.spec(_DECODE_SPEC)
def test_a_song_that_needs_a_vector_is_decoded_ahead_at_both_rates_in_one_pass() -> None:
    rates, _ = _prefetch(needs_vibe=True)
    assert rates == [16000, VIBE_SAMPLE_RATE]


@pytest.mark.spec(_DECODE_SPEC)
def test_a_song_that_needs_no_vector_is_decoded_ahead_at_the_backbone_rate_only() -> None:
    rates, _ = _prefetch(needs_vibe=False)
    assert rates == [16000]


# --- waiting for the backfill to leave the GPU -----------------------------------------------------------------


def _promises(*worker_ids: str) -> list[SimpleNamespace]:
    return [SimpleNamespace(worker_id=w) for w in worker_ids]


@pytest.mark.spec(_YIELD_SPEC)
def test_the_worker_waits_until_the_backfill_promise_is_gone() -> None:
    worker = _worker_self()
    db = MagicMock()
    db.app.list_vram_promises.side_effect = [
        _promises("worker:tag:1", VIBE_BACKFILL_WORKER_ID),
        _promises(VIBE_BACKFILL_WORKER_ID),
        _promises("worker:tag:1"),
    ]
    with patch(f"{_MODULE}.time.sleep") as sleep:
        DiscoveryWorker._wait_for_backfill_to_leave_gpu(worker, db)

    assert sleep.call_args_list == [call(BACKFILL_YIELD_POLL_S)] * 2


@pytest.mark.spec(_YIELD_SPEC)
def test_the_worker_goes_on_with_a_warning_when_the_backfill_does_not_leave(caplog: pytest.LogCaptureFixture) -> None:
    worker = _worker_self()
    db = MagicMock()
    db.app.list_vram_promises.return_value = _promises(VIBE_BACKFILL_WORKER_ID)
    clock = iter([SimpleNamespace(value=t) for t in (0.0, 1.0, VIBE_BACKFILL_YIELD_WAIT_SECONDS + 1)])
    with (
        patch(f"{_MODULE}.internal_s", side_effect=lambda: next(clock)),
        patch(f"{_MODULE}.time.sleep") as sleep,
        caplog.at_level("WARNING", logger=_MODULE),
    ):
        DiscoveryWorker._wait_for_backfill_to_leave_gpu(worker, db)

    assert sleep.call_count == 1
    assert "still holds GPU memory" in caplog.text


@pytest.mark.spec(_YIELD_SPEC)
def test_a_stop_request_ends_the_wait() -> None:
    worker = _worker_self()
    worker._stop_event.is_set.return_value = True
    db = MagicMock()
    db.app.list_vram_promises.return_value = _promises(VIBE_BACKFILL_WORKER_ID)
    with patch(f"{_MODULE}.time.sleep") as sleep:
        DiscoveryWorker._wait_for_backfill_to_leave_gpu(worker, db)
    sleep.assert_not_called()


@pytest.mark.spec(_YIELD_SPEC)
@pytest.mark.parametrize("prefer_gpu", [True, False])
def test_only_a_gpu_worker_waits_and_it_waits_before_loading_its_models(prefer_gpu: bool) -> None:
    worker = _worker_self()
    worker.prefer_gpu = prefer_gpu
    order = MagicMock()
    worker._wait_for_backfill_to_leave_gpu = order.wait
    with (
        patch("nomarr.components.ml.onnx.ml_cache.ONNXModelCache.create", order.create),
        patch("nomarr.components.platform.resource_monitor_comp.check_nvidia_gpu_capability", return_value=False),
        patch("nomarr.components.ml.resources.ml_vram_coordinator_comp.get_fleet_vram_state"),
    ):
        DiscoveryWorker._warm_onnx_cache(worker, MagicMock(), MagicMock())

    names = [c[0] for c in order.mock_calls if c[0] in ("wait", "create")]
    assert names == (["wait", "create"] if prefer_gpu else ["create"])


@pytest.mark.spec(_YIELD_SPEC)
def test_a_worker_that_went_idle_reports_not_idle_before_it_warms_its_models() -> None:
    """The not-idle frame is what makes the backfill leave, so it must precede the wait inside the warm-up."""
    worker = _worker_self()
    events = MagicMock()
    worker._send_idle_frame = events.idle_frame
    worker._warm_onnx_cache = events.warm
    events.warm.return_value = _cache()
    worker._evict_idle_cache.return_value = (None, False)
    worker._check_resource_headroom.return_value = None
    worker._process_claimed_file.return_value = (None, True)
    worker._preflight_and_connect.return_value = (MagicMock(), MagicMock(), None)
    worker._stop_event.is_set.side_effect = [False] * 4 + [True] * 5
    claims = iter([None, None, None, _SONG])
    with (
        patch(f"{_MODULE}.ThreadPoolExecutor"),
        patch(f"{_MODULE}.time.sleep"),
        patch(f"{_MODULE}._check_idle_pipeline_completion"),
        patch("nomarr.components.ml.inference.ml_head_pipeline_comp.shutdown_head_pool"),
        patch("nomarr.components.ml.resources.ml_vram_coordinator_comp.release_worker_promises"),
        patch(
            "nomarr.components.workers.worker_discovery_comp.discover_and_claim_file",
            side_effect=lambda *_a: next(claims, None),
        ),
    ):
        DiscoveryWorker.run(worker)

    assert [c[0] for c in events.mock_calls[:3]] == ["idle_frame", "idle_frame", "warm"]
    assert events.idle_frame.call_args_list == [call(True), call(False)]
