"""Unit tests for ``nomarr.app`` — Application composition root.

Tests cover the unit-testable surface of ``Application`` without triggering
the heavy ``__init__`` (which opens a real PostgreSQL connection and validates
the environment). We bypass construction with ``object.__new__(Application)``
and manually set only the attributes each test needs.
"""

from __future__ import annotations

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

    @pytest.mark.spec("20261225-230619-nomarr-refuses-to-start-when-its-configuration-database-is-not-configure")
    @pytest.mark.proves(
        "if the database is not configured or cannot be reached, Nomarr refuses to start instead of running on file or environment values"
    )
    @pytest.mark.unit
    def test_exits_when_pg_database_url_missing(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Missing required env var triggers ``sys.exit(1)``."""
        monkeypatch.delenv("PG_DATABASE_URL", raising=False)
        mock_exit = MagicMock(side_effect=SystemExit(1))
        monkeypatch.setattr("sys.exit", mock_exit)

        with pytest.raises(SystemExit):
            validate_environment()

        mock_exit.assert_called_once_with(1)

    @pytest.mark.spec("20261225-230619-nomarr-refuses-to-start-when-its-configuration-database-is-not-configure")
    @pytest.mark.proves(
        "if the database is not configured or cannot be reached, Nomarr refuses to start instead of running on file or environment values"
    )
    @pytest.mark.unit
    def test_exits_when_pg_database_url_empty(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """An empty string is treated as missing (``os.getenv`` returns ``""``)."""
        monkeypatch.setenv("PG_DATABASE_URL", "")
        mock_exit = MagicMock(side_effect=SystemExit(1))
        monkeypatch.setattr("sys.exit", mock_exit)

        with pytest.raises(SystemExit):
            validate_environment()

        mock_exit.assert_called_once_with(1)


# ===========================================================================
# Application._on_tagger_worker_count_changed
# ===========================================================================


class TestApplicationWorkerCount:
    """Tests for the live config callback ``_on_tagger_worker_count_changed``."""

    @pytest.mark.spec("20261224-131634-analysis-keeps-running-unattended-with-as-many-workers-as-the-machine-ha")
    @pytest.mark.proves(
        "The number of workers follows the free memory and cores, up to the limit the user set, and a new limit takes effect at once."
    )
    @pytest.mark.unit
    @pytest.mark.parametrize("limit", [3, None])
    def test_a_changed_setting_reaches_the_running_pool(self, limit: int | None) -> None:
        """The pool gets the setting as the config service reads it (clamped, None when empty)."""
        app = _make_bare_application()
        app.worker_system = MagicMock()
        app._config_service = MagicMock()
        app._config_service.get_worker_limit.return_value = limit

        app._on_tagger_worker_count_changed("tagger_worker_count", "ignored")

        app.worker_system.set_worker_limit.assert_called_once_with(limit)


class TestApplicationStopAfterFailedStart:
    """A start() that fails part-way still leaves a stoppable application."""

    @pytest.mark.spec("20261222-034755-shutdown-finishes-local-teardown-whether-or-not-the-database-is-reachabl")
    @pytest.mark.proves(
        "Watchers, workers, jobs and monitors are told to stop and are waited for only a bounded time, before the database bookkeeping."
    )
    @pytest.mark.unit
    def test_stop_tears_down_what_a_failed_start_already_started(self) -> None:
        app = _make_bare_application()
        app._starting = True  # start() began and raised before it reached the running state
        app.db = MagicMock()
        app.worker_system = MagicMock()

        app.stop()

        app.worker_system.stop_all_workers.assert_called_once()
        assert app._starting is False

    @pytest.mark.spec("20261222-034755-shutdown-finishes-local-teardown-whether-or-not-the-database-is-reachabl")
    @pytest.mark.proves("A failure during any of it is logged and the shutdown or restart completes.")
    @pytest.mark.unit
    @pytest.mark.parametrize("broken", ["file_watcher.stop_all", "tag_worker.stop", "text_search.signal_stop"])
    def test_a_part_that_fails_to_stop_does_not_keep_the_others_running(self, broken: str) -> None:
        app = _make_bare_application()
        app._running = True
        app.db = MagicMock()
        calls = MagicMock()
        part, method = broken.split(".")
        getattr(getattr(calls, part), method).side_effect = RuntimeError("will not stop")
        app.worker_system = calls.worker_system
        app.services.update(
            file_watcher=calls.file_watcher,
            tag_worker=calls.tag_worker,
            text_search_service=calls.text_search,
            info=calls.info,
        )

        app.stop()

        calls.worker_system.stop_all_workers.assert_called_once()
        calls.info.stop.assert_called_once()
        app.db.app.truncate_health.assert_called_once()
        assert app.is_running() is False


class TestApplicationStopsJobs:
    @pytest.mark.spec("20261222-034755-shutdown-finishes-local-teardown-whether-or-not-the-database-is-reachabl")
    @pytest.mark.proves("A failure during any of it is logged and the shutdown or restart completes.")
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
