"""Unit tests for ``nomarr.cli_bootstrap``."""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import MagicMock, patch

import pytest

from nomarr.cli_bootstrap import (
    get_config_service,
    get_database,
    get_keys_service,
    get_metadata_service,
)
from nomarr.persistence.db import Database

if TYPE_CHECKING:
    from pathlib import Path


class TestGetDatabase:
    """Tests for ``get_database()``."""

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_returns_database_instance(self) -> None:
        """get_database() returns a Database instance."""
        with patch("nomarr.cli_bootstrap.Database") as mock_db_cls:
            result = get_database()

        assert result is mock_db_cls.return_value

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_uses_pg_database_url_env_var(self) -> None:
        """get_database() passes PG_DATABASE_URL env var to Database constructor."""
        with (
            patch("nomarr.cli_bootstrap.Database") as mock_db_cls,
            patch.dict("os.environ", {"PG_DATABASE_URL": "postgresql://custom:url@host:5432/customdb"}),
        ):
            get_database()

        mock_db_cls.assert_called_once_with(url="postgresql://custom:url@host:5432/customdb")

    # Spec: `docker exec nomarr nom ...` reaches the server's database. The entrypoint copies the
    # Compose secret into the main process's environment only, so the CLI reads the secret file.
    @pytest.mark.unit
    @pytest.mark.mocked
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

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_uses_default_url_when_env_and_secret_missing(self, tmp_path: Path) -> None:
        """get_database() falls back to the local development URL with neither variable nor secret."""
        with (
            patch("nomarr.cli_bootstrap.Database") as mock_db_cls,
            patch.dict("os.environ", {}, clear=True),
            patch("nomarr.helpers.database_url_helper.SECRET_FILE", tmp_path / "absent"),
        ):
            get_database()

        mock_db_cls.assert_called_once_with(url="postgresql+psycopg2://nomarr:nomarr@localhost:5432/nomarr")


class TestGetConfigService:
    """Tests for ``get_config_service()``."""

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_returns_config_service_instance(self) -> None:
        """get_config_service() returns a ConfigService instance."""
        with patch("nomarr.cli_bootstrap.ConfigService") as mock_cls:
            result = get_config_service()

        assert result is mock_cls.return_value
        mock_cls.assert_called_once_with()


class TestGetKeysService:
    """Tests for ``get_keys_service()``."""

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_returns_key_management_service_with_injected_db(self) -> None:
        """get_keys_service() returns KeyFacade with injected Database."""
        mock_db = MagicMock(spec=Database)

        with (
            patch("nomarr.cli_bootstrap.get_database", return_value=mock_db),
            patch("nomarr.cli_bootstrap.KeyFacade") as mock_cls,
        ):
            result = get_keys_service()

        mock_cls.assert_called_once_with(mock_db)
        assert result is mock_cls.return_value


class TestGetMetadataService:
    """Tests for ``get_metadata_service()``."""

    @pytest.mark.unit
    @pytest.mark.mocked
    def test_returns_metadata_service_with_injected_db(self) -> None:
        """get_metadata_service() returns MetadataFacade with injected Database."""
        mock_db = MagicMock(spec=Database)

        with (
            patch("nomarr.cli_bootstrap.get_database", return_value=mock_db),
            patch("nomarr.cli_bootstrap.MetadataFacade") as mock_cls,
        ):
            result = get_metadata_service()

        mock_cls.assert_called_once_with(mock_db)
        assert result is mock_cls.return_value
