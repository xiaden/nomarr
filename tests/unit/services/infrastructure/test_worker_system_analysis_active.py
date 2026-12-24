"""``is_analysis_active``: the question the vibe backfill asks before it takes the GPU and the CPU."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from nomarr.helpers.dto.processing_dto import ProcessorConfig
from nomarr.services.worker_system_svc import WorkerSystemService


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
        db=MagicMock(), processor_config=config, pipeline_svc=MagicMock(), health_monitor=None, worker_limit=2
    )


@pytest.mark.spec("20261224-111124-the-vibe-backfill-leaves-the-gpu-to-analysis")
@pytest.mark.unit
@pytest.mark.proves("While an analysis worker has work the process is ended and its GPU memory is given back")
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


@pytest.mark.spec("20261224-111124-the-vibe-backfill-leaves-the-gpu-to-analysis")
@pytest.mark.unit
@pytest.mark.proves("While an analysis worker has work the process is ended and its GPU memory is given back")
def test_a_worker_that_is_not_running_does_not_count_as_analysing(service: WorkerSystemService) -> None:
    """A dead worker (waiting for its restart) holds nobody up."""
    alive, dead = _Worker(0), _Worker(1, alive=False)
    service._workers = [alive, dead]  # type: ignore[list-item]
    with patch.object(service, "_dispatch_idle_promotion"):
        service._on_worker_idle(alive.worker_id, True)
    assert service.is_analysis_active() is False


@pytest.mark.spec("20261224-111124-the-vibe-backfill-leaves-the-gpu-to-analysis")
@pytest.mark.unit
@pytest.mark.proves("While an analysis worker has work the process is ended and its GPU memory is given back")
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
