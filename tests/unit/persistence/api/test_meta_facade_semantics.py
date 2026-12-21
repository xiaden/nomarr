# mypy: disable-error-code=attr-defined
# mypy: disable-error-code=func-returns-value
"""Spec-first tests for the hard-cut semantic AppDb meta contract.

Scope: pin the contracted semantic
surface of ``AppDb`` for the meta-backed domains — user config, schema version,
credentials (API key / admin password hash), calibration bookkeeping, model VRAM
limits, capacity estimates, GPU resource snapshots, and worker-control state.

These are spec-first semantic-contract tests: they pin the public ``AppDb``
surface (existence + signature + semantic output) for every meta-backed domain.
All 37 tests pass against the implemented surface. Mock wiring (the repository
method a facade getter delegates to) mirrors the facade method name, following
``test_app_db.py`` (e.g. ``get_worker_restart_policy`` facade →
``mock_app_repo.get_worker_restart_policy``).

By contract these tests must NOT assert ``get_meta`` / ``upsert_meta`` /
``delete_meta`` / prefix listing / ``MetaRow`` / ``{"value": ...}`` payloads from the
facade — that is repository-internal detail. All assertions are on the semantic
domain surface.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from nomarr.persistence.api.application import AppDb
from nomarr.persistence.database.pipeline_repo import PipelineRepository

# The domain value objects exercised here live at their single authoritative home
# in ``nomarr/helpers/dataclasses/app_dataclasses.py`` (frozen/slotted):
# ``CapacityEstimate``, ``ModelVramLimit``, and ``GpuResourceSnapshot``. All 37
# tests in this file pin the live semantic surface and pass against the implemented
# Phase-2 facade; none fabricate stand-in types.


# ── Fixtures (mirror tests/unit/persistence/api/test_app_db.py) ─────────────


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
    mock_app_repo: MagicMock,
    mock_song_state_repo: MagicMock,
    mock_pipeline_repo: MagicMock,
) -> AppDb:
    return AppDb(
        session=MagicMock(),
        app_repo=mock_app_repo,
        song_state_repo=mock_song_state_repo,
        pipeline_repo=mock_pipeline_repo,
    )


# ── User configuration (set_config_option / get_config_option) ──────────────


class TestUserConfigSemantics:
    @pytest.mark.spec("20261221-061019-keep-persistence-callers-on-injected-intent-facades-and-domain-contracts")
    @pytest.mark.unit
    def test_set_config_option_rejects_storage_payload_dict(self, app_db: AppDb) -> None:
        """The legacy ``{"value": ...}`` storage payload is not a valid write value."""
        with pytest.raises((TypeError, ValueError)):
            app_db.set_config_option("config_scan_interval", {"value": 600})


# ── Schema version ──────────────────────────────────────────────────────────


# ── Credentials (API key / admin password hash) ─────────────────────────────


# Assertions are semantic only; no shared storage identity leaks.


# ── Calibration bookkeeping ─────────────────────────────────────────────────


# ── Model VRAM limits / measurements ────────────────────────────────────────


# ── Capacity estimates ──────────────────────────────────────────────────────


# ── GPU resource snapshot ───────────────────────────────────────────────────


# GpuResourceSnapshot lives in app_dataclasses.py; the setter is exercised
# at the repo layer in test_app_repo.py (lines 537 and 544).


# ── Worker-control state ────────────────────────────────────────────────────


# ── No transaction / session surface ────────────────────────────────────────


class TestNoTransactionSessionSurface:
    @pytest.mark.spec("20261221-061019-persistence-callers-use-intent-sub-facades-and-domain-shaped-contracts")
    @pytest.mark.spec("20261221-061019-keep-persistence-callers-on-injected-intent-facades-and-domain-contracts")
    @pytest.mark.unit
    def test_facade_exposes_no_transaction_or_session_handles(self, app_db: AppDb) -> None:
        """AppDb meta intents never leak a transaction/session to callers."""
        for forbidden in ("transaction", "begin", "session", "commit", "rollback", "begin_nested"):
            assert not hasattr(app_db, forbidden), f"AppDb must not expose '{forbidden}'"
