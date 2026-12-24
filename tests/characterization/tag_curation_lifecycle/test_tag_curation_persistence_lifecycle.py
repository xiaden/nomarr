"""Persistence-backed lifecycle tests for tag-curation *natural* identity.

System under test: the natural facade (``db.library.*``) and the curation
service (``TaggingFacade``) against a **real migrated PostgreSQL**. These
tests prove that public tag identity is the complete ``(namespace, name,
value)`` TagRef (never the storage primary key), that relinking is atomic and
duplicate-safe, that concurrent curation is safe or deterministically rejected,
and that identity stays stable across fresh sessions, pagination and rename,
per the tag-curation lifecycle contract.

These are persistence/integration tests (marker ``requires_database``); they
run in the ``database-tests`` CI tier. Locally they run against a bootstrapped
PostgreSQL 17 via ``NOMARR_TEST_DATABASE_URL`` (see ``conftest.py``).
"""

from __future__ import annotations

import threading
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock

import pytest
from sqlalchemy import create_engine, text

from nomarr.facades.tagging import TaggingFacade
from nomarr.facades.tagging.config import TaggingFacadeConfig
from nomarr.helpers.constants.file_states import (
    STATE_NOT_HYDRATED,
    STATE_PROCESSED,
    STATE_TAGS_CURRENT,
    STATE_WRITTEN,
)
from nomarr.helpers.dataclasses.library_dataclass import Library
from nomarr.helpers.dataclasses.song_command_dataclass import (
    LibraryIdentity,
    SongIdentity,
    SongScanUpdate,
    SongUpsertInput,
)
from nomarr.helpers.dataclasses.song_tag_dataclass import SongTagAssignment, TagRef
from nomarr.helpers.song_locator_codec import encode_song_locator
from nomarr.helpers.tag_handle_codec import decode_tag_handle, encode_tag_handle
from nomarr.helpers.time_helper import now_ms
from nomarr.persistence.db import Database

if TYPE_CHECKING:
    from collections.abc import Callable

pytestmark = [pytest.mark.integration, pytest.mark.requires_database]

GENRE = TagRef(name="genre", value="rock", namespace="default")
JAZZ = TagRef(name="genre", value="jazz", namespace="default")
BLUES = TagRef(name="genre", value="blues", namespace="default")


# ---------------------------------------------------------------------------
# Seeding helpers
# ---------------------------------------------------------------------------


def _svc(db: Database) -> TaggingFacade:
    """Build a curation service bound to a real Database.

    The curation methods under test only touch ``self.db``; the service's own
    ``bts``/``config_service`` collaborators are irrelevant here and are stubbed
    with mocks exactly as the existing curation unit tests do.
    """
    return TaggingFacade(
        database=db,
        cfg=TaggingFacadeConfig(models_dir="models", namespace="nom", version_tag_key="nom:version"),
        pipeline=MagicMock(),
        config_service=MagicMock(),
    )


def _seed(db: Database, root: str = "/repo/curation", n: int = 3) -> tuple[Library, list[SongIdentity], list[str]]:
    """Seed a library with ``n`` songs carrying baseline write states.

    Returns ``(library, song_identities, song_paths)`` where each locator is the
    semantic ``SongIdentity`` returned by ``add_song_to_library`` and
    ``song_paths`` are their ``normalized_path`` values (the library-relative
    locator path component — there is no generated integer song id; ADR-048).
    """
    name = f"cur_{root.strip('/').replace('/', '_')}"
    lib = db.library.create_library(Library(name=name, root_path=root))
    lib_ident = LibraryIdentity(
        library_uuid=lib.library_uuid or "00000000-0000-0000-0000-000000000000",
        name=lib.name,
        root_path=lib.root_path,
    )
    now = now_ms().value
    identities: list[SongIdentity] = []
    for i in range(n):
        path = f"{root}/track{i}.flac"
        normalized_path = f"track{i}.flac"
        scan = SongScanUpdate(
            normalized_path=normalized_path, file_size=1000 + i, modified_time=now, duration_seconds=180.0
        )
        identities.append(db.library.add_song_to_library(SongUpsertInput(library=lib_ident, path=path, scan=scan)))
    for identity in identities:
        db.app.set_song_state([identity], STATE_WRITTEN)
        db.app.set_song_state([identity], STATE_TAGS_CURRENT)
        db.app.set_song_state([identity], STATE_PROCESSED)
        db.app.set_song_state([identity], STATE_NOT_HYDRATED)
    return lib, identities, [identity.normalized_path for identity in identities]


