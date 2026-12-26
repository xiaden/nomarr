"""SongTagRepository — song ↔ tag junction operations.

Manages the ``song_tags`` junction table that links songs to tags.
Split from ``TagRepository`` to keep each repo focused on a single table
group.
"""

from __future__ import annotations

import contextlib
import logging
import time
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    ARRAY,
    BigInteger,
    Float,
    Integer,
    Text,
    case,
    cast,
    delete,
    exists,
    func,
    literal,
    select,
    update,
)
from sqlalchemy.dialects.postgresql import aggregate_order_by
from sqlalchemy.dialects.postgresql import insert as pg_insert

from nomarr.helpers.constants.db_batches import TAG_READ_SONG_BATCH
from nomarr.helpers.constants.retry_policy import MOOD_WRITE_ATTEMPTS
from nomarr.helpers.dataclasses.song_tag_dataclass import (
    MoodBatchResult,
    is_nomarr_owned_tag,
)
from nomarr.helpers.dto.repo_dto import NumericSongTagMatchRow, SongRow
from nomarr.helpers.like_pattern_helper import escape_like
from nomarr.persistence.models.library import Library
from nomarr.persistence.models.song import Song
from nomarr.persistence.models.song_mood_calibration_marker import SongMoodCalibrationMarker
from nomarr.persistence.models.song_tag import SongTag
from nomarr.persistence.models.tag import Tag
from nomarr.persistence.sql.exceptions import map_persistence_exceptions
from nomarr.persistence.sql.primitives import insert_one

if TYPE_CHECKING:
    from collections.abc import Callable, Collection, Sequence

    from sqlalchemy.engine import Row
    from sqlalchemy.orm import Session, scoped_session
    from sqlalchemy.schema import Table

    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.helpers.dataclasses.song_tag_dataclass import MoodReplacementCommand
    from nomarr.persistence.database.library_repo import LibraryRepository
    from nomarr.persistence.database.song_repo import SongRepository
    from nomarr.persistence.database.tag_repo import TagRepository


logger = logging.getLogger(__name__)


_T: Table = Tag.__table__  # type: ignore[assignment]  # Model.__table__ is typed as FromClause; we know it's Table
_ST: Table = SongTag.__table__  # type: ignore[assignment]  # Model.__table__ is typed as FromClause; we know it's Table
_S: Table = Song.__table__  # type: ignore[assignment]  # Model.__table__ is typed as FromClause; we know it's Table
_MM: Table = SongMoodCalibrationMarker.__table__  # type: ignore[assignment]  # Model.__table__ is typed as FromClause; we know it's Table


def _tag_row_to_dto(row: Row) -> dict[str, Any]:
    """Map a joined tag+song_tags row to identity fields plus edge metadata.

    Reads only identity columns from ``tags`` (id, namespace, name, value) and
    confidence/source/timestamps from the ``song_tags`` edge — never from the
    removed ``tags`` metadata columns.
    """
    m = row._mapping
    return {
        "id": m["id"],
        "namespace": m["namespace"],
        "name": m["name"],
        "value": m["value"],
        "confidence": m["confidence"],
        "source": m["source"],
        "created_at": m["created_at"],
    }


def _row_to_dto(row: Row) -> SongRow:
    """Convert a SQLAlchemy ``Row`` to a ``SongRow`` TypedDict."""
    m = row._mapping
    return SongRow(
        id=m["id"],
        library_id=m["library_id"],
        folder_id=m["folder_id"],
        path=m["path"],
        normalized_path=m["normalized_path"],
        file_size=m["file_size"],
        modified_time=m["modified_time"],
        duration_seconds=m["duration_seconds"],
        chromaprint=m["chromaprint"],
        needs_tagging=m["needs_tagging"],
        tagged=m["tagged"],
        calibration_hash=m["calibration_hash"],
        write_claimed_by=m["write_claimed_by"],
        last_tagged_at=m["last_tagged_at"],
        scanned_at=m["scanned_at"],
        created_at=m["created_at"],
    )


def _numeric_match_row_to_dto(row: Row) -> NumericSongTagMatchRow:
    """Convert a SQLAlchemy ``Row`` to a ``NumericSongTagMatchRow`` TypedDict."""
    m = row._mapping
    return NumericSongTagMatchRow(
        id=m["id"],
        library_id=m["library_id"],
        folder_id=m["folder_id"],
        path=m["path"],
        normalized_path=m["normalized_path"],
        file_size=m["file_size"],
        modified_time=m["modified_time"],
        duration_seconds=m["duration_seconds"],
        chromaprint=m["chromaprint"],
        needs_tagging=m["needs_tagging"],
        tagged=m["tagged"],
        calibration_hash=m["calibration_hash"],
        write_claimed_by=m["write_claimed_by"],
        last_tagged_at=m["last_tagged_at"],
        scanned_at=m["scanned_at"],
        created_at=m["created_at"],
        matched_tag=m["matched_tag"],
        distance=m["distance"],
    )


#: Regex for a numeric text value: optional sign, int/decimal, optional exponent.
#: Mirrors the acceptance rules of ``is_numeric_tag_value`` (int/float, non-bool)
#: as applied to string-typed ``tags.value``.
_NUMERIC_TEXT_RE = r"^[+-]?([0-9]+([.][0-9]*)?|[.][0-9]+)([eE][+-]?[0-9]+)?$"


