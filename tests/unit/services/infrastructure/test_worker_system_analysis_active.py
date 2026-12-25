"""``is_analysis_active``: the question the vibe backfill asks before it takes the GPU and the CPU."""

from __future__ import annotations

import threading
from unittest.mock import MagicMock, patch

import pytest

from nomarr.helpers.constants.worker_limits import PROMOTION_INTERVAL_S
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


@pytest.mark.spec("20261224-111124-the-vibe-backfill-runs-in-one-process-of-its-own-at-the-lowest-priority")
@pytest.mark.proves("is ended while an analysis worker has work")
@pytest.mark.unit
def test_analysis_is_active_until_every_running_worker_has_reported_idle(service: WorkerSystemService) -> None:
    """No workers: nothing is analysing. A worker that has not reported, or has gone busy again, counts as active."""
    assert service.is_analysis_active() is False
    first, second = _Worker(0), _Worker(1)
    service._workers = [first, second]  # type: ignore[list-item]
    assert service.is_analysis_active() is True  # neither has said anything yet
    with patch.object(service, "_dispatch_promotion"):
        service._on_worker_idle(first.worker_id, True)
        assert service.is_analysis_active() is True
        service._on_worker_idle(second.worker_id, True)
        assert service.is_analysis_active() is False
        service._on_worker_idle(first.worker_id, False)
    assert service.is_analysis_active() is True


@pytest.mark.spec("20261224-111124-the-vibe-backfill-runs-in-one-process-of-its-own-at-the-lowest-priority")
@pytest.mark.proves("is ended while an analysis worker has work")
@pytest.mark.unit
def test_a_worker_that_is_not_running_does_not_count_as_analysing(service: WorkerSystemService) -> None:
    """A dead worker (waiting for its restart) holds nobody up."""
    alive, dead = _Worker(0), _Worker(1, alive=False)
    service._workers = [alive, dead]  # type: ignore[list-item]
    with patch.object(service, "_dispatch_promotion"):
        service._on_worker_idle(alive.worker_id, True)
    assert service.is_analysis_active() is False


@pytest.mark.spec("20261224-111124-the-vibe-backfill-runs-in-one-process-of-its-own-at-the-lowest-priority")
@pytest.mark.proves("is ended while an analysis worker has work")
@pytest.mark.unit
def test_a_restarted_worker_is_not_idle_until_it_reports_idle_itself(service: WorkerSystemService) -> None:
    """The restart gives the new process the old id; what the old one reported must not carry over."""
    old = _Worker(0)
    service._workers = [old]  # type: ignore[list-item]
    with patch.object(service, "_dispatch_promotion"):
        service._on_worker_idle(old.worker_id, True)
        assert service.is_analysis_active() is False
        new = _Worker(0)  # the restart replaces the entry in the pool, as ``_restart_worker`` does
        service._workers[0] = new  # type: ignore[call-overload]
        assert service.is_analysis_active() is True
        service._on_worker_idle(new.worker_id, True)
    assert service.is_analysis_active() is False


PROMOTION = "nomarr.workflows.platform.idle_promotion_vectors_wf.idle_promotion_vectors_workflow"


@pytest.mark.spec("20261225-230746-new-vectors-are-moved-every-few-minutes-during-analysis-and-once-more-wh")
@pytest.mark.proves("While songs are analysed this happens every few minutes")
@pytest.mark.unit
def test_new_songs_join_the_index_while_no_worker_is_ever_idle(service: WorkerSystemService) -> None:
    """A first analysis runs for hours: songs join in steps, not at every check, and not when nothing is analysed."""
    with patch.object(service, "_dispatch_promotion") as promote:
        service._promoted_at -= PROMOTION_INTERVAL_S
        service.promote_new_songs()  # no workers: the last promotion came when they went idle
        promote.assert_not_called()
        service._workers = [_Worker(0)]  # type: ignore[list-item]
        service.promote_new_songs()
        promote.assert_called_once()
    with patch(PROMOTION, return_value=1) as run:
        service._promoted_at -= PROMOTION_INTERVAL_S
        service.promote_new_songs()
        service.promote_new_songs()  # too soon after the first
        for thread in threading.enumerate():
            if thread.name == "VecPromo-System":
                thread.join(5)
    run.assert_called_once()


@pytest.mark.spec("20261225-230746-new-vectors-are-moved-every-few-minutes-during-analysis-and-once-more-wh")
@pytest.mark.proves("once more when the workers run out of songs")
@pytest.mark.unit
def test_going_idle_during_a_promotion_adds_one_more_round(service: WorkerSystemService) -> None:
    """The songs finished after the running round read its list must not stay out of the index."""
    worker = _Worker(0)
    service._workers = [worker]  # type: ignore[list-item]
    started, go_on = threading.Event(), threading.Event()

    def run(*_args: object) -> int:
        started.set()
        assert go_on.wait(5)
        return 1

    with patch(PROMOTION, side_effect=run) as promotion:
        service._dispatch_promotion()
        assert started.wait(5)
        service._on_worker_idle(worker.worker_id, True)
        go_on.set()
        for thread in threading.enumerate():
            if thread.name == "VecPromo-System":
                thread.join(5)
        assert promotion.call_count == 2
    assert service._promotion_running is False
