"""The library reset lists every table that references one of its tables (no database needed)."""

from __future__ import annotations

import pytest

import nomarr.persistence.models  # noqa: F401  (registers every model on the metadata)
from nomarr.persistence.database.library_reset_repo import _RESET_TABLES
from nomarr.persistence.models.base import Base


@pytest.mark.spec("20261221-073410-the-library-data-reset-is-all-or-nothing")
@pytest.mark.unit
def test_every_table_referencing_a_reset_table_is_in_the_reset() -> None:
    """The reset TRUNCATEs without CASCADE, so a referencing table left out makes PostgreSQL refuse every clear."""
    reset = {t.name for t in _RESET_TABLES}
    missing = sorted(
        f"{table.name} -> {fk.column.table.name}"
        for table in Base.metadata.tables.values()
        if table.name not in reset
        for fk in table.foreign_keys
        if fk.column.table.name in reset
    )
    assert not missing, f"add these tables to _RESET_TABLES in library_reset_repo.py: {missing}"
