"""Unit tests for the worker-claim domain value objects.

Prove the
frozen/slotted ``WorkerClaimIdentity``, ``WorkerClaim``, and
``ClaimRemovalRequest`` carry only natural claim semantics and never expose
``WorkerClaimRow``, raw dictionaries/JSONB, generated row ids, encoded claim
keys, table names, or storage song ids.  See
``nomarr/helpers/dataclasses/worker_claim_dataclass.py``.
"""

from __future__ import annotations

import pytest

from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.worker_claim_dataclass import (
    ClaimRemovalRequest,
    WorkerClaim,
    WorkerClaimIdentity,
)

PERSISTENCE_FIELDS = ("id", "_key", "_id", "key", "value", "file_id", "claimed_at")
STORAGE_NAMES = ("WorkerClaimRow",)


def _song() -> SongIdentity:
    return SongIdentity(
        library=LibraryIdentity(library_uuid="6b13a1b6-f86d-501e-aa19-30e3751e1211", name="lib", root_path="/music"),
        normalized_path="artist/album/track.flac",
    )


def _identity(**kwargs: object) -> WorkerClaimIdentity:
    base: dict[str, object] = {"song": _song(), "worker_id": "worker:tag:0"}
    base.update(kwargs)
    return WorkerClaimIdentity(**base)  # type: ignore[arg-type]


def _claim(**kwargs: object) -> WorkerClaim:
    base: dict[str, object] = {"identity": _identity(), "claimed_at_ms": 1234}
    base.update(kwargs)
    return WorkerClaim(**base)  # type: ignore[arg-type]


@pytest.mark.unit
class TestClaimRemovalRequest:
    @pytest.mark.spec("20261221-061019-use-durable-claims-and-bounded-recovery-for-background-workers")
    def test_requires_at_least_one_filter_or_flag(self) -> None:
        with pytest.raises(ValueError):
            ClaimRemovalRequest()


@pytest.mark.unit
class TestWorkerClaimPersistenceAbsence:
    @pytest.mark.spec("20261221-061019-persistence-callers-use-intent-sub-facades-and-domain-shaped-contracts")
    def test_no_persistence_owned_fields(self) -> None:
        for value in (_identity(), _claim(), ClaimRemovalRequest(worker_ids=("w1",))):
            for attr in PERSISTENCE_FIELDS:
                assert not hasattr(value, attr), f"{type(value).__name__} must not expose {attr!r}"

    @pytest.mark.spec("20261221-061019-persistence-callers-use-intent-sub-facades-and-domain-shaped-contracts")
    def test_no_storage_encoded_key_or_song_id(self) -> None:
        # The deterministic key (``claim_<song_id>``) and storage song id are
        # repository-private encodings; the domain values expose only natural
        # identity.  The SongIdentity carries the natural library + path.
        claim = _claim()
        assert claim.song.normalized_path == "artist/album/track.flac"
        assert not hasattr(claim.song, "id")