def _tag(db: Database, song_identity: SongIdentity, pairs: list[tuple[str, object]]) -> None:
    """Assign ``default``-namespace tags (name, value) to one song."""
    db.library.replace_song_tags(
        song_identity,
        [SongTagAssignment(name=name, value=value) for name, value in pairs],
    )


def _songs_with(db: Database, identity: TagRef) -> set[str]:
    """Return the semantic ``normalized_path`` locator paths of tagged songs.

    ``find_songs_with_tag`` returns bare ``Song`` values (no generated id); their
    ``normalized_path`` is the locator path component, so the set compares
    directly against the seeded ``song_paths``.
    """
    return {s.normalized_path for s in db.library.find_songs_with_tag(identity, limit=None)}


def _storage_engine(url: str) -> Any:
    """Raw read engine so assertions can observe storage rows directly."""
    return create_engine(url)


def _tag_row(engine: Any, identity: TagRef) -> tuple[int, str, object, str] | None:
    with engine.connect() as c:
        row = c.execute(
            text("SELECT id, name, value, namespace FROM tags WHERE name=:n AND value=:v AND namespace=:ns"),
            {"n": identity.name, "v": str(identity.value), "ns": identity.namespace},
        ).fetchone()
    if row is None:
        return None
    return (int(row[0]), row[1], row[2], row[3])


def _tag_row_required(engine: Any, identity: TagRef) -> tuple[int, str, object, str]:
    row = _tag_row(engine, identity)
    assert row is not None, f"expected a tag row for {identity}"
    return row


def _edges_of_tag(engine: Any, tag_id: int) -> list[str]:
    """Return a tag's edge songs as semantic ``songs.normalized_path`` values.

    The private integer ``song_tags.song_id`` is joined back to its owning
    ``songs.normalized_path`` so storage introspection is compared against the
    semantic locator paths, never against generated integers.
    """
    with engine.connect() as c:
        rows = c.execute(
            text(
                "SELECT s.normalized_path FROM song_tags st "
                "JOIN songs s ON s.id = st.song_id "
                "WHERE st.tag_id=:t ORDER BY s.normalized_path"
            ),
            {"t": tag_id},
        ).fetchall()
    return [str(r[0]) for r in rows]


# ---------------------------------------------------------------------------
# Natural (namespace, name, value) identity drives every curation op
# ---------------------------------------------------------------------------


@pytest.mark.spec("20261221-061019-song-tag-assignments-preserve-complete-domain-provenance")
@pytest.mark.proves("Tag operations resolve natural song and tag identities internally")
def test_lookup_and_song_resolution_use_complete_natural_identity(curation_db: Database) -> None:
    """get_tag / find_songs_with_tag address songs by complete natural identity."""
    _lib, identities, song_paths = _seed(curation_db)
    _tag(curation_db, identities[0], [("genre", "rock"), ("genre", "jazz")])
    _tag(curation_db, identities[1], [("genre", "rock")])

    assert _songs_with(curation_db, GENRE) == {song_paths[0], song_paths[1]}
    assert _songs_with(curation_db, JAZZ) == {song_paths[0]}

    got = curation_db.library.get_tag(GENRE)
    assert got is not None
    assert got.name == "genre" and got.value == "rock" and got.namespace == "default"

    # A tag in a different namespace (same name/value) is a different identity.
    other_ns = TagRef(name="genre", value="rock", namespace="nom")
    assert curation_db.library.get_tag(other_ns) is None
    assert _songs_with(curation_db, other_ns) == set()


