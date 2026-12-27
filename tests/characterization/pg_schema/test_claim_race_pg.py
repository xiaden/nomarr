"""Two workers claiming the same song at once: one wins, the other is told no.

With two workers, both can discover the same song; the loser's claim must not raise a unique-key
error that kills the worker. ``add_claim`` promises ``False`` on contention.
"""

from __future__ import annotations

import threading

import pytest

from nomarr.helpers.dataclasses.worker_claim_dataclass import WorkerClaim, WorkerClaimIdentity
from nomarr.persistence.db import Database

pytestmark = [pytest.mark.requires_database, pytest.mark.characterization]


@pytest.mark.spec("20261222-034755-a-song-is-worked-on-by-one-background-worker-at-a-time-and-pending-work-")
@pytest.mark.proves(
    "A song's claim is held by one worker, released on success and failure, and left for a later run when busy."
)
@pytest.mark.parametrize("claim_types", [(None, None), (None, "reconcile")], ids=["same-kind", "typed-vs-untyped"])
def test_simultaneous_claims_have_exactly_one_winner(db, seed_data, test_db_url, claim_types) -> None:
    song = seed_data["song_identities"][0]
    workers = [Database(url=test_db_url), Database(url=test_db_url)]
    claims = [
        WorkerClaim(
            identity=WorkerClaimIdentity(song=song, worker_id=f"worker:tag:{index}", claim_type=claim_type),
            claimed_at_ms=1,
        )
        for index, claim_type in enumerate(claim_types)
    ]
    try:
        for attempt in range(100):
            for claim_ in claims:
                db.app.remove_claim(claim_.identity)
            barrier = threading.Barrier(2)
            results: list[object] = [None, None]

            def claim(index: int, barrier: threading.Barrier = barrier, results: list[object] = results) -> None:
                barrier.wait(timeout=30)
                try:
                    results[index] = workers[index].app.add_claim(claims[index])
                except Exception as error:  # the bug: the loser raised instead of returning False
                    results[index] = error

            threads = [threading.Thread(target=claim, args=(i,)) for i in range(2)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=60)
            assert sorted(results, key=str) == [False, True], f"attempt {attempt}: {results}"
    finally:
        for worker in workers:
            worker.close()
