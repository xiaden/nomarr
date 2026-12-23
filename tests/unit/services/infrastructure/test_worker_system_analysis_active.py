"""``is_analysis_active``: the question the vibe backfill asks before it takes the GPU and the CPU."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from nomarr.helpers.dto.processing_dto import ProcessorConfig
from nomarr.services.worker_system_svc import WorkerSystemService

SPEC = "20261223-060106-a-background-backfill-makes-the-vibe-vector-of-every-song-that-lacks-a-c"


class _Worker:
    def __init__(self, index: int, alive: bool = True) -> None:
        self.worker_id = f"worker:tag:{index}"
        self.alive = alive
        self.pid = 1000 + index

    def is_alive(self) -> bool:
        return self.alive

    def start(self) -> None:
        pass


@pytest.fixture
def service() -> WorkerSystemService:
    config = ProcessorConfig(
        models_dir="/mock/models",
        min_duration_s=30,
        allow_short=False,
        batch_size=11,
        namespace="nom",
        version_tag_key="nom_version",
        tagger_version="test",
    )
    return WorkerSystemService(
        db=MagicMock(), processor_config=config, pipeline_svc=MagicMock(), health_monitor=None, worker_count=2
    )


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_analysis_is_active_until_every_running_worker_has_reported_idle(service: WorkerSystemService) -> None:
    """No workers: nothing is analysing. A worker that has not reported, or has gone busy again, counts as active."""
    assert service.is_analysis_active() is False
    first, second = _Worker(0), _Worker(1)
    service._workers = [first, second]  # type: ignore[list-item]
    assert service.is_analysis_active() is True  # neither has said anything yet
    with patch.object(service, "_dispatch_idle_promotion"):
        service._on_worker_idle(first.worker_id, True)
        assert service.is_analysis_active() is True
        service._on_worker_idle(second.worker_id, True)
        assert service.is_analysis_active() is False
        service._on_worker_idle(first.worker_id, False)
    assert service.is_analysis_active() is True


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_a_worker_that_is_not_running_does_not_count_as_analysing(service: WorkerSystemService) -> None:
    """A dead worker (waiting for its restart) holds nobody up."""
    alive, dead = _Worker(0), _Worker(1, alive=False)
    service._workers = [alive, dead]  # type: ignore[list-item]
    with patch.object(service, "_dispatch_idle_promotion"):
        service._on_worker_idle(alive.worker_id, True)
    assert service.is_analysis_active() is False


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_a_restarted_worker_is_not_idle_until_it_reports_idle_itself(service: WorkerSystemService) -> None:
    """The restart gives the new process the old id; what the old one reported must not carry over."""
    old = _Worker(0)
    service._workers = [old]  # type: ignore[list-item]
    with patch.object(service, "_dispatch_idle_promotion"):
        service._on_worker_idle(old.worker_id, True)
        assert service.is_analysis_active() is False
        new = _Worker(0)  # the restart replaces the entry in the pool, as ``_restart_worker`` does
        service._workers[0] = new  # type: ignore[call-overload]
        assert service.is_analysis_active() is True
        service._on_worker_idle(new.worker_id, True)
    assert service.is_analysis_active() is False


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_starting_or_removing_a_worker_forgets_what_its_id_reported(service: WorkerSystemService) -> None:
    """A worker started under an id that reported idle before is busy again; a removed one leaves no entry behind."""
    old = _Worker(0)
    service._workers = [old]  # type: ignore[list-item]
    with patch.object(service, "_dispatch_idle_promotion"):
        service._on_worker_idle(old.worker_id, True)
    assert service._idle_workers
    replacement = _Worker(0)
    with patch("nomarr.services.worker_system_svc.main.create_discovery_worker", return_value=replacement):
        service._workers = []
        service._spawn_worker(0, SimpleNamespace(tier=0, config=SimpleNamespace(prefer_gpu=True)))  # type: ignore[arg-type]
    assert service._idle_workers == {}
    assert service.is_analysis_active() is True


@pytest.mark.spec(SPEC)
@pytest.mark.unit
def test_vector_promotion_is_dispatched_once_when_all_workers_are_idle(service: WorkerSystemService) -> None:
    """The fix keeps the promotion rule: all idle, once; a worker going busy allows the next one."""
    workers = [_Worker(0), _Worker(1)]
    service._workers = workers  # type: ignore[assignment]
    with patch.object(service, "_dispatch_idle_promotion") as dispatch:
        service._on_worker_idle("worker:tag:0", True)
        dispatch.assert_not_called()
        service._on_worker_idle("worker:tag:1", True)
        service._on_worker_idle("worker:tag:1", True)
        assert dispatch.call_count == 1
        service._on_worker_idle("worker:tag:1", False)
        service._on_worker_idle("worker:tag:1", True)
        assert dispatch.call_count == 2