class SongTagRepository:
    """Repository for the ``song_tags`` junction table."""

    def __init__(
        self,
        session: scoped_session[Session],
        *,
        tag_repo: TagRepository | None = None,
        song_repo: SongRepository | None = None,
        library_repo: LibraryRepository | None = None,
    ) -> None:
        self._session = session
        # Collaborators required only by the locator-addressed mood intent. They
        # are wired by ``Database``; other repository methods do not need them.
        self._tag_repo = tag_repo
        self._song_repo = song_repo
        self._library_repo = library_repo

    # ── song-tag associations ───────────────────────────────────

    def get_tags_for_song(self, song_id: int) -> list[dict[str, Any]]:
        """Return all tags assigned to a song via the ``song_tags`` junction.

        Each row carries identity fields from ``tags`` plus edge metadata
        (confidence, source, created_at) from ``song_tags``.
        """
        with map_persistence_exceptions(self._session):
            stmt = (
                select(
                    _T.c.id,
                    _T.c.namespace,
                    _T.c.name,
                    _T.c.value,
                    _ST.c.confidence,
                    _ST.c.source,
                    _ST.c.created_at,
                )
                .join(_ST, _T.c.id == _ST.c.tag_id)
                .where(_ST.c.song_id == song_id)
                .order_by(_ST.c.id)  # the order the tags were written (a file's genres stay in file order)
            )
            result = self._session.execute(stmt)
            return [_tag_row_to_dto(r) for r in result.all()]

    def assign_tag_to_song(
        self,
        song_id: int,
        tag_id: int,
        confidence: float = 1.0,
        source: str | None = None,
    ) -> None:
        """Insert a row into ``song_tags`` linking *song_id* to *tag_id*."""
        with map_persistence_exceptions(self._session):
            with self._session.begin_nested():
                payload = {
                    "song_id": song_id,
                    "tag_id": tag_id,
                    "confidence": confidence,
                    "source": source or "nomarr",
                    "created_at": int(time.time() * 1000),
                }
                insert_one(_ST, payload, session=self._session)
            self._session.commit()

    def remove_tags_from_song(self, song_id: int, tag_ids: list[int]) -> None:
        """Delete several tag assignments for a song in one transaction."""
        if not tag_ids:
            return
        with map_persistence_exceptions(self._session):
            with self._session.begin_nested():
                stmt = delete(_ST).where(
                    _ST.c.song_id == song_id,
                    _ST.c.tag_id.in_(tag_ids),
                )
                self._session.execute(stmt)
            self._session.commit()

    def replace_song_tags_batch(
        self,
        edges: list[dict[str, Any]],
        *,
        song_ids: list[int] | None = None,
        keep_nomarr_owned: bool = False,
    ) -> None:
        """Set-based full-replace of song↔tag edges across many songs.

        Takes *edges* as a flat list of ``{"song_id", "tag_id",
        "confidence", "source"}`` dicts (callers MUST resolve ``tag_id``
        beforehand — this repo never looks tags up by name/value).  For every
        affected song the existing edges are deleted and the supplied edges are
        bulk-inserted in ONE statement each (full-replace semantics, so a retry
        yields the same assignments).  ``song_ids`` identifies affected songs
        when the replacement is intentionally empty.  Input rows are
        deduplicated by ``(song_id, tag_id)``.

        UoW-safe: never commits internally — the caller's unit of work owns
        the transaction.  No per-song/per-tag loop on the hot path.

        Args:
            edges: Flat list of edge dicts.  ``confidence`` defaults to
                   ``1.0`` and ``source`` to ``"nomarr"`` when omitted.
            song_ids: Songs to replace even when *edges* is empty.
            keep_nomarr_owned: Leave each song's ``nom`` mood tiers and head
                   scores (``is_nomarr_owned_tag``) in place: their owner
                   (``replace_mood_tags``) alone writes them, so a replacement
                   that comes from file contents must not delete them.

        """
        affected_song_ids = list(dict.fromkeys(song_ids or [int(e["song_id"]) for e in edges]))
        if not affected_song_ids:
            return
        now_ms = int(time.time() * 1000)
        # Dedupe by (song_id, tag_id) and group per song.
        deduped: dict[tuple[int, int], dict[str, Any]] = {}
        for e in edges:
            key = (int(e["song_id"]), int(e["tag_id"]))
            deduped.setdefault(
                key,
                {
                    "song_id": key[0],
                    "tag_id": key[1],
                    "confidence": float(e.get("confidence", 1.0)),
                    "source": str(e.get("source", "nomarr")),
                    "created_at": now_ms,
                },
            )
        rows = list(deduped.values())
        stmt = delete(_ST).where(_ST.c.song_id.in_(affected_song_ids))
        if keep_nomarr_owned:
            owned_tag_ids = self._nomarr_owned_tag_ids(affected_song_ids)
            if owned_tag_ids:
                stmt = stmt.where(_ST.c.tag_id.not_in(owned_tag_ids))
        self._session.execute(stmt)
        if rows:
            insert_stmt = pg_insert(_ST).values(rows)
            if keep_nomarr_owned:
                # A kept owner edge may also be in *edges*: it stays as it is.
                insert_stmt = insert_stmt.on_conflict_do_nothing(index_elements=["song_id", "tag_id"])
            self._session.execute(insert_stmt)

    def _nomarr_owned_tag_ids(self, song_ids: list[int]) -> list[int]:
        """Ids of the owner-written ``nom`` tags (mood tiers, head scores) the songs carry."""
        found = self._session.execute(
            select(_T.c.id, _T.c.name)
            .join(_ST, _T.c.id == _ST.c.tag_id)
            .where(_ST.c.song_id.in_(song_ids), _T.c.namespace == "nom")
            .distinct()
        ).all()
        return [int(tag_id) for tag_id, name in found if is_nomarr_owned_tag(name)]

    def replace_song_tags(self, song_id: int, tags: list[dict[str, Any]], *, keep_nomarr_owned: bool = False) -> None:
        """Delete a song's tag assignments and insert new ones.

        ``keep_nomarr_owned`` leaves the mood owner's tiers and head scores in place, as in
        ``replace_song_tags_batch``: a caller that read the song earlier must not put back
        or delete what analysis published since.
        """
        with map_persistence_exceptions(self._session):
            with self._session.begin_nested():
                stmt = delete(_ST).where(_ST.c.song_id == song_id)
                if keep_nomarr_owned:
                    owned_tag_ids = self._nomarr_owned_tag_ids([song_id])
                    if owned_tag_ids:
                        stmt = stmt.where(_ST.c.tag_id.not_in(owned_tag_ids))
                self._session.execute(stmt)
                if tags:
                    now_ms = int(time.time() * 1000)
                    rows = [
                        {
                            "song_id": song_id,
                            "tag_id": t["tag_id"],
                            "confidence": t.get("confidence", 1.0),
                            "source": t.get("source", "nomarr"),
                            "created_at": now_ms,
                        }
                        for t in tags
                    ]
                    insert_stmt = pg_insert(_ST).values(rows)
                    if keep_nomarr_owned:
                        insert_stmt = insert_stmt.on_conflict_do_nothing(index_elements=["song_id", "tag_id"])
                    self._session.execute(insert_stmt)
            self._session.commit()

    # ── dedicated mood replacement (owner transaction) ──────────

    def replace_mood_tags_batch(
        self,
        commands: Sequence[MoodReplacementCommand],
    ) -> MoodBatchResult:
        """Apply a bounded, locator-addressed mood publication in one transaction.

        The Tier-3 facade has already validated *commands* and rejects any
        repeated ``SongIdentity`` before SQL (no de-duplication);
        this repository intent owns the complete short transaction: private
        ``SongIdentity`` resolution, complete tag-identity creation, mood-edge
        and marker SQL, one commit, rollback on failure, poisoned-session
        disposal, and a bounded fresh-session replay of the immutable command
        set. Any failure retries the whole command set (each attempt writes only
        the difference from the stored state); a batch that still fails after
        ``MOOD_WRITE_ATTEMPTS`` is a redacted infrastructure outcome and never a
        locator miss. Songs whose locator no longer resolves are skipped and
        listed in the result's ``missing_songs``; the rest are published.
        """
        # The replacement is idempotent: every attempt re-reads the stored state and
        # writes only the difference, so an attempt after a commit that did land (or
        # whose outcome was unknown) finds nothing left to change. Any failure is
        # therefore retried on a fresh session; only a batch that still cannot be
        # completed after the bounded attempts is an infrastructure failure.
        for _attempt in range(MOOD_WRITE_ATTEMPTS):
            try:
                return self._replace_mood_batch_once(commands)
            except Exception:
                logger.warning("[mood] Mood publication attempt failed; retrying on a fresh session", exc_info=True)
                self._discard_session()
        return MoodBatchResult("INFRA_FAILURE", len(commands))

    def _replace_mood_batch_once(
        self,
        commands: Sequence[MoodReplacementCommand],
    ) -> MoodBatchResult:
        """Run one complete mood replacement unit of work and commit it once.

        Composes only UoW-safe existing primitives
        (``TagRepository.get_or_create_tags_batch`` and set-based reads, which
        never commit) so tag creation, mood edges, and the marker publish in a
        single owner transaction. All locator resolution and SQL run before the
        single commit.

        Same-locator single-winner invariant: immediately after private
        ``SongIdentity`` resolution this method locks every resolved private
        ``songs`` row with ``SELECT ... FOR NO KEY UPDATE`` (see
        :meth:`_lock_mood_song_rows`) before any mood/marker read. A later
        replacement for the same ``SongIdentity`` therefore blocks until the
        predecessor's owner transaction commits and then reads post-commit
        state: concurrent same-locator replacements cannot interleave or union.
        Batch locks are acquired all-or-none in ascending private-id order, so
        concurrent batches take the same lock order and cannot deadlock. This
        is the only serialization mechanism -- there is no lock table, marker
        lock, advisory lock, OCC/revision, idempotency registry, or publication
        envelope. The lock is pre-commit, so a serialization/deadlock raised by
        it is classified through the existing retryable path and never through
        the commit phase.
        """
        if self._tag_repo is None or self._song_repo is None or self._library_repo is None:
            raise RuntimeError("SongTagRepository mood resolvers are not wired")
        now_ms = int(time.time() * 1000)
        with map_persistence_exceptions(self._session):
            identities = tuple(command.song for command in commands)
            song_ids = self._resolve_mood_song_ids_map(identities)
            # A locator that no longer resolves is skipped and reported; the rest of the
            # batch is still published. Never an alias/tombstone/history lookup.
            missing_songs = tuple(song for song in identities if song not in song_ids)
            if len(missing_songs) == len(identities):
                self._session.rollback()
                return MoodBatchResult("MISSING_LOCATOR", len(commands), missing_songs=missing_songs)
            commands = [command for command in commands if command.song in song_ids]

            scope_song_ids = list(song_ids.values())
            self._lock_mood_song_rows(scope_song_ids)
            desired_by_song: dict[int, set[tuple[str, str, str]]] = {}
            tag_rows: list[dict[str, str]] = []
            for command in commands:
                song_id = song_ids[command.song]
                desired: set[tuple[str, str, str]] = set()
                if command.assignments is not None:
                    for tier, values in command.assignments.tiers:
                        for value in values:
                            desired.add(("nom", tier, value))
                            tag_rows.append({"namespace": "nom", "name": tier, "value": value})
                for score in command.head_scores:
                    desired.add(("nom", score.name, score.value))
                    tag_rows.append({"namespace": "nom", "name": score.name, "value": score.value})
                desired_by_song[song_id] = desired

            tag_ids = self._tag_repo.get_or_create_tags_batch(tag_rows)
            existing = self._session.execute(
                select(
                    _ST.c.song_id,
                    _T.c.name,
                    _T.c.value,
                    _ST.c.id,
                )
                .join(_T, _T.c.id == _ST.c.tag_id)
                .where(_ST.c.song_id.in_(scope_song_ids), _T.c.namespace == "nom")
            ).all()
            # What the owner replaces: mood tiers and head scores (one rule,
            # ``is_nomarr_owned_tag``); every other ``nom:`` tag is left alone.
            existing_by_song: dict[int, dict[tuple[str, str, str], int]] = {sid: {} for sid in scope_song_ids}
            for row in existing:
                if is_nomarr_owned_tag(row[1]):
                    existing_by_song[int(row[0])][("nom", row[1], row[2])] = int(row[3])

            # Obsolete assignments go by their own row id: a (song_id, tag_id) tuple IN
            # list hits Postgres "stack depth limit exceeded" above ~7,500 pairs, which a
            # 1,000-song chunk dropping ~11 tags per song passes (measured 2026-12-22).
            obsolete_ids: list[int] = []
            insert_rows: list[dict[str, Any]] = []
            changed_by_song: dict[int, bool] = dict.fromkeys(scope_song_ids, False)
            for command in commands:
                song_id = song_ids[command.song]
                current = existing_by_song[song_id]
                desired = desired_by_song[song_id]
                obsolete_tags = set(current) - desired
                missing_tags = desired - set(current)
                if obsolete_tags or missing_tags:
                    changed_by_song[song_id] = True
                obsolete_ids.extend(current[key] for key in obsolete_tags)
                insert_rows.extend(
                    {
                        "song_id": song_id,
                        "tag_id": tag_ids[key],
                        "confidence": 1.0,
                        "source": "nomarr",
                        "created_at": now_ms,
                    }
                    for key in missing_tags
                )

            existing_markers = {
                int(row[0]): row[1]
                for row in self._session.execute(
                    select(_MM.c.song_id, _MM.c.calibration_version).where(_MM.c.song_id.in_(scope_song_ids))
                ).all()
            }
            marker_upsert_rows: list[dict[str, Any]] = []
            for command in commands:
                song_id = song_ids[command.song]
                if existing_markers.get(song_id) != command.calibration_version:
                    changed_by_song[song_id] = True
                    marker_upsert_rows.append({"song_id": song_id, "calibration_version": command.calibration_version})

            if obsolete_ids:
                self._session.execute(delete(_ST).where(_ST.c.id.in_(obsolete_ids)))
            if insert_rows:
                self._session.execute(pg_insert(_ST).values(insert_rows))
            if marker_upsert_rows:
                upsert = pg_insert(_MM).values(marker_upsert_rows)
                self._session.execute(
                    upsert.on_conflict_do_update(
                        index_elements=[_MM.c.song_id],
                        set_={"calibration_version": upsert.excluded.calibration_version},
                    )
                )

            changed_songs = tuple(command.song for command in commands if changed_by_song[song_ids[command.song]])
            changed_count = len(changed_songs)
        # A commit that fails, even with an unknown outcome, is retried by the caller:
        # the next attempt re-reads what (if anything) landed and writes the rest.
        self._session.commit()
        command_count = len(commands) + len(missing_songs)
        if changed_count:
            return MoodBatchResult(
                "UPDATED", command_count, changed_count, missing_songs=missing_songs, changed_songs=changed_songs
            )
        return MoodBatchResult("UNCHANGED", command_count, missing_songs=missing_songs)

    def _lock_mood_song_rows(self, song_ids: Sequence[int]) -> None:
        """Serialize same-locator mood replacements with private row locks.

        Locks every resolved private ``songs`` row in the caller's single owner
        transaction with ``SELECT ... FOR NO KEY UPDATE`` before any mood/marker
        read. ``FOR NO KEY UPDATE`` self-conflicts, so two same-locator
        replacements serialize, but it does not conflict with the ``FOR KEY
        SHARE`` lock a foreign-key insert acquires on the song row -- literal
        ``FOR UPDATE`` would block ordinary ``song_tags`` inserts and regress
        existing duplicate-edge negative behavior, so the non-key row lock is
        the minimal correct choice. Handles are locked in ascending order in
        ONE statement per batch, so concurrent batches acquire locks in the same
        order (all-or-none, deadlock-avoiding) and a later same-``SongIdentity``
        replacement blocks until the predecessor commits, then reads the
        committed state rather than a pre-commit snapshot -- no interleave, no
        union. Uses row locks only: no lock table, marker lock, advisory lock,
        OCC/revision, idempotency registry, or publication envelope. The private
        row handles never leave this method or the repository.
        """
        if not song_ids:
            return
        self._session.execute(
            select(_S.c.id).where(_S.c.id.in_(sorted(song_ids))).order_by(_S.c.id).with_for_update(key_share=True)
        )

    def _resolve_mood_song_ids_map(self, songs: Sequence[SongIdentity]) -> dict[SongIdentity, int]:
        """Resolve song locators to private storage ids, keyed by identity.

        Set-based: libraries resolve by ``library_uuid`` in one query and songs
        in one query. Integer ids never leave the repository.
        """
        assert self._library_repo is not None
        assert self._song_repo is not None
        if not songs:
            return {}
        library_uuid_map = self._library_repo.get_library_ids_by_uuids(list({s.library.library_uuid for s in songs}))
        resolved = [s for s in songs if s.library.library_uuid in library_uuid_map]
        song_id_map = self._song_repo.get_song_ids_by_normalized_paths(
            [(library_uuid_map[s.library.library_uuid], s.normalized_path) for s in resolved]
        )
        return {
            s: song_id_map[(library_uuid_map[s.library.library_uuid], s.normalized_path)]
            for s in resolved
            if (library_uuid_map[s.library.library_uuid], s.normalized_path) in song_id_map
        }

    def _discard_session(self) -> None:
        """Roll back and dispose the current session so a retry starts fresh."""
        with contextlib.suppress(Exception):
            self._session.rollback()
        with contextlib.suppress(Exception):
            self._session.remove()

    # ── batch queries ───────────────────────────────────────────

    def get_tags_for_songs_batch(
        self,
        song_ids: list[int],
        *,
        name_starts_with: str | None = None,
    ) -> list[dict[str, Any]]:
        """Return tag assignments for a batch of song ids.

        Each dict contains ``song_id``, ``tag_id``, ``tag_name``,
        ``tag_value``, ``namespace``, and the edge metadata ``confidence`` and
        ``source`` (from ``song_tags`` only).
        """
        with map_persistence_exceptions(self._session):
            rows: list[dict[str, Any]] = []
            for start in range(0, len(song_ids), TAG_READ_SONG_BATCH):
                chunk = song_ids[start : start + TAG_READ_SONG_BATCH]
                stmt = (
                    select(
                        _ST.c.song_id,
                        _ST.c.tag_id,
                        _T.c.name,
                        _T.c.value,
                        _T.c.namespace,
                        _ST.c.confidence,
                        _ST.c.source,
                    )
                    .join(_T, _T.c.id == _ST.c.tag_id)
                    .where(_ST.c.song_id.in_(chunk))
                    .order_by(_ST.c.song_id, _ST.c.id)  # each song's tags in the order they were written
                )
                if name_starts_with is not None:
                    stmt = stmt.where(_T.c.name.like(escape_like(name_starts_with) + "%", escape="\\"))
                rows.extend(
                    {
                        "song_id": r[0],
                        "tag_id": r[1],
                        "tag_name": r[2],
                        "tag_value": r[3],
                        "namespace": r[4],
                        "confidence": r[5],
                        "source": r[6],
                    }
                    for r in self._session.execute(stmt).all()
                )
            return rows

    def get_song_tags(self, song_id: int, nomarr_only: bool = False) -> list[dict[str, Any]]:
        """Return tags for a song, optionally filtered to ``nom:`` namespace.

        Each row carries identity fields from ``tags`` plus edge metadata
        (confidence, source, created_at) from ``song_tags``.
        """
        with map_persistence_exceptions(self._session):
            stmt = (
                select(
                    _T.c.id,
                    _T.c.namespace,
                    _T.c.name,
                    _T.c.value,
                    _ST.c.confidence,
                    _ST.c.source,
                    _ST.c.created_at,
                )
                .join(_ST, _T.c.id == _ST.c.tag_id)
                .where(_ST.c.song_id == song_id)
                .order_by(_ST.c.id)  # the order the tags were written (a file's genres stay in file order)
            )
            if nomarr_only:
                stmt = stmt.where(_T.c.namespace == "nom")
            result = self._session.execute(stmt)
            return [_tag_row_to_dto(r) for r in result.all()]

    # ── search ──────────────────────────────────────────────────

    # ── numeric tag search ─────────────────────────────────────

    @staticmethod
    def _guarded_numeric_value(value_col: Any):
        """Return a SQL expression yielding the numeric value of *value_col* or NULL.

        The CASE guard ensures invalid numeric text in ``tags.value`` can NEVER
        reach an unconditional ``CAST`` that raises: PostgreSQL's
        ``CAST(text AS float)`` aborts the whole statement on bad input.
        """
        is_numeric = value_col.op("~")(_NUMERIC_TEXT_RE)
        return case((is_numeric, cast(value_col, Float)), else_=None)

    def search_songs_by_numeric_tag(
        self,
        tag_key: str,
        target_value: float | str,
        *,
        namespace: str,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[NumericSongTagMatchRow]:
        """Return songs with a numeric *tag_key* tag, ordered by tag distance.

        A set-based query over ``_S``/``_ST``/``_T`` keeps only tags whose
        ``name`` is *tag_key* and whose ``value`` is valid numeric text, picks
        the single closest tag per song (deterministic tie-break by tag id),
        orders the result by ``distance ASC, song id ASC``, and applies
        offset/limit in SQL before any rows are materialized in Python.
        """
        with map_persistence_exceptions(self._session):
            numeric_value = self._guarded_numeric_value(_T.c.value)
            numeric_target = literal(float(target_value))
            distance = func.abs(numeric_value - numeric_target)
            row_number = (
                func.row_number()
                .over(
                    partition_by=_ST.c.song_id,
                    order_by=(distance.asc(), _T.c.id.asc()),
                )
                .label("rn")
            )

            inner = (
                select(
                    _S,
                    _T.c.value.label("matched_tag"),
                    distance.label("distance"),
                    row_number,
                )
                .select_from(_S)
                .join(_ST, _S.c.id == _ST.c.song_id)
                .join(_T, _T.c.id == _ST.c.tag_id)
                .where(
                    _T.c.namespace == namespace,
                    _T.c.name == tag_key,
                    distance.is_not(None),
                )
                .subquery()
            )

            stmt = select(inner).where(inner.c.rn == 1).order_by(inner.c.distance.asc(), inner.c.id.asc())
            if offset:
                stmt = stmt.offset(offset)
            if limit is not None:
                stmt = stmt.limit(limit)
            result = self._session.execute(stmt)
            return [_numeric_match_row_to_dto(r) for r in result.all()]

    def count_songs_by_numeric_tag(self, tag_key: str, target_value: float | str, *, namespace: str) -> int:
        """Count distinct songs matching a numeric *tag_key* tag in *namespace*.

        Separate uncapped query using the SAME tag-key, namespace, and
        safe-numeric predicate as :meth:`search_songs_by_numeric_tag` — no edge
        limit and no dependence on the paged query.
        """
        with map_persistence_exceptions(self._session):
            numeric_value = self._guarded_numeric_value(_T.c.value)
            distance = func.abs(numeric_value - literal(float(target_value)))
            stmt = (
                select(func.count(func.distinct(_ST.c.song_id)))
                .select_from(_ST)
                .join(_T, _T.c.id == _ST.c.tag_id)
                .where(
                    _T.c.namespace == namespace,
                    _T.c.name == tag_key,
                    distance.is_not(None),
                )
            )
            result = self._session.execute(stmt)
            return result.scalar() or 0

    def search_songs_by_tag(
        self,
        tag_key: str,
        value: str,
        *,
        namespace: str,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[SongRow]:
        """Return songs that have a tag with exact *tag_key* name and *value* in *namespace*."""
        with map_persistence_exceptions(self._session):
            stmt = (
                select(_S)
                .join(_ST, _S.c.id == _ST.c.song_id)
                .join(_T, _T.c.id == _ST.c.tag_id)
                .where(_T.c.namespace == namespace, _T.c.name == tag_key, _T.c.value == value)
                .order_by(_S.c.id)  # stable paging
            )
            if offset:
                stmt = stmt.offset(offset)
            if limit is not None:
                stmt = stmt.limit(limit)
            result = self._session.execute(stmt)
            return [_row_to_dto(r) for r in result.all()]

    def search_songs_by_tag_identities(self, identities: Sequence[tuple[str, str, str]]) -> list[SongRow]:
        """Return songs carrying any of the ``(namespace, name, value)`` tags, in one statement, in no set order.

        The natural keys travel as three parallel array parameters joined through
        ``unnest``, so the statement size does not grow with the number of tags.
        """
        if not identities:
            return []
        with map_persistence_exceptions(self._session):
            wanted = (
                func.unnest(
                    cast(literal([i[0] for i in identities]), ARRAY(Text)),
                    cast(literal([i[1] for i in identities]), ARRAY(Text)),
                    cast(literal([i[2] for i in identities]), ARRAY(Text)),
                )
                .table_valued("namespace", "name", "value")
                .render_derived(name="wanted")
            )
            song_ids = (
                select(_ST.c.song_id)
                .join(_T, _T.c.id == _ST.c.tag_id)
                .join(
                    wanted,
                    (wanted.c.namespace == _T.c.namespace)
                    & (wanted.c.name == _T.c.name)
                    & (wanted.c.value == _T.c.value),
                )
            )
            stmt = select(_S).where(_S.c.id.in_(song_ids))
            return [_row_to_dto(r) for r in self._session.execute(stmt).all()]

    def count_tag_co_occurrence(
        self,
        specs: Sequence[tuple[str, str | None]],
        x: Sequence[int],
        y: Sequence[int],
        *,
        library_id: int | None = None,
    ) -> dict[tuple[int, int], int]:
        """Songs carrying both spec *x[i]* and spec *y[j]*, counted in one statement.

        A spec is ``(name, value)``: ``value`` ``None`` matches any value of tag *name* in
        any namespace; otherwise the value must equal it. Only pairs with at least one
        song are returned, keyed by ``(spec index of x, spec index of y)``.
        """
        if not specs or not x or not y:
            return {}
        parts = []
        for index, (name, value) in enumerate(specs):
            part = (
                select(literal(index).label("spec"), _ST.c.song_id.label("song_id"))
                .select_from(_ST.join(_T, _T.c.id == _ST.c.tag_id))
                .where(_T.c.name == name)
            )
            if value is not None:
                part = part.where(_T.c.value == value)
            if library_id is not None:
                part = part.join(_S, _S.c.id == _ST.c.song_id).where(_S.c.library_id == library_id)
            parts.append(part.distinct())
        members = parts[0].union_all(*parts[1:]).cte("members") if len(parts) > 1 else parts[0].cte("members")
        mx = members.alias("mx")
        my = members.alias("my")
        stmt = (
            select(mx.c.spec, my.c.spec, func.count())
            .select_from(mx.join(my, mx.c.song_id == my.c.song_id))
            .where(mx.c.spec.in_(list(x)), my.c.spec.in_(list(y)))
            .group_by(mx.c.spec, my.c.spec)
        )
        with map_persistence_exceptions(self._session):
            return {(int(a), int(b)): int(n) for a, b, n in self._session.execute(stmt)}

    def search_songs_by_tag_contains(
        self,
        tag_key: str,
        value: str,
        *,
        namespace: str,
        limit: int | None = None,
    ) -> list[SongRow]:
        """Return songs whose tag value contains *value* (ILIKE) in *namespace*."""
        with map_persistence_exceptions(self._session):
            stmt = (
                select(_S)
                .join(_ST, _S.c.id == _ST.c.song_id)
                .join(_T, _T.c.id == _ST.c.tag_id)
                .where(
                    _T.c.namespace == namespace,
                    _T.c.name == tag_key,
                    _T.c.value.ilike(f"%{escape_like(value)}%", escape="\\"),
                )
                .order_by(_S.c.id)
            )
            if limit is not None:
                stmt = stmt.limit(limit)
            result = self._session.execute(stmt)
            return [_row_to_dto(r) for r in result.all()]

    def search_songs_by_tag_pattern(
        self,
        tag_name: str,
        pattern: str,
        *,
        namespace: str,
        limit: int | None = None,
    ) -> list[SongRow]:
        """Return songs whose tag value matches an ILIKE *pattern* in *namespace*; backslash escapes ``%`` and ``_``."""
        with map_persistence_exceptions(self._session):
            stmt = (
                select(_S)
                .join(_ST, _S.c.id == _ST.c.song_id)
                .join(_T, _T.c.id == _ST.c.tag_id)
                .where(
                    _T.c.namespace == namespace,
                    _T.c.name == tag_name,
                    _T.c.value.ilike(pattern, escape="\\"),
                )
                .order_by(_S.c.id)
            )
            if limit is not None:
                stmt = stmt.limit(limit)
            result = self._session.execute(stmt)
            return [_row_to_dto(r) for r in result.all()]

    def list_values_by_song(
        self, names: Collection[str], *, namespace: str
    ) -> tuple[dict[int, tuple[str, str]], dict[int, tuple[str, str]], list[int], list[int]]:
        """Every assignment of the tags *names* in *namespace*, with the songs and tags it refers to.

        Returns ``(songs, tags, song_ids, tag_ids)``: ``{song id: (library uuid, normalized path)}``,
        ``{tag id: (name, value)}``, and two parallel id lists with one entry per assignment, a song's
        values in the order they were stored, which is the file's order. A mood tag has several hundred
        thousand assignments, so song paths are read once per song, not once per assignment.
        """
        if not names:
            return {}, {}, [], []
        with map_persistence_exceptions(self._session):
            tags = self._tags_named(names, namespace=namespace)
            if not tags:
                return {}, {}, [], []
            assigned = _ST.c.tag_id == func.any(cast(list(tags), ARRAY(Integer)))
            song_ids, tag_ids = self._session.execute(
                select(
                    func.array_agg(aggregate_order_by(_ST.c.song_id, _ST.c.id)),
                    func.array_agg(aggregate_order_by(_ST.c.tag_id, _ST.c.id)),
                ).where(assigned)
            ).one()
            if not song_ids:
                return {}, tags, [], []
            songs = self._session.execute(
                select(_S.c.id, Library.__table__.c.library_uuid, _S.c.normalized_path)
                .join(Library.__table__, Library.__table__.c.id == _S.c.library_id)
                .where(_S.c.id == func.any(cast(list(set(song_ids)), ARRAY(Integer))))
            )
            return {int(r[0]): (str(r[1]), str(r[2])) for r in songs}, tags, list(song_ids), list(tag_ids)

    def _tags_named(self, names: Collection[str], *, namespace: str) -> dict[int, tuple[str, str]]:
        """``{tag id: (name, value)}`` of the tags named *names* in *namespace*.

        Reading a common tag's songs by these ids, not by a join with ``tags``, lets PostgreSQL know how many
        rows to expect. With the join it expected 268 of 480,000 and looked every song up on its own.
        """
        stmt = select(_T.c.id, _T.c.name, _T.c.value).where(_T.c.namespace == namespace, _T.c.name.in_(list(names)))
        return {int(r[0]): (str(r[1]), str(r[2])) for r in self._session.execute(stmt)}

    def tag_incidence(
        self, names: Collection[str], *, library_uuid: str | None = None
    ) -> tuple[list[tuple[int, str, str, str]], list[int], list[int]]:
        """Tags named *names* (any namespace) and every song assignment of them.

        Returns ``(tags, song_ids, tag_ids)``: tags as ``(id, namespace, name, value)``
        ordered by name, value, id, plus two parallel id lists with one entry per
        assignment, read as two arrays rather than a row each. With *library_uuid*,
        only songs in that library count.
        """
        if not names:
            return [], [], []
        lib = Library.__table__
        with map_persistence_exceptions(self._session):
            tags = [
                (int(r[0]), str(r[1]), str(r[2]), str(r[3]))
                for r in self._session.execute(
                    select(_T.c.id, _T.c.namespace, _T.c.name, _T.c.value)
                    .where(_T.c.name.in_(list(names)))
                    .order_by(_T.c.name, _T.c.value, _T.c.id)
                )
            ]
            if not tags:
                return [], [], []
            stmt = select(func.array_agg(_ST.c.song_id), func.array_agg(_ST.c.tag_id)).where(
                _ST.c.tag_id.in_([t[0] for t in tags])
            )
            if library_uuid is not None:
                in_library = (
                    select(_S.c.id).join(lib, lib.c.id == _S.c.library_id).where(lib.c.library_uuid == library_uuid)
                )
                stmt = stmt.where(_ST.c.song_id.in_(in_library))
            song_ids, tag_ids = self._session.execute(stmt).one()
        return tags, list(song_ids or ()), list(tag_ids or ())

    def count_distinct_values_in_library(self, name: str, library_id: int) -> int:
        """Distinct values of tag *name* (any namespace) among the songs of *library_id*."""
        stmt = (
            select(func.count(func.distinct(_T.c.value)))
            .select_from(_ST.join(_T, _T.c.id == _ST.c.tag_id).join(_S, _S.c.id == _ST.c.song_id))
            .where(_T.c.name == name, _S.c.library_id == library_id)
        )
        with map_persistence_exceptions(self._session):
            return int(self._session.execute(stmt).scalar() or 0)

    def top_tags_by_song_count(
        self,
        *,
        limit: int,
        namespace: str | None = None,
        name: str | None = None,
        exclude_namespace: str | None = None,
    ) -> list[dict[str, Any]]:
        """The *limit* most-assigned tags matching the filters, plus any tied with the last one.

        Rows carry ``namespace``, ``name``, ``value`` and ``song_count`` (at least 1),
        in no particular order: ties make a database order differ from the
        caller's, so callers sort and cut.
        """
        tag_ids = select(_T.c.id)
        if namespace is not None:
            tag_ids = tag_ids.where(_T.c.namespace == namespace)
        if name is not None:
            tag_ids = tag_ids.where(_T.c.name == name)
        if exclude_namespace is not None:
            tag_ids = tag_ids.where(_T.c.namespace != exclude_namespace)
        counts = (
            select(_ST.c.tag_id, func.count().label("song_count"))
            .where(_ST.c.tag_id.in_(tag_ids))
            .group_by(_ST.c.tag_id)
            .order_by(func.count().desc())
            .fetch(limit, with_ties=True)
            .subquery()
        )
        stmt = select(_T.c.namespace, _T.c.name, _T.c.value, counts.c.song_count).join(
            counts, counts.c.tag_id == _T.c.id
        )
        with map_persistence_exceptions(self._session):
            return [
                {"namespace": r[0], "name": r[1], "value": r[2], "song_count": int(r[3])}
                for r in self._session.execute(stmt)
            ]

    def values_by_song_signature(self, names: Collection[str], *, namespace: str) -> tuple[int, int]:
        """``(row count, hash sum)`` over the assignments ``list_values_by_song`` reads, without fetching them.

        Changes whenever a song gains, loses or swaps one of those values, a
        value is renamed in place, or a song's path changes.
        """
        if not names:
            return (0, 0)
        sep = func.chr(31)
        with map_persistence_exceptions(self._session):
            tags = self._tags_named(names, namespace=namespace)
            stmt = (
                select(
                    func.count(),
                    func.coalesce(
                        func.sum(
                            cast(
                                func.hashtext(
                                    _S.c.normalized_path.concat(sep).concat(_T.c.name).concat(sep).concat(_T.c.value)
                                ),
                                BigInteger,
                            )
                        ),
                        0,
                    ),
                )
                .select_from(_ST.join(_T, _T.c.id == _ST.c.tag_id).join(_S, _S.c.id == _ST.c.song_id))
                .where(_ST.c.tag_id == func.any(cast(list(tags), ARRAY(Integer))))
            )
            count, total = self._session.execute(stmt).one()
            return (int(count), int(total))

    def search_songs_by_tag_values_ci(
        self,
        tag_name: str,
        values: Collection[str],
        *,
        namespace: str,
    ) -> list[tuple[str, SongRow]]:
        """``(tag value, song)`` for songs whose *tag_name* value equals one of *values*, ignoring case.

        One query for many values; *values* must already be lower-cased.
        """
        if not values:
            return []
        with map_persistence_exceptions(self._session):
            stmt = (
                select(_S, _T.c.value.label("matched_tag_value"))
                .join(_ST, _S.c.id == _ST.c.song_id)
                .join(_T, _T.c.id == _ST.c.tag_id)
                .where(
                    _T.c.namespace == namespace,
                    _T.c.name == tag_name,
                    func.lower(_T.c.value).in_(list(values)),
                )
            )
            result = self._session.execute(stmt)
            return [(str(r._mapping["matched_tag_value"]), _row_to_dto(r)) for r in result.all()]

    def _unowned_tag_ids(self, namespace: str, keep: Callable[[str], bool]) -> Any:
        """Ids of the *namespace* tags whose name *keep* does not accept."""
        names = self._session.execute(select(_T.c.name).where(_T.c.namespace == namespace).distinct()).scalars().all()
        dropped = [name for name in names if not keep(name)]
        return select(_T.c.id).where(_T.c.namespace == namespace, _T.c.name.in_(dropped))

    def count_namespace_assignments_except(self, namespace: str, keep: Callable[[str], bool]) -> tuple[int, int]:
        """``(assignments, songs)`` in *namespace* whose tag name *keep* does not accept."""
        with map_persistence_exceptions(self._session):
            sub = select(_ST.c.song_id).where(_ST.c.tag_id.in_(self._unowned_tag_ids(namespace, keep))).subquery()
            row = self._session.execute(select(func.count(), func.count(func.distinct(sub.c.song_id)))).one()
            return int(row[0]), int(row[1])

    def remove_namespace_assignments_except(self, namespace: str, keep: Callable[[str], bool]) -> list[int]:
        """Delete *namespace* assignments whose tag name *keep* does not accept (no commit).

        Returns the song id of every deleted assignment; the caller commits.
        """
        with map_persistence_exceptions(self._session):
            tag_ids = self._unowned_tag_ids(namespace, keep)
            result = self._session.execute(delete(_ST).where(_ST.c.tag_id.in_(tag_ids)).returning(_ST.c.song_id))
            return [int(row[0]) for row in result.all()]

    def relink_song_tags(
        self,
        source_tag_id: int,
        target_tag_id: int,
        *,
        song_ids: list[int] | None = None,
    ) -> dict[str, int]:
        """Re-point assignments, removing collisions; return moved/skipped counts.

        ADR-014 duplicate-safe relink: source rows that would collide with an
        existing target row are deleted (``skipped``) before the remaining
        source rows are re-pointed to the target (``moved``). ``source_orphaned``
        is 1 when the source tag lost all of its assignments as a result of this
        operation (and was not already orphaned), else 0.

        The whole operation runs in one short repository-owned transaction.
        Returns ``{"moved": int, "skipped": int, "source_orphaned": int}``.
        """
        with map_persistence_exceptions(self._session):
            with self._session.begin_nested():
                target_edges = _ST.alias("target_song_tags")

                in_scope = [_ST.c.tag_id == source_tag_id]
                if song_ids is not None:
                    in_scope.append(_ST.c.song_id.in_(song_ids))

                source_total = (
                    self._session.execute(select(func.count()).select_from(_ST).where(*in_scope)).scalar() or 0
                )

                collision = exists(
                    select(1)
                    .select_from(target_edges)
                    .where(
                        target_edges.c.song_id == _ST.c.song_id,
                        target_edges.c.tag_id == target_tag_id,
                    )
                )
                skipped = (
                    self._session.execute(
                        select(func.count()).select_from(_ST).where(*in_scope).where(collision)
                    ).scalar()
                    or 0
                )

                # Remove source rows that would collide with an existing target
                # row before moving the remaining source rows.  Merely excluding
                # those rows from UPDATE leaves the source assignment behind.
                delete_stmt = delete(_ST).where(*in_scope).where(collision)
                self._session.execute(delete_stmt)

                update_stmt = update(_ST).where(*in_scope).values(tag_id=target_tag_id)
                self._session.execute(update_stmt)

                remaining = (
                    self._session.execute(
                        select(func.count()).select_from(_ST).where(_ST.c.tag_id == source_tag_id)
                    ).scalar()
                    or 0
                )
            self._session.commit()
            source_orphaned = 1 if remaining == 0 and source_total > 0 else 0
            return {
                "moved": int(source_total - skipped),
                "skipped": int(skipped),
                "source_orphaned": int(source_orphaned),
            }

    # ── Facade support ──────────────────────────────────────────

    def get_genre_tags_for_songs(self, song_ids: list[int], *, namespace: str = "default") -> list[dict[str, Any]]:
        """Return genre tags assigned to the given song ids.

        Each row carries identity fields from ``tags`` plus edge metadata
        (confidence, source, created_at) from ``song_tags``. Genre is an
        ordinary tag, so the query is constrained to *namespace* (``default``
        for ordinary genre tags).
        """
        with map_persistence_exceptions(self._session):
            if not song_ids:
                return []
            stmt = (
                select(
                    _T.c.id,
                    _T.c.namespace,
                    _T.c.name,
                    _T.c.value,
                    _ST.c.confidence,
                    _ST.c.source,
                    _ST.c.created_at,
                )
                .join(_ST, _T.c.id == _ST.c.tag_id)
                .where(
                    _ST.c.song_id.in_(song_ids),
                    _T.c.name == "genre",
                    _T.c.namespace == namespace,
                )
            )
            result = self._session.execute(stmt)
            return [_tag_row_to_dto(r) for r in result.all()]

    # ── maintenance ─────────────────────────────────────────────

    def truncate_song_tag_assignments(self) -> None:
        """Delete all rows from ``song_tags``."""
        with map_persistence_exceptions(self._session):
            with self._session.begin_nested():
                self._session.execute(delete(_ST))
            self._session.commit()

    def count_songs_for_tag(self, tag_id: int) -> int:
        """Count song-tag assignments for a specific tag."""
        with map_persistence_exceptions(self._session):
            stmt = select(func.count()).select_from(_ST).where(_ST.c.tag_id == tag_id)
            result = self._session.execute(stmt)
            return result.scalar() or 0

    def count_songs_by_tag(self, tag_key: str, target_value: str, *, namespace: str) -> int:
        """Count distinct songs assigned to tags matching *tag_key*, *target_value*, and *namespace*."""
        with map_persistence_exceptions(self._session):
            stmt = (
                select(func.count(func.distinct(_ST.c.song_id)))
                .join(_T, _T.c.id == _ST.c.tag_id)
                .where(
                    _T.c.namespace == namespace,
                    _T.c.name == tag_key,
                    _T.c.value == target_value,
                )
            )
            result = self._session.execute(stmt)
            return result.scalar() or 0

    def get_song_tag_edges_for_tags(
        self,
        tag_ids: list[int],
        *,
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        """Return song-tag edge rows for the given tag ids.

        Each dict contains ``song_id``, ``tag_id``, ``confidence``, and ``source``.
        """
        with map_persistence_exceptions(self._session):
            if not tag_ids:
                return []
            stmt = select(
                _ST.c.song_id,
                _ST.c.tag_id,
                _ST.c.confidence,
                _ST.c.source,
            ).where(_ST.c.tag_id.in_(tag_ids))
            if limit is not None:
                stmt = stmt.limit(limit)
            result = self._session.execute(stmt)
            return [
                {
                    "song_id": r[0],
                    "tag_id": r[1],
                    "confidence": r[2],
                    "source": r[3],
                }
                for r in result.all()
            ]