@pytest.mark.spec("20261221-061019-song-tag-assignments-preserve-complete-domain-provenance")
@pytest.mark.proves("Tag operations resolve natural song and tag identities internally")
def test_storage_pk_120_is_not_selectable_by_natural_value_120(curation_db: Database, curation_db_url: str) -> None:
    """Natural value '120' never selects a row by its storage PK being 120.

    R4 proof: a distinct tag whose *storage* primary key is 120 is not
    addressable by a natural probe for value '120' unless its
    ``(name, value, namespace)`` actually equals that.
    """
    _lib, identities, song_paths = _seed(curation_db)
    # A tag whose natural value is literally the string '120' (assigned to song0).
    _tag(curation_db, identities[0], [("genre", "120")])
    # A second tag with an unrelated natural value, but NO edges yet.
    curation_db.library.ensure_tag(TagRef(name="pitch", value="eleven", namespace="default"))

    engine = _storage_engine(curation_db_url)
    try:
        # Force the second tag's STORAGE PK to 120 to set up the coincidence.
        pitch_row = _tag_row(engine, TagRef(name="pitch", value="eleven", namespace="default"))
        assert pitch_row is not None
        with engine.begin() as c:
            c.execute(text("UPDATE tags SET id=120 WHERE id=:old"), {"old": pitch_row[0]})
        assert _tag_row_required(engine, TagRef(name="pitch", value="eleven", namespace="default"))[0] == 120

        # Natural lookup for value '120' under 'genre' finds the value-'120' tag,
        # never the PK-120 'pitch' row.
        value_120 = curation_db.library.get_tag(TagRef(name="genre", value="120", namespace="default"))
        assert value_120 is not None
        assert (value_120.name, value_120.value) == ("genre", "120")

        # The PK-120 row (name 'pitch', value 'eleven') is NOT found by a natural
        # '120' probe on its own name — even though its storage id is 120.
        assert curation_db.library.get_tag(TagRef(name="pitch", value="120", namespace="default")) is None
        # ... while its real natural value does resolve, by natural key only.
        assert curation_db.library.get_tag(TagRef(name="pitch", value="eleven", namespace="default")) is not None

        # Only the songs actually tagged with natural value '120' are returned.
        assert _songs_with(curation_db, TagRef(name="genre", value="120", namespace="default")) == {song_paths[0]}
        assert _songs_with(curation_db, TagRef(name="pitch", value="120", namespace="default")) == set()
    finally:
        engine.dispose()


@pytest.mark.spec("20261221-061019-library-tag-files-are-projections-reconciled-from-database-truth-by-an-e")
@pytest.mark.spec("20261221-061019-song-tag-assignments-preserve-complete-domain-provenance")
@pytest.mark.spec("20261221-173300-every-operation-that-changes-data-reports-what-it-changed")
@pytest.mark.proves(
    "relink existing song edges idempotently, avoid duplicate target edges, preserve unaffected relations"
)
def test_split_moves_only_selected_songs_by_natural_identity(curation_db: Database) -> None:
    """split_tag restricts the move to the given songs, keyed off a natural source."""
    _lib, identities, song_paths = _seed(curation_db)
    _tag(curation_db, identities[0], [("genre", "rock")])
    _tag(curation_db, identities[1], [("genre", "rock")])
    _tag(curation_db, identities[2], [("genre", "rock")])

    # split_tag's ``song_ids`` are opaque nom1 SongLocator tokens (ADR-048), not
    # integers: encode the selected song's semantic locator.
    res = _svc(curation_db).split_tag(GENRE, [encode_song_locator(identities[1])], "prog")
    assert res["changed_song_tags"] == 1
    assert res["added_tags"] == 1
    assert _songs_with(curation_db, GENRE) == {song_paths[0], song_paths[2]}
    assert _songs_with(curation_db, TagRef(name="genre", value="prog", namespace="default")) == {song_paths[1]}


# ---------------------------------------------------------------------------
# Collisions, duplicate-safe relinking, orphan cleanup, atomicity
# ---------------------------------------------------------------------------


