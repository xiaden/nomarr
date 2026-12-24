"""Concurrent VRAM promise and release integration tests.

Verifies the atomic no-stale-promise semantics of ``AppDb.release_vram``
when multiple release attempts target the same (worker_id, model_path)
pair at the same time.

The absorbed VRAM-promises adapter's ``release`` had a read-modify-write
race: it listed all promises, matched the first row for the pair, and
deleted it by id — a concurrent release could interleave and leave a
stale promise behind. ``AppDb.release_vram`` instead deletes every
matching row in a single transaction guarded by ``SELECT ... FOR UPDATE``.

NOTE ON CONCURRENCY AND LOCKING: every release attempt runs in its own thread
with its own ``Session`` and therefore its own PostgreSQL connection, so the
attempts really contend in the database. The rows these tests write are
committed (another connection must see them) and are deleted again by the
``committed_promises`` fixture. ``test_release_waits_for_a_row_lock_held_by_another_connection``
proves the row lock itself: the release's SELECT ... FOR UPDATE (not merely its
DELETE) blocks on a row another connection has locked and only proceeds once
that connection commits.
"""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from typing import TYPE_CHECKING
from unittest.mock import MagicMock

import pytest
from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from nomarr.helpers.time_helper import internal_s
from nomarr.persistence.api.application import AppDb
from nomarr.persistence.database.app_repo import AppRepository
from nomarr.persistence.database.pipeline_repo import PipelineRepository
from nomarr.persistence.database.song_state_repo import SongStateRepository
from nomarr.persistence.models.vram_promise import VramPromise as VramPromiseModel

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

    from sqlalchemy.engine import Engine

    from nomarr.helpers.dataclasses.app_dataclasses import VramPromise

WORKER_ID = "worker:concurrent"
MODEL_PATH = "/models/concurrent.onnx"
OTHER_WORKER = "worker:other"
OTHER_MODEL = "/models/other.onnx"

_N_THREADS = 4


_TEST_WORKERS = (WORKER_ID, OTHER_WORKER)


def _make_app_db(session: Session) -> AppDb:
    """Wire an ``AppDb`` over *session*.

    Only the app repository is real; the other repositories are mocked
    because this test exercises the VRAM promise path only.
    """
    return AppDb(
        session=session,
        app_repo=AppRepository(session),
        song_state_repo=MagicMock(spec=SongStateRepository),
        pipeline_repo=MagicMock(spec=PipelineRepository),
    )


@pytest.fixture
def committed_promises(pg_engine: Engine) -> Iterator[Callable[[], AppDb]]:
    """Yield a factory of ``AppDb`` objects, each on its own session and connection.

    Whatever the tests commit for the test workers is deleted before and after
    the test, so nothing is left behind and no other test sees it.
    """
    sessions: list[Session] = []

    def _wipe() -> None:
        with Session(pg_engine) as cleaner:
            cleaner.execute(delete(VramPromiseModel).where(VramPromiseModel.worker_id.in_(_TEST_WORKERS)))
            cleaner.commit()

    def _new_db() -> AppDb:
        session = Session(pg_engine)
        sessions.append(session)
        return _make_app_db(session)

    _wipe()
    try:
        yield _new_db
    finally:
        for session in sessions:
            session.close()
        _wipe()


def _promise(db: AppDb, *, worker_id: str, pid: int, model_path: str, promised_mb: float) -> None:
    db.promise_vram_if(
        lambda _promises: True,
        worker_id=worker_id,
        pid=pid,
        model_path=model_path,
        promised_mb=promised_mb,
        total_mb=8000.0,
        used_mb=1000.0,
    )


def _run_concurrently(n_threads: int, make_db: Callable[[], AppDb], release: Callable[[AppDb], int]) -> list[int]:
    """Run *release* in *n_threads* threads, each on its own connection, started together."""
    barrier = Barrier(n_threads)

    def _worker() -> int:
        db = make_db()
        barrier.wait()
        return release(db)

    with ThreadPoolExecutor(max_workers=n_threads) as pool:
        futures = [pool.submit(_worker) for _ in range(n_threads)]
        # Any exception raised inside a worker thread propagates here.
        return [future.result(timeout=60) for future in futures]


@pytest.mark.spec("20261222-034800-ml-workers-admit-models-against-a-promised-measured-or-conservative-vram")
@pytest.mark.integration
@pytest.mark.requires_database
def test_concurrent_release_leaves_no_stale_promises(committed_promises) -> None:
    """Concurrent release_vram attempts leave zero rows for the pair."""
    db = committed_promises()

    # Two promises for the same worker+model — the old list-then-break
    # release() would only ever delete the first match it found, leaving
    # the second row stale.
    _promise(db, worker_id=WORKER_ID, pid=1, model_path=MODEL_PATH, promised_mb=512.0)
    _promise(db, worker_id=WORKER_ID, pid=2, model_path=MODEL_PATH, promised_mb=256.0)
    # A non-matching promise that must survive the release storm.
    _promise(db, worker_id=OTHER_WORKER, pid=3, model_path=OTHER_MODEL, promised_mb=128.0)

    released = _run_concurrently(
        _N_THREADS,
        committed_promises,
        lambda d: d.release_vram(worker_id=WORKER_ID, model_path=MODEL_PATH),
    )

    # Each row is released exactly once across all attempts.
    assert sum(released) == 2, f"rows must be released exactly once in total, got {released}"

    remaining = committed_promises().list_vram_promises()

    stale = [p for p in remaining if p.worker_id == WORKER_ID and p.model_path == MODEL_PATH]
    assert stale == [], f"stale promises survived concurrent release: {stale}"

    survivors = [p for p in remaining if p.worker_id == OTHER_WORKER and p.model_path == OTHER_MODEL]
    assert len(survivors) == 1, f"non-matching promise was wrongly released: {survivors}"


