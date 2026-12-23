"""Batch hydration on real PostgreSQL: same rows as single hydration, and the worker's use of it.

``hydrate_songs_batch`` is set-based; ``hydrate_song`` is the reference. For awkward inputs the two
must leave identical rows (tags, tag order, namespaces, edges, durations, state axes, kept owner
tags). The worker tests run ``TagExtractionWorker`` against the real database with stubbed audio
extraction.
"""

from __future__ import annotations

import threading
import time
import uuid
from typing import TYPE_CHECKING, Any

import pytest
from sqlalchemy import event, text

from nomarr.components.library.library_song_state_comp import discover_next_file_needing_tags
from nomarr.components.workers.worker_discovery_comp import claim_file
from nomarr.helpers.constants.pipeline_states import WRITE_IN_PROGRESS
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.dto.hydration_dto import HydrateSongInput
from nomarr.helpers.time_helper import internal_s, now_ms
from nomarr.services.workers import tag_extraction_worker as worker_module

if TYPE_CHECKING:
    from collections.abc import Callable, Generator, Sequence

    from nomarr.persistence.db import Database

pytestmark = [pytest.mark.characterization, pytest.mark.requires_database]

_EQUALITY = pytest.mark.spec("20261223-084721-hydrating-songs-as-a-batch-leaves-the-same-rows-as-hydrating-each-song-a")
_WORKER = pytest.mark.spec("20261223-084721-the-tag-extraction-worker-hydrates-the-songs-it-extracted-together-in-bo")


class _World:
    """Libraries and songs created for one test, removed afterwards."""

    def __init__(self, db: Database, pg_engine: Any) -> None:
        self.db = db
        self.engine = pg_engine
        self.libraries: list[Library] = []
        self.suffixes: list[str] = []

    def library_with_songs(self, names: Sequence[str], *, tag_suffix: str = "") -> list[SongIdentity]:
        uid = uuid.uuid4().hex[:10]
        created = self.db.library.create_library(Library(name=f"Batch-{uid}", root_path=f"/tmp/batch-{uid}"))
        self.libraries.append(created)
        self.suffixes.append(tag_suffix)
        with self.engine.begin() as connection:
            library_id, library_uuid = connection.execute(
                text("SELECT id, library_uuid FROM libraries WHERE name = :name"), {"name": created.name}
            ).one()
            now = now_ms().value
            for name in names:
                connection.execute(
                    text(
                        "INSERT INTO songs (library_id, path, normalized_path, file_size, modified_time, created_at) "
                        "VALUES (:library_id, :path, :name, 1000, :now, :now)"
                    ),
                    {"library_id": library_id, "path": f"{created.root_path}/{name}", "name": name, "now": now},
                )
        identity = LibraryIdentity(library_uuid=str(library_uuid), name=created.name, root_path=created.root_path)
        songs = [SongIdentity(library=identity, normalized_path=name) for name in names]
        self.db.app.initialize_song_states(songs)
        return songs

    def sql(self, statement: str, **params: Any) -> list[Any]:
        with self.engine.begin() as connection:
            result = connection.execute(text(statement), params)
            return list(result.all()) if result.returns_rows else []

    def song_id(self, song: SongIdentity) -> int:
        return int(
            self.sql(
                "SELECT s.id FROM songs s JOIN libraries l ON l.id = s.library_id "
                "WHERE l.library_uuid = :u AND s.normalized_path = :p",
                u=song.library.library_uuid,
                p=song.normalized_path,
            )[0][0]
        )

    def tag_edge(self, song: SongIdentity, namespace: str, name: str, value: str, source: str) -> None:
        """Give a song an existing edge to a tag (created if missing)."""
        self.sql(
            "INSERT INTO tags (namespace, name, value) VALUES (:ns, :n, :v) ON CONFLICT DO NOTHING",
            ns=namespace,
            n=name,
            v=value,
        )
        self.sql(
            "INSERT INTO song_tags (song_id, tag_id, confidence, source, created_at) "
            "SELECT :sid, t.id, 1.0, :src, 1 FROM tags t WHERE t.namespace = :ns AND t.name = :n AND t.value = :v",
            sid=self.song_id(song),
            src=source,
            ns=namespace,
            n=name,
            v=value,
        )

    def set_duration(self, song: SongIdentity, seconds: float) -> None:
        self.sql("UPDATE songs SET duration_seconds = :d WHERE id = :id", d=seconds, id=self.song_id(song))

    def dump(self, song: SongIdentity, suffix: str) -> dict[str, Any]:
        """Everything hydration may have written for a song, with the run's tag suffix removed."""
        sid = self.song_id(song)
        edges = self.sql(
            "SELECT t.namespace, t.name, t.value, st.confidence, st.source, t.id FROM song_tags st "
            "JOIN tags t ON t.id = st.tag_id WHERE st.song_id = :sid ORDER BY st.id",
            sid=sid,
        )
        states = self.sql(
            "SELECT ss.name FROM song_state_assignments a JOIN song_states ss ON ss.id = a.state_id "
            "WHERE a.song_id = :sid ORDER BY ss.name",
            sid=sid,
        )
        duration = self.sql("SELECT duration_seconds FROM songs WHERE id = :id", id=sid)[0][0]
        return {
            "edges": [(r[0], r[1], r[2].removesuffix(suffix), r[3], r[4]) for r in edges],
            "tag_ids": [r[5] if r[2].endswith(suffix) else None for r in edges],  # new tags only
            "states": [r[0] for r in states],
            "duration": duration,
        }

    def cleanup(self) -> None:
        for library in self.libraries:
            self.db.library.remove_library(library)
        for suffix in self.suffixes:
            if suffix:
                self.sql("DELETE FROM tags WHERE value LIKE :p", p=f"%{suffix}")