@pytest.mark.spec("20261221-061019-library-tag-files-are-projections-reconciled-from-database-truth-by-an-e")
@pytest.mark.spec("20261221-061019-song-tag-assignments-preserve-complete-domain-provenance")
@pytest.mark.spec("20261221-173300-every-operation-that-changes-data-reports-what-it-changed")
@pytest.mark.proves("avoid duplicate target edges")
def test_duplicate_safe_relink_no_duplicate_edges(curation_db: Database, curation_db_url: str) -> None:
    """Renaming a source that already shares a song with the target deletes the
    collision before re-pointing the rest; no song ends with two edges to one tag."""
    _lib, identities, song_paths = _seed(curation_db)
    # song0 has both rock and blues; song1 only rock; song2 only blues.
    _tag(curation_db, identities[0], [("genre", "rock"), ("genre", "blues")])
    _tag(curation_db, identities[1], [("genre", "rock")])
    _tag(curation_db, identities[2], [("genre", "blues")])
    engine = _storage_engine(curation_db_url)
    try:
        res = _svc(curation_db).rename_tag(GENRE, "blues")
        # song0 rock edge collides with its existing blues edge -> skipped; song1 moved.
        assert res["changed_song_tags"] == 1
        assert res["removed_song_tags"] == 1
        assert res["added_tags"] == 0  # blues already existed
        assert res["removed_tags"] == 1  # rock lost its last song
        assert _songs_with(curation_db, BLUES) == {song_paths[0], song_paths[1], song_paths[2]}
        assert _songs_with(curation_db, GENRE) == set()

        blues_id = _tag_row_required(engine, BLUES)[0]
        edges = _edges_of_tag(engine, blues_id)
        assert edges == sorted({song_paths[0], song_paths[1], song_paths[2]})
        assert len(edges) == len(set(edges))  # no duplicate edges
        rock_row = _tag_row(engine, GENRE)
        if rock_row is not None:
            assert _edges_of_tag(engine, rock_row[0]) == []
    finally:
        engine.dispose()


@pytest.mark.spec("20261221-061019-library-tag-files-are-projections-reconciled-from-database-truth-by-an-e")
@pytest.mark.spec("20261221-061019-song-tag-assignments-preserve-complete-domain-provenance")
@pytest.mark.spec("20261221-173300-every-operation-that-changes-data-reports-what-it-changed")
@pytest.mark.proves("remove source tag definitions only when orphaned")
def test_orphan_cleanup_removes_fully_moved_source(curation_db: Database) -> None:
    """After a full-move rename the source tag is gone straight away.

    Tags without a song assignment are deleted (LibraryTags.remove_song_tags); otherwise a
    renamed-away value lingers in Curate's list with 0 songs.
    """
    _lib, identities, _song_paths = _seed(curation_db)
    _tag(curation_db, identities[0], [("genre", "rock")])
    _tag(curation_db, identities[1], [("genre", "rock")])
    svc = _svc(curation_db)
    res = svc.rename_tag(GENRE, "alternative")
    assert res["changed_song_tags"] == 2
    assert res["added_tags"] == 1
    assert res["removed_tags"] == 1
    assert _songs_with(curation_db, GENRE) == set()

    assert curation_db.library.get_tag(GENRE) is None
    assert curation_db.library.admin_cleanup_orphaned_tags().orphaned == 0  # nothing was left orphaned


@pytest.mark.spec("20261221-073410-rename-merge-and-split-on-a-tag-that-does-not-exist-raise-not-found-and-")
@pytest.mark.proves("Rename, merge and split on a tag that does not exist raise a not-found error")
def test_missing_source_target_raise_deterministic_errors_no_mutation(
    curation_db: Database, curation_db_url: str
) -> None:
    """Unknown source/canonical raise ValueError and leave the DB unchanged."""
    _lib, identities, _song_paths = _seed(curation_db)
    _tag(curation_db, identities[0], [("genre", "rock")])
    ghost = TagRef(name="genre", value="ghost", namespace="default")
    engine = _storage_engine(curation_db_url)
    try:

        def _snapshot() -> list[tuple[int, int]]:
            with engine.connect() as c:
                return [
                    tuple(r) for r in c.execute(text("SELECT song_id, tag_id FROM song_tags ORDER BY song_id, tag_id"))
                ]

        before = _snapshot()
        svc = _svc(curation_db)
        with pytest.raises(ValueError, match="not found"):
            svc.rename_tag(ghost, "anything")
        with pytest.raises(ValueError, match="not found"):
            svc.merge_tags([ghost], GENRE)
        with pytest.raises(ValueError, match="not found"):
            svc.merge_tags([GENRE], ghost)
        with pytest.raises(ValueError, match="not found"):
            svc.split_tag(ghost, [encode_song_locator(identities[0])], "prog")
        assert _snapshot() == before
        assert curation_db.library.get_tag(GENRE) is not None
    finally:
        engine.dispose()


