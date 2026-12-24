"""Evidence for db_guard: tests refuse any database not named ``*_test``.

Fixtures delete every library, so they must never reach a live database.
"""

from __future__ import annotations

import pytest

from .db_guard import NotATestDatabaseError, require_test_database


@pytest.mark.spec("20261221-073410-test-fixtures-that-delete-data-refuse-to-run-against-any-database-not-na")
@pytest.mark.unit
@pytest.mark.parametrize("name", ["nomarr", "nomarr_research", "postgres", "test_nomarr", ""])
@pytest.mark.proves("refuses a database URL whose name does not end in _test")
def test_a_live_or_unnamed_database_is_refused(name: str) -> None:
    with pytest.raises(NotATestDatabaseError, match="refusing"):
        require_test_database(f"postgresql+psycopg2://u:p@db:5432/{name}")


@pytest.mark.spec("20261221-073410-test-fixtures-that-delete-data-refuse-to-run-against-any-database-not-na")
@pytest.mark.unit
@pytest.mark.proves("and accepts nomarr_test, so a test cannot delete libraries")
def test_a_disposable_database_is_accepted() -> None:
    url = "postgresql+psycopg2://u:p@localhost:33055/nomarr_test"
    assert require_test_database(url) == url
