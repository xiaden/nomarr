"""Unit tests for ``nomarr.app`` — Application composition root.

Tests cover the unit-testable surface of ``Application`` without triggering
the heavy ``__init__`` (which opens a real PostgreSQL connection and validates
the environment). We bypass construction with ``object.__new__(Application)``
and manually set only the attributes each test needs.
"""

from __future__ import annotations

import logging
import os
from unittest.mock import MagicMock

# Ensure the module-level Application() construction in nomarr.app doesn't
# fail during import. The guard checks PYTEST_CURRENT_TEST, but that env var
# is only set by pytest *during* test execution, not at collection/import time.
# Setting it here lets the import succeed without a real PG_DATABASE_URL.
os.environ.setdefault("PYTEST_CURRENT_TEST", "tests/unit/test_app.py")

import pytest

from nomarr.app import Application, validate_environment

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_bare_application() -> Application:
    """Build an ``Application`` without running ``__init__``.

    ``Application.__init__`` calls ``validate_environment``, opens a real
    ``Database``, and runs database migrations — none of which we want in a
    unit test. ``object.__new__`` gives us an empty shell we can populate
    with only the attributes the method under test touches.
    """
    app = object.__new__(Application)
    app.services = {}
    app.worker_system = None
    app._running = False
    app._starting = False
    return app


# ===========================================================================
# validate_environment()
# ===========================================================================