@pytest.mark.spec("20261221-061019-library-tag-files-are-projections-reconciled-from-database-truth-by-an-e")
@pytest.mark.spec("20261221-173300-every-operation-that-changes-data-reports-what-it-changed")
@pytest.mark.proves("curation must relink existing song edges idempotently")
def test_idempotent_retry_rename_to_same_value_is_noop(curation_db: Database, curation_db_url: str) -> None:
    """Renaming a tag to its own value mutates nothing and reports moved=0."""
    _lib, identities, song_paths = _seed(curation_db)
    _tag(curation_db, identities[0], [("genre", "rock")])
    engine = _storage_engine(curation_db_url)
    try:
        before = _edges_of_tag(engine, _tag_row_required(engine, GENRE)[0])
        res = _svc(curation_db).rename_tag(GENRE, "rock")
        assert res["changed_song_tags"] == 0
        assert res["added_tags"] == 0
        assert res["removed_song_tags"] == 0
        assert res["removed_tags"] == 0
        assert _songs_with(curation_db, GENRE) == {song_paths[0]}
        assert _edges_of_tag(engine, _tag_row_required(engine, GENRE)[0]) == before
    finally:
        engine.dispose()


@pytest.mark.spec("20261221-061019-library-tag-files-are-projections-reconciled-from-database-truth-by-an-e")
@pytest.mark.spec("20261221-061019-tag-writeback-shall-be-explicit-observable-and-separate-from-tag-computa")
@pytest.mark.proves("remain pending until an explicit commit operation reconciles affected files")
def test_write_pending_transitions_persist_after_rename(curation_db: Database) -> None:
    """Songs under a renamed tag flip written->not_written, tags_current->tags_not_fresh."""
    _lib, identities, _song_paths = _seed(curation_db)
    _tag(curation_db, identities[0], [("genre", "rock")])
    _tag(curation_db, identities[1], [("genre", "rock")])
    assert "written" in curation_db.app.song_state_membership(identities[0])
    assert "tags_current" in curation_db.app.song_state_membership(identities[0])

    _svc(curation_db).rename_tag(GENRE, "alternative")
    for identity in identities[:2]:
        mem = curation_db.app.song_state_membership(identity)
        assert "not_written" in mem
        assert "tags_not_fresh" in mem
    mem2 = curation_db.app.song_state_membership(identities[2])
    assert "written" in mem2
    assert "tags_current" in mem2


