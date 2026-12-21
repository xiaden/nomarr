# mypy: disable-error-code=func-returns-value
"""Unit tests for ``AppDb`` delegation.

``AppDb`` is a thin facade over PostgreSQL repositories.  Each test verifies
that the correct repository method is called with the correct arguments and
that the return value is propagated.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from nomarr.helpers.dataclasses.app_dataclasses import (
    VramPromise,
)
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dataclasses.worker_claim_dataclass import (
    ClaimRemovalRequest,
    WorkerClaim,
    WorkerClaimIdentity,
)
from nomarr.persistence.api.application import AppDb
from nomarr.persistence.database.app_repo import AppRepository
from nomarr.persistence.database.pipeline_repo import PipelineRepository
from nomarr.persistence.database.song_state_repo import SongStateRepository
from nomarr.persistence.models.base import Base
from nomarr.persistence.models.vram_promise import VramPromise as VramPromiseModel

# ── Fixtures ──────────────────────────────────────────────────────────────────


@pytest.fixture
def mock_session() -> MagicMock:
    return MagicMock(spec=Session)


@pytest.fixture
def mock_app_repo() -> MagicMock:
    return MagicMock()


@pytest.fixture
def mock_pipeline_repo() -> MagicMock:
    return MagicMock(spec=PipelineRepository)


@pytest.fixture
def mock_song_state_repo() -> MagicMock:
    return MagicMock()


@pytest.fixture
def app_db(
    mock_session: MagicMock,
    mock_app_repo: MagicMock,
    mock_song_state_repo: MagicMock,
    mock_pipeline_repo: MagicMock,
) -> AppDb:
    return AppDb(
        session=mock_session,
        app_repo=mock_app_repo,
        song_state_repo=mock_song_state_repo,
        pipeline_repo=mock_pipeline_repo,
    )


@pytest.fixture
def sqlite_app_db() -> AppDb:
    """End-to-end ``AppDb`` backed by a real in-memory SQLite engine.

    Only the ``vram_promises`` table is created (its columns are all
    portable — no JSONB, so no PostgreSQL-specific type patching is
    needed). The other repositories are mocked because the VRAM promise
    path exercises the real repo SQL layer, which is what catches bugs
    like the missing-``id`` insert failure.
    """
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine, tables=[VramPromiseModel.__table__])
    conn = engine.connect()
    conn.begin()
    conn.begin_nested()
    session = Session(bind=conn)
    app_db = AppDb(
        session=session,
        app_repo=AppRepository(session),
        song_state_repo=MagicMock(spec=SongStateRepository),
        pipeline_repo=MagicMock(spec=PipelineRepository),
    )
    try:
        yield app_db
    finally:
        session.close()
        conn.rollback()
        conn.close()
        engine.dispose()


# ══════════════════════════════════════════════════════════════════════════════
# AppDb — File State Methods
# ══════════════════════════════════════════════════════════════════════════════


# ══════════════════════════════════════════════════════════════════════════════
# AppDb — Lock Methods
# ══════════════════════════════════════════════════════════════════════════════


# ══════════════════════════════════════════════════════════════════════════════
# AppDb — Claim Methods
# ══════════════════════════════════════════════════════════════════════════════


def _claim_identity() -> WorkerClaimIdentity:
    return WorkerClaimIdentity(
        song=SongIdentity(
            library=LibraryIdentity(
                library_uuid="6b13a1b6-f86d-501e-aa19-30e3751e1211", name="lib", root_path="/music"
            ),
            normalized_path="artist/track.flac",
        ),
        worker_id="w1",
    )


def _claim() -> WorkerClaim:
    return WorkerClaim(identity=_claim_identity(), claimed_at_ms=5000)


def _removal_request() -> ClaimRemovalRequest:
    return ClaimRemovalRequest(worker_ids=("w1",))


# ══════════════════════════════════════════════════════════════════════════════
# AppDb — Health Methods
# ══════════════════════════════════════════════════════════════════════════════


# ══════════════════════════════════════════════════════════════════════════════
# AppDb — Migration Methods
# ══════════════════════════════════════════════════════════════════════════════


# ══════════════════════════════════════════════════════════════════════════════
# AppDb — VRAM Promise Methods
# ══════════════════════════════════════════════════════════════════════════════


class TestAppDbVramPromiseMethods:
    @pytest.mark.spec("20261221-061019-ml-workers-admit-model-execution-only-against-measured-or-conservative-r")
    @pytest.mark.unit
    def test_promise_vram_inserts_end_to_end(self, sqlite_app_db: AppDb) -> None:
        sqlite_app_db.promise_vram(
            worker_id="worker:1",
            pid=999,
            model_path="/models/a.onnx",
            promised_mb=512.0,
            total_mb=8000.0,
            used_mb=1000.0,
        )

        promises = sqlite_app_db.list_vram_promises()
        assert promises == [
            VramPromise(
                worker_id="worker:1",
                pid=999,
                model_path="/models/a.onnx",
                promised_mb=512.0,
                total_mb=8000.0,
                used_mb=1000.0,
            )
        ]

    @pytest.mark.spec("20261221-061019-ml-workers-admit-model-execution-only-against-measured-or-conservative-r")
    @pytest.mark.unit
    def test_release_vram_removes_promise_end_to_end(self, sqlite_app_db: AppDb) -> None:
        sqlite_app_db.promise_vram(
            worker_id="worker:1",
            pid=1,
            model_path="/models/a.onnx",
            promised_mb=512.0,
            total_mb=8000.0,
            used_mb=1000.0,
        )
        sqlite_app_db.promise_vram(
            worker_id="worker:1",
            pid=2,
            model_path="/models/a.onnx",
            promised_mb=256.0,
            total_mb=8000.0,
            used_mb=1000.0,
        )
        sqlite_app_db.promise_vram(
            worker_id="worker:2",
            pid=3,
            model_path="/models/b.onnx",
            promised_mb=128.0,
            total_mb=8000.0,
            used_mb=1000.0,
        )

        sqlite_app_db.release_vram(worker_id="worker:1", model_path="/models/a.onnx")

        remaining = sqlite_app_db.list_vram_promises()
        assert len(remaining) == 1
        assert remaining[0].worker_id == "worker:2"

    @pytest.mark.spec("20261221-061019-ml-workers-admit-model-execution-only-against-measured-or-conservative-r")
    @pytest.mark.unit
    def test_release_all_for_worker_removes_matching_end_to_end(self, sqlite_app_db: AppDb) -> None:
        for worker_id, model_path in (
            ("worker:1", "/models/a.onnx"),
            ("worker:1", "/models/b.onnx"),
            ("worker:2", "/models/c.onnx"),
        ):
            sqlite_app_db.promise_vram(
                worker_id=worker_id,
                pid=1,
                model_path=model_path,
                promised_mb=512.0,
                total_mb=8000.0,
                used_mb=1000.0,
            )

        sqlite_app_db.release_all_for_worker(worker_id="worker:1")

        remaining = sqlite_app_db.list_vram_promises()
        assert len(remaining) == 1
        assert remaining[0].worker_id == "worker:2"


# ══════════════════════════════════════════════════════════════════════════════
# AppDb — Worker Restart Policy Methods
# ══════════════════════════════════════════════════════════════════════════════


# ══════════════════════════════════════════════════════════════════════════════
# AppDb — Session Methods
# ══════════════════════════════════════════════════════════════════════════════


# ══════════════════════════════════════════════════════════════════════════════
# AppDb — Config/Meta Methods
# ══════════════════════════════════════════════════════════════════════════════


# ══════════════════════════════════════════════════════════════════════════════
# AppDb — Surface Tests
# ══════════════════════════════════════════════════════════════════════════════


# ══════════════════════════════════════════════════════════════════════════════
# AppDb — Maintenance Methods
# ══════════════════════════════════════════════════════════════════════════════
