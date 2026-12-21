"""The conversion record lives on the song row, and the 1.0 migration moves the old tags onto it.

Spec: what a file was before conversion and why to re-acquire it are two song columns
(``conversion_source``, ``reacquire_reason``), never tags; revision ``song_conversion_20261220``
moves existing ``nom:source`` / ``nom:reacquire`` tags into them, deletes the tags, and queues
written songs for one more write so the tags leave the files too.

"""

from __future__ import annotations

from pathlib import Path

import pytest
from alembic.config import Config as AlembicConfig
from sqlalchemy import create_engine, text

from alembic import command
from nomarr.helpers.constants.file_states import STATE_NOT_WRITTEN, STATE_WRITTEN
from nomarr.helpers.dataclasses.song_tag_dataclass import SongTagAssignment

ALEMBIC_INI = Path(__file__).resolve().parents[3] / "alembic.ini"

pytestmark = [pytest.mark.requires_database, pytest.mark.characterization]


def test_record_is_stored_listed_and_cleared_on_the_song(db, seed_data) -> None:
    # Spec: set, read, list by reason and clear the record without touching the song's tags.
    first, second = seed_data["song_identities"][:2]
    db.library.set_conversion(first, source="mp3 128k 44.1kHz", reacquire="mp3 under 224k")
    db.library.set_conversion(second, source="flac 16-bit 44.1kHz", reacquire=None)

    assert db.library.get_conversion(first) == ("mp3 128k 44.1kHz", "mp3 under 224k")
    # Spec: the songs with a record are listed in one read, so a restarted conversion can leave
    # out what an earlier run already did.
    assert db.library.list_assessed_paths(first.library) == {first.normalized_path, second.normalized_path}
    listed = db.library.list_reacquire(limit_per_reason=10)
    assert [(s.normalized_path, reason, source, total) for s, reason, source, total, _, _ in listed] == [
        (first.normalized_path, "mp3 under 224k", "mp3 128k 44.1kHz", 1)
    ]
    # Spec: the listing carries the song's file path and its title/artist/album, so the
    # re-acquire page needs no per-song lookups.
    song = db.library.get_song(first)
    assert song is not None
    shown = {t.name: t.value for t in db.library.list_tags_for_song(first) if t.namespace == "default"}
    assert listed[0][4] == song.path
    assert listed[0][5] == {k: str(shown.get(k, "")) for k in ("title", "artist", "album")}
    assert not [t for t in db.library.list_tags_for_song(first) if "source" in t.name or "reacquire" in t.name]

    assert db.library.clear_reacquire(first) is True
    assert db.library.clear_reacquire(first) is False
    assert db.library.get_conversion(first) == ("mp3 128k 44.1kHz", None)


def test_migration_moves_old_conversion_tags_onto_the_song(db, seed_data, run_alembic_migrations) -> None:
    # Spec: the old tags become column values, the tags are gone, and a written song is queued
    # for a write that clears them from its file. Set up in raw SQL: the app's model already has
    # the new columns, which the baseline schema lacks.
    song = seed_data["song_identities"][0]
    song_id = db._vector_repo._resolve_song_storage_id(song)
    db.library.replace_song_tags(
        song, [SongTagAssignment(name="nom:mood-strict", value="Happy", namespace="nom", source="nomarr")]
    )
    db._song_state_repo.remove_state_for_songs([song_id], STATE_NOT_WRITTEN)
    db._song_state_repo.assign_state(song_id, STATE_WRITTEN)
    cfg = AlembicConfig(str(ALEMBIC_INI))
    cfg.set_main_option("sqlalchemy.url", run_alembic_migrations)
    engine = create_engine(run_alembic_migrations)
    try:
        command.downgrade(cfg, "baseline_20260830")
        try:
            with engine.begin() as conn:
                for name, value in (("nom:source", "mp3 128k 44.1kHz"), ("nom:reacquire", "mp3 under 224k")):
                    tag_id = conn.execute(
                        text("INSERT INTO tags (namespace, name, value) VALUES ('nom', :n, :v) RETURNING id"),
                        {"n": name, "v": value},
                    ).scalar_one()
                    conn.execute(
                        text(
                            "INSERT INTO song_tags (song_id, tag_id, confidence, source, created_at)"
                            " VALUES (:s, :t, 1.0, 'nomarr', 0)"
                        ),
                        {"s": song_id, "t": tag_id},
                    )
        finally:
            command.upgrade(cfg, "head")
        with engine.connect() as conn:
            row = conn.execute(
                text("SELECT conversion_source, reacquire_reason FROM songs WHERE id = :id"), {"id": song_id}
            ).one()
    finally:
        engine.dispose()

    assert tuple(row) == ("mp3 128k 44.1kHz", "mp3 under 224k")
    assert {t.name for t in db.library.list_tags_for_song(song)} == {"nom:mood-strict"}
    states = db._song_state_repo.get_song_states(song_id)
    assert STATE_NOT_WRITTEN in states
    assert STATE_WRITTEN not in states