@pytest.mark.spec("20261222-034800-ml-workers-admit-models-against-a-promised-measured-or-conservative-vram")
@pytest.mark.integration
@pytest.mark.requires_database
@pytest.mark.parametrize("n_threads", [1, 4])
def test_concurrent_release_all_for_worker_leaves_no_stale_promises(committed_promises, n_threads: int) -> None:
    """Concurrent release_all_for_worker attempts leave zero rows for the worker.

    The worker-wide facade path must release *all* promises for the worker as
    one DELETE at the repository level (returning the rowcount), with no
    pre-release snapshot read that could leave a stale count or stale row.
    A non-matching worker's promise must survive the storm.
    """
    db = committed_promises()

    _promise(db, worker_id=WORKER_ID, pid=1, model_path=MODEL_PATH, promised_mb=512.0)
    _promise(db, worker_id=WORKER_ID, pid=2, model_path=OTHER_MODEL, promised_mb=256.0)
    # A non-matching worker promise must survive the release storm.
    _promise(db, worker_id=OTHER_WORKER, pid=3, model_path=OTHER_MODEL, promised_mb=128.0)

    released = _run_concurrently(n_threads, committed_promises, lambda d: d.release_all_for_worker(worker_id=WORKER_ID))

    assert sum(released) == 2, f"rows must be released exactly once in total, got {released}"

    remaining = committed_promises().list_vram_promises()

    stale = [p for p in remaining if p.worker_id == WORKER_ID]
    assert stale == [], f"stale promises survived concurrent worker-wide release: {stale}"

    survivors = [p for p in remaining if p.worker_id == OTHER_WORKER]
    assert len(survivors) == 1, f"non-matching worker promise was wrongly released: {survivors}"


@pytest.mark.spec("20261222-034800-ml-workers-admit-models-against-a-promised-measured-or-conservative-vram")
@pytest.mark.integration
@pytest.mark.requires_database
def test_only_one_of_several_concurrent_promises_gets_the_last_room(committed_promises) -> None:
    """Check and insert are one step across connections: room for one model is given away once."""

    def fits(promises: list[VramPromise]) -> bool:
        time.sleep(0.05)  # long enough for the other callers to look in between, if they could
        return not any(p.model_path == MODEL_PATH for p in promises)

    def promise(db: AppDb) -> int:
        return db.promise_vram_if(
            fits, worker_id=WORKER_ID, pid=1, model_path=MODEL_PATH, promised_mb=512.0, total_mb=8000.0, used_mb=0.0
        )

    assert sum(_run_concurrently(_N_THREADS, committed_promises, promise)) == 1


@pytest.mark.spec("20261222-034800-ml-workers-admit-models-against-a-promised-measured-or-conservative-vram")
@pytest.mark.integration
@pytest.mark.requires_database
def test_release_waits_for_a_row_lock_held_by_another_connection(committed_promises, pg_engine: Engine) -> None:
    """``release_vram`` blocks on rows another connection has locked (``SELECT ... FOR UPDATE``).

    Connection A locks the pair's rows and keeps its transaction open. A release
    on connection B must then wait on that lock, not read stale rows and delete
    them. When A deletes the rows and commits, B proceeds, finds nothing left to
    delete and returns 0, so the two rows are released exactly once.
    """
    setup = committed_promises()
    _promise(setup, worker_id=WORKER_ID, pid=1, model_path=MODEL_PATH, promised_mb=512.0)
    _promise(setup, worker_id=WORKER_ID, pid=2, model_path=MODEL_PATH, promised_mb=256.0)

    holder = Session(pg_engine)
    try:
        locked = holder.execute(
            select(VramPromiseModel.id)
            .where(VramPromiseModel.worker_id == WORKER_ID, VramPromiseModel.model_path == MODEL_PATH)
            .with_for_update()
        ).all()
        assert len(locked) == 2

        releaser = committed_promises()
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(lambda: releaser.release_vram(worker_id=WORKER_ID, model_path=MODEL_PATH))

            # B must show up as a backend waiting on a lock, and must not have finished.
            deadline = internal_s().value + 30
            waiting = 0
            while internal_s().value < deadline and not waiting:
                with pg_engine.connect() as probe:
                    waiting = probe.execute(
                        text(
                            "SELECT count(*) FROM pg_stat_activity "
                            "WHERE datname = current_database() AND wait_event_type = 'Lock' "
                            "AND query ILIKE 'SELECT%FOR UPDATE%'"
                        )
                    ).scalar_one()
                if not waiting:
                    time.sleep(0.05)
            if not waiting or future.done():
                holder.rollback()  # unblock the release so a failure cannot hang the pool shutdown
            assert waiting, "the release never waited on a SELECT ... FOR UPDATE row lock"
            assert not future.done(), "the release finished although another connection holds the row lock"

            released_by_holder = holder.execute(
                delete(VramPromiseModel).where(VramPromiseModel.id.in_([row[0] for row in locked]))
            ).rowcount
            holder.commit()

            assert future.result(timeout=30) == 0
        assert released_by_holder == 2
    finally:
        holder.close()

    assert [p for p in committed_promises().list_vram_promises() if p.worker_id == WORKER_ID] == []