@pytest.mark.spec("20261221-073410-affected-songs-are-queued-for-file-rewrite-before-tag-edges-move")
@pytest.mark.proves(
    "so if the relink fails the error propagates, the source tag is intact, the songs stay queued and a retry completes both steps"
)
def test_failed_post_relink_step_leaves_consistent_edges_and_retry_recovers(
    curation_db: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failure while queueing the rewrite happens before any edge moves, so a
    retry finds the source intact and completes both the move and the marking.

    Curated songs are always rewritten into their files, although a fully moved source tag is
    deleted immediately.
    """
    _lib, identities, song_paths = _seed(curation_db)
    _tag(curation_db, identities[0], [("genre", "rock")])
    _tag(curation_db, identities[1], [("genre", "rock")])
    svc = _svc(curation_db)

    def _boom(songs: list[SongIdentity]) -> None:
        raise RuntimeError("injected write-pending failure")

    # rename_tag queues the matched songs in one batch (0166ed52), before relinking.
    monkeypatch.setattr(svc, "_mark_songs_write_pending", _boom)

    with pytest.raises(RuntimeError, match="injected"):
        svc.rename_tag(GENRE, "alternative")

    alt = TagRef(name="genre", value="alternative", namespace="default")
    assert _songs_with(curation_db, GENRE) == {song_paths[0], song_paths[1]}
    assert _songs_with(curation_db, alt) == set()

    monkeypatch.undo()
    res = svc.rename_tag(GENRE, "alternative")
    assert res["changed_song_tags"] == 2
    assert _songs_with(curation_db, alt) == {song_paths[0], song_paths[1]}
    for identity in identities[:2]:
        mem = curation_db.app.song_state_membership(identity)
        assert "not_written" in mem
        assert "tags_not_fresh" in mem


# ---------------------------------------------------------------------------
# Concurrency under repository transactions
# ---------------------------------------------------------------------------


def _run_jobs_concurrently(url: str, n: int, job: Callable[[Database, int], object]) -> list[Exception | None]:
    """Run ``n`` workers, each on its own Database/connection, in lockstep."""
    barrier = threading.Barrier(n)
    outcomes: list[Exception | None] = [None] * n

    def _worker(idx: int) -> None:
        db = Database(url=url)
        try:
            barrier.wait(timeout=60)
            job(db, idx)
        except Exception as exc:
            outcomes[idx] = exc
        finally:
            db.close()

    threads = [threading.Thread(target=_worker, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=90)
    return outcomes


@pytest.mark.spec("20261221-073410-concurrent-merges-and-renames-into-one-tag-never-duplicate-an-edge")
@pytest.mark.proves("never leave a song with two edges to the same tag")
def test_concurrent_disjoint_merges_into_one_canonical_are_consistent(
    curation_db: Database, curation_db_url: str
) -> None:
    """Merging three disjoint source tags into one canonical concurrently never
    duplicates an edge; every source edge lands at the canonical exactly once."""
    _lib, identities, song_paths = _seed(curation_db)
    for idx, value in enumerate(["happy", "sad", "calm"]):
        _tag(curation_db, identities[idx], [("genre", value)])
    # Canonical must pre-exist (merge_tags requires it).
    curation_db.library.ensure_tag(TagRef(name="genre", value="mellow", namespace="default"))
    engine = _storage_engine(curation_db_url)
    try:
        outcomes = _run_jobs_concurrently(
            curation_db_url,
            3,
            lambda db, idx: _svc(db).merge_tags(
                [TagRef(name="genre", value=["happy", "sad", "calm"][idx], namespace="default")],
                TagRef(name="genre", value="mellow", namespace="default"),
            ),
        )
        assert all(e is None for e in outcomes), outcomes

        canonical = TagRef(name="genre", value="mellow", namespace="default")
        assert _songs_with(curation_db, canonical) == set(song_paths)
        can_id = _tag_row_required(engine, canonical)[0]
        edges = _edges_of_tag(engine, can_id)
        assert len(edges) == len(set(edges)) == len(song_paths)  # unique constraint holds
        for value in ("happy", "sad", "calm"):
            row = _tag_row(engine, TagRef(name="genre", value=value, namespace="default"))
            if row is not None:
                assert _edges_of_tag(engine, row[0]) == []
    finally:
        engine.dispose()


@pytest.mark.spec("20261221-073410-concurrent-merges-and-renames-into-one-tag-never-duplicate-an-edge")
@pytest.mark.proves("an operation rejected by the constraint converges on retry")
def test_concurrent_same_target_renames_no_duplicate_edges_and_retry_converges(
    curation_db: Database, curation_db_url: str
) -> None:
    """Concurrent renames of distinct sources that share songs into one target may
    race; the DB UNIQUE(song_id, tag_id) constraint rejects any duplicate, so no
    duplicate edge ever persists. A retry of the rejected operation converges."""
    _lib, identities, song_paths = _seed(curation_db)
    # song0 has both rock and blues; song1 rock; song2 blues.
    _tag(curation_db, identities[0], [("genre", "rock"), ("genre", "blues")])
    _tag(curation_db, identities[1], [("genre", "rock")])
    _tag(curation_db, identities[2], [("genre", "blues")])
    sources = [GENRE, BLUES]
    engine = _storage_engine(curation_db_url)
    try:
        outcomes = _run_jobs_concurrently(
            curation_db_url,
            2,
            lambda db, idx: _svc(db).rename_tag(sources[idx], "unified"),
        )

        # Retry any operation the DB constraint rejected so the state converges.
        for idx, exc in enumerate(outcomes):
            if exc is not None:
                _svc(curation_db).rename_tag(sources[idx], "unified")

        unified = TagRef(name="genre", value="unified", namespace="default")
        assert _songs_with(curation_db, unified) == set(song_paths)
        unif_id = _tag_row_required(engine, unified)[0]
        edges = _edges_of_tag(engine, unif_id)
        assert len(edges) == len(set(edges)) == len(song_paths)  # no duplicate edges
        for src in sources:
            row = _tag_row(engine, src)
            if row is not None:
                assert _edges_of_tag(engine, row[0]) == []
    finally:
        engine.dispose()


# ---------------------------------------------------------------------------
# Restart/reload + pagination + cache invariance
# ---------------------------------------------------------------------------


@pytest.mark.spec("20261221-073410-a-handle-drives-lookup-rename-merge-and-split-a-malformed-handle-is-400-")
@pytest.mark.proves("The same tag always gets the same token, across restarts, pages and repeat reads")
def test_handle_resolves_after_fresh_session_no_pk_cache(curation_db_url: str) -> None:
    """A listed tag's opaque handle resolves across a fresh Database/connection
    (simulated restart) with no in-memory PK cache, by complete natural identity."""
    db1 = Database(url=curation_db_url)
    identities: list[SongIdentity] = []
    song_paths: list[str] = []
    try:
        _lib, identities, song_paths = _seed(db1, n=2)
        _tag(db1, identities[0], [("genre", "rock")])
        _tag(db1, identities[1], [("genre", "rock")])
        listing = db1.library.list_tags_with_song_count(name=None, limit=100, offset=0)
        handle = next(encode_tag_handle(u.identity) for u in listing if u.identity.name == "genre")
    finally:
        db1.close()

    # Fresh Database == fresh engine/session: no cached mapping from db1 survives.
    db2 = Database(url=curation_db_url)
    try:
        identity = decode_tag_handle(handle)
        assert isinstance(identity, TagRef)
        assert (identity.name, identity.value, identity.namespace) == ("genre", "rock", "default")
        assert db2.library.get_tag(identity) is not None
        assert _songs_with(db2, identity) == set(song_paths)
    finally:
        db2.close()


@pytest.mark.spec("20261221-073410-a-handle-drives-lookup-rename-merge-and-split-a-malformed-handle-is-400-")
@pytest.mark.proves("After a rename the old token finds no tag and no songs")
def test_after_rename_old_identity_not_found_and_refreshed_listing_emits_new(curation_db_url: str) -> None:
    """After rename, the old identity no longer selects songs and disappears from a
    refreshed listing after orphan cleanup; a fresh session sees the same thing."""
    db1 = Database(url=curation_db_url)
    song_paths: list[str] = []
    try:
        _lib, identities, song_paths = _seed(db1, n=2)
        _tag(db1, identities[0], [("genre", "rock")])
        _tag(db1, identities[1], [("genre", "rock")])
        old_handle = encode_tag_handle(GENRE)
        _svc(db1).rename_tag(GENRE, "alternative")
    finally:
        db1.close()

    db2 = Database(url=curation_db_url)
    try:
        old_identity = decode_tag_handle(old_handle)
        assert _songs_with(db2, old_identity) == set()
        assert db2.library.get_tag(old_identity) is None

        listing = db2.library.list_tags_with_song_count(name=None, limit=100, offset=0)
        names = {f"{u.identity.name}:{u.identity.value}" for u in listing}
        assert "genre:rock" not in names
        assert "genre:alternative" in names
        new_handle = encode_tag_handle(next(u.identity for u in listing if u.identity.name == "genre"))
        assert _songs_with(db2, decode_tag_handle(new_handle)) == set(song_paths)
    finally:
        db2.close()


@pytest.mark.spec("20261221-073410-a-handle-drives-lookup-rename-merge-and-split-a-malformed-handle-is-400-")
@pytest.mark.proves("The same tag always gets the same token, across restarts, pages and repeat reads")
def test_handles_survive_pagination_boundaries_and_fresh_session(curation_db_url: str) -> None:
    """Handles are stable and resolve identically across page boundaries and after
    a fresh session (no dependence on a pagination cursor or in-memory PK)."""
    db1 = Database(url=curation_db_url)
    try:
        _lib, identities, _song_paths = _seed(db1, n=4)
        for idx, value in enumerate(["rock", "jazz", "blues", "prog"]):
            _tag(db1, identities[idx], [("genre", value)])

        page1 = db1.library.list_tags_with_song_count(name=None, limit=2, offset=0)
        page2 = db1.library.list_tags_with_song_count(name=None, limit=2, offset=2)
        page1_again = db1.library.list_tags_with_song_count(name=None, limit=2, offset=0)
        assert [encode_tag_handle(u.identity) for u in page1] == [encode_tag_handle(u.identity) for u in page1_again]
        # Every page-1 handle resolves before touching page 2.
        for u in page1:
            identity = u.identity
            assert decode_tag_handle(encode_tag_handle(identity)) == identity
            assert db1.library.get_tag(identity) is not None
        # Page 1 and page 2 handles are distinct (no PK collision bleed).
        handles = [encode_tag_handle(u.identity) for u in list(page1) + list(page2)]
        assert len(set(handles)) == len(handles)
    finally:
        db1.close()

    # After a fresh session, a handle captured on page 1 still resolves by name/value.
    db2 = Database(url=curation_db_url)
    try:
        for u in db2.library.list_tags_with_song_count(name=None, limit=2, offset=0):
            identity = decode_tag_handle(encode_tag_handle(u.identity))
            assert db2.library.get_tag(identity) is not None
    finally:
        db2.close()


@pytest.mark.spec("20261221-173300-every-operation-that-changes-data-reports-what-it-changed")
@pytest.mark.proves("reports what it did as whole-number counts, never a yes/no flag or a message alone.")
def test_add_remove_and_update_report_what_they_changed(curation_db: Database) -> None:
    """Add, remove and a per-song edit count songs, tags and the skips, against real storage."""
    _lib, identities, _paths = _seed(curation_db)
    ghost = SongIdentity(library=identities[0].library, normalized_path="ghost.flac")
    _tag(curation_db, identities[0], [("genre", "rock")])
    svc = _svc(curation_db)

    added = svc.add_tag(JAZZ, [encode_song_locator(identities[0]), encode_song_locator(ghost)])
    assert added == {"added_song_tags": 1, "added_tags": 1, "unchanged_song_tags": 0, "missing_songs": 1}
    again = svc.add_tag(JAZZ, [encode_song_locator(identities[0])])
    assert again == {"added_song_tags": 0, "added_tags": 0, "unchanged_song_tags": 1, "missing_songs": 0}

    updated = svc.update_song_tags(encode_song_locator(identities[0]), "genre", ["rock", "blues"])
    assert {k: v for k, v in updated.items() if k != "tags"} == {
        "file_id": encode_song_locator(identities[0]),
        "name": "genre",
        "added_song_tags": 1,
        "removed_song_tags": 1,
        "added_tags": 1,
        "removed_tags": 1,
        "missing_songs": 0,
    }

    removed = svc.remove_tag(BLUES, [encode_song_locator(identities[0]), encode_song_locator(identities[1])])
    assert removed == {"removed_song_tags": 1, "removed_tags": 1, "missing_songs": 0, "missing_song_tags": 1}
    assert svc.remove_tag(GENRE, [encode_song_locator(ghost)]) == {
        "removed_song_tags": 0,
        "removed_tags": 0,
        "missing_songs": 1,
        "missing_song_tags": 0,
    }