class TestValidateEnvironment:
    """Tests for the module-level ``validate_environment`` function."""

    @pytest.mark.spec("20261221-073411-application-startup-exits-with-a-critical-message-when-pg-database-url-i")
    @pytest.mark.unit
    def test_passes_when_pg_database_url_is_set(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """No error when the required env var is present."""
        monkeypatch.setenv("PG_DATABASE_URL", "postgresql+psycopg2://u:p@h/db")
        validate_environment()  # Should not raise

    @pytest.mark.spec("20261221-073411-application-startup-exits-with-a-critical-message-when-pg-database-url-i")
    @pytest.mark.unit
    def test_exits_when_pg_database_url_missing(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Missing required env var triggers ``sys.exit(1)``."""
        monkeypatch.delenv("PG_DATABASE_URL", raising=False)
        mock_exit = MagicMock(side_effect=SystemExit(1))
        monkeypatch.setattr("sys.exit", mock_exit)

        with pytest.raises(SystemExit):
            validate_environment()

        mock_exit.assert_called_once_with(1)

    @pytest.mark.spec("20261221-073411-application-startup-exits-with-a-critical-message-when-pg-database-url-i")
    @pytest.mark.unit
    def test_exits_when_pg_database_url_empty(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """An empty string is treated as missing (``os.getenv`` returns ``""``)."""
        monkeypatch.setenv("PG_DATABASE_URL", "")
        mock_exit = MagicMock(side_effect=SystemExit(1))
        monkeypatch.setattr("sys.exit", mock_exit)

        with pytest.raises(SystemExit):
            validate_environment()

        mock_exit.assert_called_once_with(1)

    @pytest.mark.spec("20261221-073411-application-startup-exits-with-a-critical-message-when-pg-database-url-i")
    @pytest.mark.unit
    def test_logs_critical_with_missing_var_names(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ) -> None:
        """The critical log should name the missing variables."""
        monkeypatch.delenv("PG_DATABASE_URL", raising=False)
        monkeypatch.setattr("sys.exit", MagicMock(side_effect=SystemExit(1)))

        with caplog.at_level(logging.CRITICAL), pytest.raises(SystemExit):
            validate_environment()

        assert any("PG_DATABASE_URL" in record.message for record in caplog.records)


# ===========================================================================
# Application.register_service / get_service
# ===========================================================================


# ===========================================================================
# Application lifecycle: keyword-only health contract
# ===========================================================================
# The three stale health paths in app.py (startup ``starting``, post-start
# ``healthy``, and shutdown ``stopping``) must call the keyword-only
# ``AppDb.update_health(worker_id, *, status, last_seen)`` contract using ONLY
# status and last_seen — never the old positional-dict form or extra fields.
# The ``update_health`` facade itself is pinned keyword-only in
# tests/unit/persistence/api/test_app_db.py::test_update_health_delegates.


# ===========================================================================
# Application.is_running
# ===========================================================================


# ===========================================================================
# Application._on_tagger_worker_count_changed
# ===========================================================================


class TestApplicationWorkerCount:
    """Tests for the live config callback ``_on_tagger_worker_count_changed``."""

    @pytest.fixture
    def app_with_mocks(self) -> tuple[Application, MagicMock, MagicMock]:
        """Return an ``Application`` with mocked ``worker_system`` and ``_config_service``."""
        app = _make_bare_application()
        app.worker_system = MagicMock()
        app._config_service = MagicMock()
        return app, app.worker_system, app._config_service

    @pytest.mark.spec("20261221-073411-a-changed-tagger-worker-count-adds-or-removes-the-difference-while-nomar")
    @pytest.mark.unit
    def test_adds_workers_when_delta_positive(self, app_with_mocks: tuple[Application, MagicMock, MagicMock]) -> None:
        """When desired > current, ``add_workers(delta)`` is called."""
        app, worker_system, config_service = app_with_mocks
        config_service.get_worker_count.return_value = 5  # new desired
        worker_system.get_worker_count.return_value = 2  # current
        worker_system.worker_count = 2

        app._on_tagger_worker_count_changed("tagger_worker_count", 5)

        worker_system.add_workers.assert_called_once_with(3)
        worker_system.remove_workers.assert_not_called()

    @pytest.mark.spec("20261221-073411-a-changed-tagger-worker-count-adds-or-removes-the-difference-while-nomar")
    @pytest.mark.unit
    def test_removes_workers_when_delta_negative(
        self, app_with_mocks: tuple[Application, MagicMock, MagicMock]
    ) -> None:
        """When desired < current, ``remove_workers(abs(delta))`` is called."""
        app, worker_system, config_service = app_with_mocks
        config_service.get_worker_count.return_value = 1  # new desired
        worker_system.get_worker_count.return_value = 4  # current
        worker_system.worker_count = 4

        app._on_tagger_worker_count_changed("tagger_worker_count", 1)

        worker_system.remove_workers.assert_called_once_with(3)
        worker_system.add_workers.assert_not_called()

    @pytest.mark.spec("20261221-073411-a-changed-tagger-worker-count-adds-or-removes-the-difference-while-nomar")
    @pytest.mark.unit
    def test_noop_when_delta_zero(self, app_with_mocks: tuple[Application, MagicMock, MagicMock]) -> None:
        """When desired == current, neither add nor remove is called."""
        app, worker_system, config_service = app_with_mocks
        config_service.get_worker_count.return_value = 3
        worker_system.get_worker_count.return_value = 3
        worker_system.worker_count = 3

        app._on_tagger_worker_count_changed("tagger_worker_count", 3)

        worker_system.add_workers.assert_not_called()
        worker_system.remove_workers.assert_not_called()

    @pytest.mark.spec("20261221-073411-a-changed-tagger-worker-count-adds-or-removes-the-difference-while-nomar")
    @pytest.mark.unit
    def test_a_lower_setting_never_adds_workers_to_a_short_pool(
        self, app_with_mocks: tuple[Application, MagicMock, MagicMock]
    ) -> None:
        """Four were asked for and two are alive; lowering to three does not add one."""
        app, worker_system, config_service = app_with_mocks
        config_service.get_worker_count.return_value = 3
        worker_system.get_worker_count.return_value = 2
        worker_system.worker_count = 4

        app._on_tagger_worker_count_changed("tagger_worker_count", 3)

        worker_system.add_workers.assert_not_called()
        worker_system.remove_workers.assert_not_called()
        assert worker_system.worker_count == 3


class TestApplicationStopOrder:
    """The vibe backfill is told to stop before the analysis workers and awaited after them."""

    @pytest.mark.spec("20261223-060106-a-background-backfill-makes-the-vibe-vector-of-every-song-that-lacks-a-c")
    @pytest.mark.unit
    def test_the_backfill_is_signalled_then_the_workers_stopped_then_the_backfill_awaited(self) -> None:
        app = _make_bare_application()
        app._running = True
        app.db = MagicMock()
        calls = MagicMock()
        app.worker_system = calls.worker_system
        app.services["text_search_service"] = calls.text_search

        app.stop()

        names = [
            c[0]
            for c in calls.mock_calls
            if c[0] in ("text_search.signal_stop", "worker_system.stop_all_workers", "text_search.stop")
        ]
        assert names == ["text_search.signal_stop", "worker_system.stop_all_workers", "text_search.stop"]


class TestApplicationStopAfterFailedStart:
    """A start() that fails part-way still leaves a stoppable application."""

    @pytest.mark.spec("20261222-034755-shutdown-finishes-local-teardown-whether-or-not-the-database-is-reachabl")
    @pytest.mark.unit
    def test_stop_tears_down_what_a_failed_start_already_started(self) -> None:
        app = _make_bare_application()
        app._starting = True  # start() began and raised before it reached the running state
        app.db = MagicMock()
        app.worker_system = MagicMock()

        app.stop()

        app.worker_system.stop_all_workers.assert_called_once()
        assert app._starting is False


class TestApplicationStopsJobs:
    @pytest.mark.spec("20261223-194624-stopping-the-application-cancels-running-pipeline-jobs-before-it-stops-t")
    @pytest.mark.unit
    def test_running_pipeline_jobs_are_stopped_before_the_workers_and_a_failure_does_not_stop_teardown(self) -> None:
        app = _make_bare_application()
        app._running = True
        app.db = MagicMock()
        calls = MagicMock()
        calls.pipeline.stop_all_jobs.side_effect = RuntimeError("a conversion is still running")
        app.worker_system = calls.worker_system
        app.services["pipeline"] = calls.pipeline

        app.stop()

        names = [c[0] for c in calls.mock_calls if c[0] in ("pipeline.stop_all_jobs", "worker_system.stop_all_workers")]
        assert names == ["pipeline.stop_all_jobs", "worker_system.stop_all_workers"]
