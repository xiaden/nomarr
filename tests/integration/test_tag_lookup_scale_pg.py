"""A full Apply chunk's tag identities resolve on real PostgreSQL inside the production statement timeout.

The failure was Postgres planning one OR arm per
identity (about 22,000 for a 1,000-song chunk with 22 head-score names) past the 30 s
``statement_timeout`` that ``pg_engine`` sets for every Nomarr connection.
"""

from __future__ import annotations

import os
import uuid

import pytest
from characterization.db_guard import require_test_database
from sqlalchemy import create_engine, delete, text
from sqlalchemy.orm import Session

from nomarr.persistence.database.tag_repo import TagRepository
from nomarr.persistence.models.tag import Tag

_PG_URL = os.environ.get("NOMARR_TEST_DATABASE_URL")

pytestmark = [
    pytest.mark.integration,
    pytest.mark.requires_database,
    pytest.mark.skipif(not _PG_URL, reason="requires a live PostgreSQL server via NOMARR_TEST_DATABASE_URL"),
    pytest.mark.spec("20261222-084702-a-batch-of-tag-identities-is-resolved-in-one-query-with-one-condition-pe"),
]

#: Head-score names in one Apply chunk (11 heads, two outputs each).
_NAMES = 22
#: Songs in one Apply chunk.
_SONGS = 1000


@pytest.fixture
def session():
    engine = create_engine(require_test_database(_PG_URL or ""), future=True)
    with Session(engine) as s:
        yield s
    engine.dispose()


@pytest.mark.proves(
    "A full calibration Apply chunk (1,000 songs, 22 head-score names, about 22,000 identities) resolves inside the 30 s statement timeout"
)
def test_a_full_chunk_of_identities_resolves_inside_the_statement_timeout(session) -> None:
    prefix = f"nom:scale-{uuid.uuid4().hex[:8]}"
    rows = [
        {"namespace": "nom", "name": f"{prefix}-{n}", "value": f"0.{song:04d}"}
        for n in range(_NAMES)
        for song in range(_SONGS)
    ]
    absent = [{"namespace": "nom", "name": f"{prefix}-absent", "value": str(i)} for i in range(500)]
    repo = TagRepository(session)
    try:
        session.execute(text("SET statement_timeout = '30s'"))
        created = repo.get_or_create_tags_batch(rows)
        session.commit()

        session.execute(text("SET statement_timeout = '30s'"))
        again = repo.get_or_create_tags_batch(rows)
        found = repo.get_tag_ids_by_identities(rows + absent)

        assert len(created) == _NAMES * _SONGS
        assert again == created
        assert found == created
    finally:
        session.rollback()
        session.execute(delete(Tag).where(Tag.name.like(f"{prefix}-%")))
        session.commit()