@pytest.fixture
def world(db: Database, pg_engine: Any) -> Generator[_World]:
    w = _World(db, pg_engine)
    try:
        yield w
    finally:
        w.cleanup()


def _input(sfx: str, tags: dict[str, list[Any]], duration: float | None = None) -> HydrateSongInput:
    """A payload whose tag values carry the run's suffix, so each run creates its own new tags."""
    return HydrateSongInput(
        entity_tags={k: [f"{v}{sfx}" if isinstance(v, str) else v for v in vs] for k, vs in tags.items()},
        metadata_cache={},
        duration_seconds=duration,
    )


def _awkward_payloads() -> list[tuple[str, dict[str, list[Any]], float | None]]:
    return [
        ("plain", {"artist": ["Artist"], "album": ["Album"], "genre": ["rock"], "year": [1999]}, 123.4),
        ("dups", {"genre": ["rock", "rock", "Rock"], "artist": ["Twin", "Twin"]}, 10.0),
        ("multi", {"artist": ["A", "B", "C"], "artists": ["A", "B", "C"], "isrc": ["GBAAA0000001"]}, 61.0),
        ("empty", {}, None),
        ("empty-lists", {"genre": [], "artist": []}, 5.0),
        ("unicode", {"title": ["Ünïcødé 日本語 🎵 é/é"], "album": ['O\'Brien "x"; DROP TABLE tags;--']}, 1.5),
        ("shared-1", {"album": ["Shared New Album"], "label": ["Shared Label"], "title": ["Own One"]}, 7.0),
        ("shared-2", {"label": ["Shared Label"], "album": ["Shared New Album"], "title": ["Own Two"]}, 8.0),
        ("has-duration", {"genre": ["pop"]}, 200.0),
        ("keeps-owner", {"genre": ["pop"], "artist": ["Owner Test"]}, None),
        ("kept-edges", {}, 3.0),
        ("number-values", {"year": [2001, 2001.0], "genre": ["7"]}, None),
    ]


