"""Unit tests for ``nomarr.cli_bootstrap``."""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import patch

import pytest

from nomarr.cli_bootstrap import (
    get_database,
)

if TYPE_CHECKING:
    from pathlib import Path


class TestGetDatabase:
    """Tests for ``get_database()``."""

    @pytest.mark.spec("20261221-073411-the-cli-reaches-the-database-through-pg-database-url-then-the-secret-fil")
    @pytest.mark.unit
    @pytest.mark.mocked
    @pytest.mark.proves("The CLI reaches the server's database through PG_DATABASE_URL when set")
    def test_uses_pg_database_url_env_var(self, tmp_path: Path) -> None:
        """PG_DATABASE_URL wins over the secret file when both are present."""
        secret = tmp_path / "PG_DATABASE_URL"
        secret.write_text("postgresql://from:secret@nomarr-postgres:5432/nomarr\n", encoding="utf-8")
        with (
            patch("nomarr.cli_bootstrap.Database") as mock_db_cls,
            patch.dict("os.environ", {"PG_DATABASE_URL": "postgresql://custom:url@host:5432/customdb"}),
            patch("nomarr.helpers.database_url_helper.SECRET_FILE", secret),
        ):
            get_database()

        mock_db_cls.assert_called_once_with(url="postgresql://custom:url@host:5432/customdb")

    # Spec: `docker exec nomarr nom ...` reaches the server's database. The entrypoint copies the
    # Compose secret into the main process's environment only, so the CLI reads the secret file.
    @pytest.mark.spec("20261221-073411-the-cli-reaches-the-database-through-pg-database-url-then-the-secret-fil")
    @pytest.mark.unit
    @pytest.mark.mocked
    @pytest.mark.proves("otherwise the /run/secrets/PG_DATABASE_URL file")
    def test_reads_compose_secret_when_env_not_set(self, tmp_path: Path) -> None:
        """get_database() reads /run/secrets/PG_DATABASE_URL when the variable is unset."""
        secret = tmp_path / "PG_DATABASE_URL"
        secret.write_text("postgresql://from:secret@nomarr-postgres:5432/nomarr\n", encoding="utf-8")
        with (
            patch("nomarr.cli_bootstrap.Database") as mock_db_cls,
            patch.dict("os.environ", {}, clear=True),
            patch("nomarr.helpers.database_url_helper.SECRET_FILE", secret),
        ):
            get_database()

        mock_db_cls.assert_called_once_with(url="postgresql://from:secret@nomarr-postgres:5432/nomarr")

    @pytest.mark.spec("20261221-073411-the-cli-reaches-the-database-through-pg-database-url-then-the-secret-fil")
    @pytest.mark.unit
    @pytest.mark.mocked
    @pytest.mark.proves("otherwise postgresql+psycopg2://nomarr:nomarr@localhost:5432/nomarr")
    def test_uses_default_url_when_env_and_secret_missing(self, tmp_path: Path) -> None:
        """get_database() falls back to the local development URL with neither variable nor secret."""
        with (
            patch("nomarr.cli_bootstrap.Database") as mock_db_cls,
            patch.dict("os.environ", {}, clear=True),
            patch("nomarr.helpers.database_url_helper.SECRET_FILE", tmp_path / "absent"),
        ):
            get_database()

        mock_db_cls.assert_called_once_with(url="postgresql+psycopg2://nomarr:nomarr@localhost:5432/nomarr")
