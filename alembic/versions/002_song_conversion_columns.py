"""Conversion record on the song row, not in tags.

``songs.conversion_source`` (what the file was before Nomarr converted it) and
``songs.reacquire_reason`` (why the song should be re-acquired) replace the
``nom:source`` and ``nom:reacquire`` tags. Those tags were Nomarr's own
bookkeeping, never facts about the music, so they leave the tag tables and,
through one more tag write, the files.

The first revision after the flat pre-1.0 baseline: from 1.0 on, schema changes
are stacked revisions, so existing databases upgrade in place.

Revision ID: song_conversion_20261220
Revises: baseline_20260830
Create Date: 2026-12-20 00:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "song_conversion_20261220"
down_revision: str | None = "baseline_20260830"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_OLD_TAGS = "('nom:source', 'nom:reacquire')"


def upgrade() -> None:
    op.add_column("songs", sa.Column("conversion_source", sa.String(length=255), nullable=True))
    op.add_column("songs", sa.Column("reacquire_reason", sa.String(length=255), nullable=True))
    op.create_index("ix_songs_reacquire_reason", "songs", ["reacquire_reason"])

    for column, name in (("conversion_source", "nom:source"), ("reacquire_reason", "nom:reacquire")):
        op.execute(
            f"""
            UPDATE songs s SET {column} = t.value
            FROM song_tags st JOIN tags t ON t.id = st.tag_id
            WHERE st.song_id = s.id AND t.namespace = 'nom' AND t.name = '{name}'
            """
        )

    # Songs whose files may hold the old tags: one more write clears them (the writer
    # replaces the whole nom namespace).
    op.execute(
        f"""
        UPDATE song_state_assignments a
        SET state_id = (SELECT id FROM song_states WHERE name = 'not_written')
        WHERE a.state_id = (SELECT id FROM song_states WHERE name = 'written')
          AND a.song_id IN (
            SELECT st.song_id FROM song_tags st JOIN tags t ON t.id = st.tag_id
            WHERE t.namespace = 'nom' AND t.name IN {_OLD_TAGS}
          )
        """
    )
    op.execute(f"DELETE FROM tags WHERE namespace = 'nom' AND name IN {_OLD_TAGS}")


def downgrade() -> None:
    op.drop_index("ix_songs_reacquire_reason", table_name="songs")
    op.drop_column("songs", "reacquire_reason")
    op.drop_column("songs", "conversion_source")