def _run_both_ways(
    world: _World, payloads: Sequence[tuple[str, dict[str, list[Any]], float | None]], order: Sequence[int]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Hydrate the same inputs one at a time in one pair of libraries and as one batch in another."""
    names = [p[0] for p in payloads]
    runs = []
    for mode in ("single", "batch"):
        sfx = f"|{mode}-{uuid.uuid4().hex[:8]}"
        half = len(names) // 2
        first = world.library_with_songs(names[:half], tag_suffix=sfx)
        second = world.library_with_songs(names[half:], tag_suffix=sfx)
        songs = first + second
        # The same starting rows in both runs: a stale duration, owner tags, and a user edge.
        world.set_duration(songs[names.index("has-duration")], 99.0)
        for key in ("keeps-owner", "kept-edges", "empty"):
            song = songs[names.index(key)]
            world.tag_edge(song, "nom", "nom:mood-strict", '["calm"]', "nomarr")
            world.tag_edge(song, "default", "genre", f"old{sfx}", "nomarr")
            world.tag_edge(song, "user", "mine", f"x{sfx}", "user")
        inputs = [(songs[i], _input(sfx, payloads[i][1], payloads[i][2])) for i in order]
        if mode == "single":
            for song, hydrate_input in inputs:
                world.db.library.songs.hydrate_song(song, hydrate_input)
        else:
            assert world.db.library.songs.hydrate_songs_batch(inputs, chunk_size=len(inputs)) == len(inputs)
        runs.append([world.dump(song, sfx) for song in songs])
    return runs[0], runs[1]


def _normalise_tag_ids(dumps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Tag ids differ between runs; their relative order (creation order) must not."""
    ranks = {tid: n for n, tid in enumerate(sorted({t for d in dumps for t in d["tag_ids"] if t is not None}))}
    return [{**d, "tag_ids": [ranks.get(t) for t in d["tag_ids"]]} for d in dumps]


@_EQUALITY
def test_batch_and_single_hydration_leave_identical_rows(world: _World) -> None:
    payloads = _awkward_payloads()
    single, batch = _run_both_ways(world, payloads, order=range(len(payloads)))

    for name, one, many in zip(
        (p[0] for p in payloads), _normalise_tag_ids(single), _normalise_tag_ids(batch), strict=True
    ):
        assert many == one, name
    # The reference itself did what the awkward inputs ask: owner tags kept, a stale duration kept.
    by_name = dict(zip((p[0] for p in payloads), single, strict=True))
    assert ("nom", "nom:mood-strict", '["calm"]', 1.0, "nomarr") in by_name["keeps-owner"]["edges"]
    assert by_name["has-duration"]["duration"] == 99.0
    assert "hydrated" in by_name["plain"]["states"]
    assert "not_hydrated" not in by_name["plain"]["states"]


@_EQUALITY
def test_a_song_repeated_in_a_batch_ends_as_it_does_hydrated_twice_in_a_row(world: _World) -> None:
    payloads = _awkward_payloads()
    # "plain" twice with different tags in between: build the repeat by reusing the song with another payload.
    names = [p[0] for p in payloads]
    plain, shared = names.index("plain"), names.index("shared-1")
    runs = []
    for mode in ("single", "batch"):
        sfx = f"|{mode}-{uuid.uuid4().hex[:8]}"
        songs = world.library_with_songs(["a", "b"], tag_suffix=sfx)
        first = _input(sfx, payloads[plain][1], 11.0)
        second = _input(sfx, payloads[shared][1], 22.0)
        empty = _input(sfx, {}, None)
        inputs = [(songs[0], first), (songs[0], second), (songs[1], first), (songs[1], empty)]
        if mode == "single":
            for song, hydrate_input in inputs:
                world.db.library.songs.hydrate_song(song, hydrate_input)
        else:
            assert world.db.library.songs.hydrate_songs_batch(inputs, chunk_size=len(inputs)) == len(inputs)
        runs.append(_normalise_tag_ids([world.dump(song, sfx) for song in songs]))
    assert runs[1] == runs[0]


def _stub_extraction(monkeypatch: pytest.MonkeyPatch, payloads: dict[str, HydrateSongInput]) -> None:
    monkeypatch.setattr(worker_module, "_extract_hydrate_input", lambda _db, song: payloads[song.normalized_path])


def _run_worker(worker: worker_module.TagExtractionWorker, done: Callable[[], bool], timeout_s: float = 60.0) -> None:
    worker.start()
    deadline = internal_s().value + timeout_s
    try:
        while internal_s().value < deadline and not done():
            time.sleep(0.05)
    finally:
        worker.stop()
        worker.join(30)
    assert not worker.is_alive()


def _states(world: _World, songs: Sequence[SongIdentity]) -> dict[str, set[str]]:
    return {s.normalized_path: set(world.dump(s, "")["states"]) for s in songs}


@_WORKER
def test_the_worker_hydrates_songs_in_batches_and_releases_every_claim(
    world: _World, db: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    names = [f"s{n:02d}.flac" for n in range(25)]
    songs = world.library_with_songs(names)
    _stub_extraction(monkeypatch, {n: _input("", {"genre": ["rock"], "title": [n]}, 1.0) for n in names})
    monkeypatch.setattr(worker_module, "TAG_HYDRATION_BATCH_SIZE", 10)
    monkeypatch.setattr(worker_module, "TAG_HYDRATION_BATCH_MAX_WAIT_S", 600.0)  # only the size ends a batch here
    batches: list[int] = []
    real_batch = db.library.songs.hydrate_songs_batch
    held_by_others: list[bool] = []

    def spy(inputs: Sequence[Any], *, chunk_size: int) -> int:
        batches.append(len(inputs))
        # While the batch is in hand its songs cannot be claimed or discovered by another worker.
        held_by_others.extend(claim_file(db, song, "intruder") for song, _ in inputs)
        found = discover_next_file_needing_tags(db, exclude_claimed=True)
        held_by_others.append(found is not None and found.identity in {s for s, _ in inputs})
        return real_batch(inputs, chunk_size=chunk_size)

    monkeypatch.setattr(db.library.songs, "hydrate_songs_batch", spy)
    worker = worker_module.TagExtractionWorker(db, worker_id=f"w-{uuid.uuid4().hex[:6]}")
    _run_worker(worker, lambda: all("hydrated" in s for s in _states(world, songs).values()))

    assert sum(batches) == 25
    assert max(batches) <= 10
    assert len(batches) == 3  # 25 songs at 10 per batch: 10 + 10 + 5 (nothing more claimable)
    assert not any(held_by_others)
    claims = world.sql("SELECT count(*) FROM worker_claims WHERE worker_id LIKE 'w-%' OR worker_id = 'intruder'")
    assert claims[0][0] == 0
    assert all("not_hydrated" not in s and "errored" not in s for s in _states(world, songs).values())


@_WORKER
def test_one_unhydratable_song_does_not_cost_its_neighbours(
    world: _World, db: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    names = [f"b{n}.flac" for n in range(6)]
    songs = world.library_with_songs(names)
    payloads = {n: _input("", {"title": [n]}, 1.0) for n in names}
    payloads["b3.flac"] = HydrateSongInput(entity_tags={"title": ["a\x00nul"]}, metadata_cache={}, duration_seconds=1.0)
    _stub_extraction(monkeypatch, payloads)
    worker = worker_module.TagExtractionWorker(db, worker_id=f"w-{uuid.uuid4().hex[:6]}")

    def settled() -> bool:
        return all(("hydrated" in s) or ("errored" in s) for s in _states(world, songs).values())

    _run_worker(worker, settled)

    states = _states(world, songs)
    assert "errored" in states["b3.flac"]
    assert "not_hydrated" in states["b3.flac"]
    assert all("hydrated" in states[n] and "errored" not in states[n] for n in names if n != "b3.flac")
    assert world.sql("SELECT count(*) FROM worker_claims WHERE worker_id LIKE 'w-%'")[0][0] == 0


@_WORKER
def test_a_tag_write_defers_hydration_without_errors_and_hydrates_when_it_ends(
    world: _World, db: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    names = [f"c{n}.flac" for n in range(5)]
    songs = world.library_with_songs(names)
    library_id = world.sql("SELECT id FROM libraries WHERE library_uuid = :u", u=songs[0].library.library_uuid)[0][0]
    world.sql(
        "INSERT INTO pipeline_states (library_id, state_key, state_data, updated_at) "
        "VALUES (:id, 'tag_write_state', CAST(:data AS jsonb), 1)",
        id=library_id,
        data=f'{{"state": "{WRITE_IN_PROGRESS}"}}',
    )
    _stub_extraction(monkeypatch, {n: _input("", {"title": [n]}, 1.0) for n in names})
    monkeypatch.setattr(worker_module, "HYDRATION_DEFER_INITIAL_S", 0.05)
    monkeypatch.setattr(worker_module, "HYDRATION_DEFER_MAX_S", 0.2)
    worker = worker_module.TagExtractionWorker(db, worker_id=f"w-{uuid.uuid4().hex[:6]}")
    worker.start()
    try:
        deadline = internal_s().value + 30
        while worker._deferral_started is None and internal_s().value < deadline:
            time.sleep(0.02)
        assert worker._deferral_started is not None
        time.sleep(0.3)  # several refusals
        refused = _states(world, songs)
        assert all("not_hydrated" in s and "errored" not in s for s in refused.values())
        assert world.sql("SELECT count(*) FROM worker_claims WHERE worker_id LIKE 'w-%'")[0][0] <= 1  # only a probe
        world.sql("DELETE FROM pipeline_states WHERE library_id = :id", id=library_id)
        deadline = internal_s().value + 30
        while internal_s().value < deadline and not all("hydrated" in s for s in _states(world, songs).values()):
            time.sleep(0.05)
    finally:
        worker.stop()
        worker.join(30)
    assert all("hydrated" in s and "errored" not in s for s in _states(world, songs).values())
    assert world.sql("SELECT count(*) FROM worker_claims WHERE worker_id LIKE 'w-%'")[0][0] == 0


@_WORKER
def test_hydration_statements_grow_with_batches_not_songs(
    world: _World, db: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    names = [f"d{n:02d}.flac" for n in range(60)]
    songs = world.library_with_songs(names)
    _stub_extraction(
        monkeypatch, {n: _input("", {"genre": ["rock"], "title": [n], "album": ["Al"]}, 2.0) for n in names}
    )
    monkeypatch.setattr(worker_module, "TAG_HYDRATION_BATCH_SIZE", 30)
    monkeypatch.setattr(worker_module, "TAG_HYDRATION_BATCH_MAX_WAIT_S", 600.0)  # only the size ends a batch here
    counting = threading.local()
    statements: list[str] = []

    @event.listens_for(db._pg_engine, "before_cursor_execute")
    def _count(_conn: Any, _cursor: Any, statement: str, *_a: Any) -> None:
        if getattr(counting, "on", False):
            statements.append(statement)

    for method in ("hydrate_songs_batch", "hydrate_song"):
        real = getattr(db.library.songs, method)

        def counted(*args: Any, _real: Callable[..., Any] = real, **kwargs: Any) -> Any:
            counting.on = True
            try:
                return _real(*args, **kwargs)
            finally:
                counting.on = False

        monkeypatch.setattr(db.library.songs, method, counted)
    worker = worker_module.TagExtractionWorker(db, worker_id=f"w-{uuid.uuid4().hex[:6]}")
    try:
        _run_worker(worker, lambda: all("hydrated" in s for s in _states(world, songs).values()))
    finally:
        event.remove(db._pg_engine, "before_cursor_execute", _count)

    # One song alone costs about 18 statements (locator, tags, edges, duration, state, savepoints);
    # a batch costs the same 18 whatever its size, so 60 songs in two batches stay under one per song.
    assert len(statements) < len(names)
