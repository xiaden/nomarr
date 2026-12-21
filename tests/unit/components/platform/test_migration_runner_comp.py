"""Tests for migration_runner_comp.py."""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import MagicMock, patch

import pytest

from nomarr.components.platform.migration_runner_comp import (
    MigrationError,
    apply_migration,
    check_duplicate_versions,
    discover_migrations,
)

if TYPE_CHECKING:
    from pathlib import Path
    from types import ModuleType


def _make_migration_module(version: str, description: str = "Test migration") -> MagicMock:
    """Return a mock module with all required migration attributes."""
    m = MagicMock()
    m.MIGRATION_VERSION = version
    m.DESCRIPTION = description
    m.upgrade = MagicMock()
    return m


class TestDiscoverMigrations:
    """Tests for discover_migrations()."""

    @pytest.mark.spec("20261221-061019-postgresql-schema-evolution-is-authoritative-and-legacy-migrations-are-n")
    @pytest.mark.unit
    def test_raises_migration_error_on_invalid_module(self, tmp_path: Path) -> None:
        """MigrationError raised when a module is missing MIGRATION_VERSION."""
        (tmp_path / "V001_bad.py").write_text("")
        bad_module = MagicMock(spec=["DESCRIPTION", "upgrade"])
        bad_module.DESCRIPTION = "Missing version"
        bad_module.upgrade = MagicMock()

        with (
            patch("nomarr.components.platform.migration_runner_comp.MIGRATIONS_DIR", tmp_path),
            patch(
                "nomarr.components.platform.migration_runner_comp.importlib.import_module",
                return_value=bad_module,
            ),
            pytest.raises(MigrationError, match="missing required attribute"),
        ):
            discover_migrations()


class TestCheckDuplicateVersions:
    """Tests for check_duplicate_versions()."""

    @pytest.mark.spec("20261221-061019-postgresql-schema-evolution-is-authoritative-and-legacy-migrations-are-n")
    @pytest.mark.unit
    def test_raises_on_duplicate_migration_version(self) -> None:
        """MigrationError raised when two migrations share the same MIGRATION_VERSION."""
        mod_a = _make_migration_module("1.0.0")
        mod_b = _make_migration_module("1.0.0")
        migrations: list[tuple[str, ModuleType]] = [("V001_a", mod_a), ("V001_b", mod_b)]  # type: ignore[assignment]

        with pytest.raises(MigrationError, match="Duplicate MIGRATION_VERSION"):
            check_duplicate_versions(migrations)


class TestApplyMigration:
    """Tests for apply_migration()."""

    @pytest.mark.spec("20261221-061019-postgresql-schema-evolution-is-authoritative-and-legacy-migrations-are-n")
    @pytest.mark.unit
    def test_calls_module_upgrade_with_raw_db(self) -> None:
        """apply_migration tracks the migration without calling legacy upgrade()."""
        module = _make_migration_module("1.0.0")
        db = MagicMock()

        apply_migration("V001_test", module, db)

        # Legacy upgrade() is no longer called — Alembic handles PG migrations
        module.upgrade.assert_not_called()
