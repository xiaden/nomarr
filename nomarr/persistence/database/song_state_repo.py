"""SongStateRepository — manages song ↔ state assignments.

Uses the ``song_state_assignments`` junction table (M:N between songs
and states) and the ``song_states`` lookup table.

Method signatures follow the downstream intent-facade expectations rather than
legacy storage-oriented signatures.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, cast

from sqlalchemy import BigInteger, Table, delete, exists, func, literal, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from nomarr.helpers.constants.file_states import (
    ALL_STATE_VERTICES,
    AXIS_PAIRS,
    STATE_HYDRATED,
    STATE_NOT_HYDRATED,
    STATE_PROCESSED,
)
from nomarr.helpers.dto.repo_dto import SongStateAssignmentRow, SongStateRow
from nomarr.persistence.models.library import Library
from nomarr.persistence.models.song import Song
from nomarr.persistence.models.song_state import SongState
from nomarr.persistence.models.song_state_assignment import SongStateAssignment
from nomarr.persistence.models.worker_claim import WorkerClaim
from nomarr.persistence.sql.exceptions import map_persistence_exceptions
from nomarr.persistence.sql.primitives import insert_one

if TYPE_CHECKING:
    from collections.abc import Sequence

    from sqlalchemy import Select
    from sqlalchemy.engine import Row
    from sqlalchemy.orm import Session, scoped_session

_A: Table = SongStateAssignment.__table__  # type: ignore[assignment]  # Model.__table__ is typed as FromClause; we know it's Table
_S: Table = SongState.__table__  # type: ignore[assignment]  # Model.__table__ is typed as FromClause; we know it's Table


def next_song_in_state_statement(
    state: str,
    *,
    excluding_states: Sequence[str] = (),
    exclude_claimed: bool = False,
    library_id: int | None = None,
) -> Select[int]:
    """The claim query behind :meth:`SongStateRepository.next_song_id_in_state`.

    The songs in *state* are gathered first (a materialized CTE) and only they
    are joined, filtered and sorted. Filtering ``songs`` with ``IN (...)``
    instead let the planner sort the whole library by path and walk it until a
    match turned up: 145-340 ms per claim at 46k songs, run for every claim.
    """
    songs = cast("Table", Song.__table__)
    libraries = cast("Table", Library.__table__)
    claims = cast("Table", WorkerClaim.__table__)

    def in_states(names: Sequence[str]) -> Select[int]:
        return select(_A.c.song_id).join(_S, _S.c.id == _A.c.state_id).where(_S.c.name.in_(list(names)))

    candidates = in_states([state]).distinct().cte("candidates").prefix_with("MATERIALIZED")
    stmt = (
        select(songs.c.id)
        .select_from(candidates)
        .join(songs, songs.c.id == candidates.c.song_id)
        .join(libraries, libraries.c.id == songs.c.library_id)
    )
    if excluding_states:
        stmt = stmt.where(songs.c.id.not_in(in_states(excluding_states)))
    if exclude_claimed:
        claimed = exists().where(claims.c.value["file_id"].astext.cast(BigInteger) == songs.c.id)
        stmt = stmt.where(~claimed)
    if library_id is not None:
        stmt = stmt.where(songs.c.library_id == library_id)
    return stmt.order_by(
        func.coalesce(libraries.c.name, literal("")).collate("C"),
        func.coalesce(libraries.c.path, literal("")).collate("C"),  # domain root_path
        songs.c.normalized_path.collate("C"),
    ).limit(1)


_NEGATIVE_STATE_VERTICES = tuple(negative for _, negative in AXIS_PAIRS.values())
_STATE_DESCRIPTIONS = {
    "processed": "Tags have been applied",
    "not_processed": "Tags have not been applied",
    "calibrated": "Tags have been calibrated",
    "not_calibrated": "Tags have not been calibrated",
    "written": "Tags written to file metadata",
    "not_written": "Tags not written to file metadata",
    "tags_current": "Tags are current for the song",
    "tags_not_fresh": "Tags are not fresh for the song",
    "hydrated": "Song metadata has been hydrated",
    "not_hydrated": "Song metadata has not been hydrated",
    "scanned": "Song has been scanned",
    "not_scanned": "Song has not been scanned",
    "vectors_extracted": "Embedding vectors have been extracted",
    "not_vectors_extracted": "Embedding vectors have not been extracted",
    "errored": "Processing error occurred",
    "not_errored": "No processing error",
}


def _assignment_row_to_dto(row: Row) -> SongStateAssignmentRow:
    """Convert a SQLAlchemy ``Row`` to a ``SongStateAssignmentRow``."""
    m = row._mapping
    return SongStateAssignmentRow(
        id=m["id"],
        song_id=m["song_id"],
        state_id=m["state_id"],
        created_at=m["created_at"],
    )


def _state_row_to_dto(row: Row) -> SongStateRow:
    """Convert a SQLAlchemy ``Row`` to a ``SongStateRow``."""
    m = row._mapping
    return SongStateRow(
        id=m["id"],
        name=m["name"],
        description=m["description"],
    )


class SongStateRepository:
    """Repository for ``song_states`` and ``song_state_assignments``."""

    def __init__(self, session: scoped_session[Session]) -> None:
        self._session = session

    def get_song_states(self, song_id: int) -> set[str]:
        """Return all state names assigned to one song."""
        with map_persistence_exceptions(self._session):
            stmt = select(_S.c.name).join(_A, _S.c.id == _A.c.state_id).where(_A.c.song_id == song_id)
            result = self._session.execute(stmt)
            return {row[0] for row in result.all()}

    def get_song_states_for_songs(self, song_ids: list[int]) -> dict[int, set[str]]:
        """Return ``{song_id: {state_names}}`` for a batch of song ids."""
        with map_persistence_exceptions(self._session):
            if not song_ids:
                return {}
            stmt = select(_A.c.song_id, _S.c.name).join(_S, _S.c.id == _A.c.state_id).where(_A.c.song_id.in_(song_ids))
            result = self._session.execute(stmt)
            mapping: dict[int, set[str]] = {}
            for r in result.all():
                mapping.setdefault(r[0], set()).add(r[1])
            return mapping

    def list_songs_in_state(self, state: str, *, limit: int | None = None) -> list[int]:
        """Return song ids assigned to *state*."""
        with map_persistence_exceptions(self._session):
            stmt = select(_A.c.song_id).join(_S, _S.c.id == _A.c.state_id).where(_S.c.name == state)
            if limit is not None:
                stmt = stmt.limit(limit)
            result = self._session.execute(stmt)
            return [row[0] for row in result.all()]

    def next_song_id_in_state(
        self,
        state: str,
        *,
        excluding_states: Sequence[str] = (),
        exclude_claimed: bool = False,
        library_id: int | None = None,
    ) -> int | None:
        """The first song in *state* (and none of *excluding_states*), in one query.

        Order matches ``LibrarySongsAPI.list_songs_with_state``: library name,
        root path, normalized path, compared byte-wise with NULL as "".
        ``exclude_claimed`` skips songs with any worker claim, typed or not.
        """
        stmt = next_song_in_state_statement(
            state, excluding_states=excluding_states, exclude_claimed=exclude_claimed, library_id=library_id
        )
        with map_persistence_exceptions(self._session):
            row = self._session.execute(stmt).first()
            return int(row[0]) if row is not None else None

    def count_distinct_songs_in_state(self, state: str, *, library_id: int | None = None) -> int:
        """Count distinct songs in *state* (whose library exists), in one query."""
        songs = cast("Table", Song.__table__)
        libraries = cast("Table", Library.__table__)
        with map_persistence_exceptions(self._session):
            in_state = select(_A.c.song_id).join(_S, _S.c.id == _A.c.state_id).where(_S.c.name == state)
            stmt = (
                select(func.count(func.distinct(func.row(songs.c.library_id, songs.c.normalized_path))))
                .select_from(songs.join(libraries, libraries.c.id == songs.c.library_id))
                .where(songs.c.id.in_(in_state))
            )
            if library_id is not None:
                stmt = stmt.where(songs.c.library_id == library_id)
            return int(self._session.execute(stmt).scalar_one())

    def list_song_ids_in_state_by_activity(self, state: str, *, limit: int, library_id: int | None = None) -> list[int]:
        """The *limit* songs in *state* with the newest scan or tag activity.

        Order matches ``LibrarySongsAPI.list_songs_with_state(order_by_activity=True)``:
        activity descending, then library name and normalized path compared
        byte-wise with NULL as "". Songs whose library row is gone are skipped.
        """
        songs = cast("Table", Song.__table__)
        libraries = cast("Table", Library.__table__)
        in_state = select(_A.c.song_id).join(_S, _S.c.id == _A.c.state_id).where(_S.c.name == state)
        activity = func.greatest(func.coalesce(songs.c.scanned_at, 0), func.coalesce(songs.c.last_tagged_at, 0))
        stmt = (
            select(songs.c.id)
            .join(libraries, libraries.c.id == songs.c.library_id)
            .where(songs.c.id.in_(in_state))
            .order_by(
                activity.desc(),
                func.coalesce(libraries.c.name, "").collate("C"),
                songs.c.normalized_path.collate("C"),
            )
            .limit(limit)
        )
        if library_id is not None:
            stmt = stmt.where(songs.c.library_id == library_id)
        with map_persistence_exceptions(self._session):
            return [row[0] for row in self._session.execute(stmt).all()]

    def count_songs_in_states_by_library(self, states: Sequence[str]) -> dict[tuple[int, str], int]:
        """``{(library id, state): songs}`` for songs in each of *states*; songs whose library is gone are skipped."""
        songs = cast("Table", Song.__table__)
        libraries = cast("Table", Library.__table__)
        stmt = (
            select(songs.c.library_id, _S.c.name, func.count(func.distinct(_A.c.song_id)))
            .select_from(
                _A.join(_S, _S.c.id == _A.c.state_id)
                .join(songs, songs.c.id == _A.c.song_id)
                .join(libraries, libraries.c.id == songs.c.library_id)
            )
            .where(_S.c.name.in_(list(states)))
            .group_by(songs.c.library_id, _S.c.name)
        )
        with map_persistence_exceptions(self._session):
            return {(int(r[0]), str(r[1])): int(r[2]) for r in self._session.execute(stmt).all()}

    def list_library_song_ids_in_states(
        self, library_id: int, states: Sequence[str], *, limit: int | None = None
    ) -> list[int]:
        """Distinct ids of the library's songs in any of *states*, ordered by normalized path."""
        songs = cast("Table", Song.__table__)
        with map_persistence_exceptions(self._session):
            inner = select(_A.c.song_id).join(_S, _S.c.id == _A.c.state_id).where(_S.c.name.in_(list(states)))
            stmt = (
                select(songs.c.id)
                .where(songs.c.library_id == library_id, songs.c.id.in_(inner))
                .order_by(songs.c.normalized_path)
            )
            if limit is not None:
                stmt = stmt.limit(limit)
            return [row[0] for row in self._session.execute(stmt).all()]

    def count_library_songs_in_states(self, library_id: int, states: Sequence[str]) -> int:
        """Count the library's distinct songs in any of *states*."""
        songs = cast("Table", Song.__table__)
        with map_persistence_exceptions(self._session):
            inner = select(_A.c.song_id).join(_S, _S.c.id == _A.c.state_id).where(_S.c.name.in_(list(states)))
            stmt = (
                select(func.count()).select_from(songs).where(songs.c.library_id == library_id, songs.c.id.in_(inner))
            )
            return int(self._session.execute(stmt).scalar() or 0)

    def count_songs_in_state(self, state: str) -> int:
        """Count songs assigned to *state*."""
        with map_persistence_exceptions(self._session):
            stmt = select(func.count()).select_from(_A).join(_S, _S.c.id == _A.c.state_id).where(_S.c.name == state)
            result = self._session.execute(stmt)
            return result.scalar() or 0

    def assign_state(self, song_id: int, state: str) -> None:
        """Assign a state (by name) to a song.

        Resolves the state name to its ``state_id`` via the
        ``song_states`` lookup table, then inserts an assignment.
        """
        with map_persistence_exceptions(self._session):
            with self._session.begin_nested():
                # Resolve state name → id
                stmt = select(_S.c.id).where(_S.c.name == state)
                result = self._session.execute(stmt)
                row = result.fetchone()
                if row is None:
                    msg = f"Unknown song state: {state!r}"
                    raise ValueError(msg)
                state_id = row[0]

                payload = {
                    "song_id": song_id,
                    "state_id": state_id,
                    "created_at": int(time.time() * 1000),
                }
                insert_one(_A, payload, session=self._session)
            self._session.commit()

    def assign_states(self, song_ids: list[int], state: str) -> None:
        """Atomically and idempotently assign *state* to all *song_ids*.

        A single transaction prevents a duplicate assignment from leaving a
        batch partially applied.  Conflict-safe insertion also makes retries
        and duplicate song ids harmless.
        """
        with map_persistence_exceptions(self._session):
            if not song_ids:
                return

            with self._session.begin_nested():
                state_stmt = select(_S.c.id).where(_S.c.name == state)
                state_row = self._session.execute(state_stmt).fetchone()
                if state_row is None:
                    msg = f"Unknown song state: {state!r}"
                    raise ValueError(msg)

                unique_song_ids = list(dict.fromkeys(song_ids))
                now_ms = int(time.time() * 1000)
                rows = [
                    {"song_id": song_id, "state_id": state_row[0], "created_at": now_ms} for song_id in unique_song_ids
                ]
                self._session.execute(
                    pg_insert(_A).values(rows).on_conflict_do_nothing(index_elements=["song_id", "state_id"])
                )
            self._session.commit()

    def transition_state_for_songs(
        self,
        song_ids: list[int],
        from_state: str,
        to_state: str,
    ) -> None:
        """Atomically move songs between two poles of one state axis.

        Only ``from_state`` is removed; assignments for every other axis are
        preserved.  This is the repository operation behind the caller-facing
        transition intent and prevents the old remove-all/re-add data-loss
        behavior.
        """
        if (from_state, to_state) not in {(positive, negative) for positive, negative in AXIS_PAIRS.values()} | {
            (negative, positive) for positive, negative in AXIS_PAIRS.values()
        }:
            raise ValueError(f"Invalid state transition: {from_state!r} -> {to_state!r}")
        unique_song_ids = list(dict.fromkeys(song_ids))
        if not unique_song_ids:
            return

        with map_persistence_exceptions(self._session):
            with self._session.begin_nested():
                state_rows = self._session.execute(
                    select(_S.c.name, _S.c.id).where(_S.c.name.in_([from_state, to_state]))
                ).all()
                state_ids = {str(name): int(state_id) for name, state_id in state_rows}
                if len(state_ids) != 2:
                    missing = from_state if from_state not in state_ids else to_state
                    raise ValueError(f"Unknown song state: {missing!r}")
                self._session.execute(
                    delete(_A).where(
                        _A.c.song_id.in_(unique_song_ids),
                        _A.c.state_id == state_ids[from_state],
                    )
                )
                now_ms = int(time.time() * 1000)
                rows = [
                    {"song_id": song_id, "state_id": state_ids[to_state], "created_at": now_ms}
                    for song_id in unique_song_ids
                ]
                self._session.execute(
                    pg_insert(_A).values(rows).on_conflict_do_nothing(index_elements=["song_id", "state_id"])
                )
            self._session.commit()

    def set_state_for_songs(self, song_ids: list[int], state: str) -> None:
        """Set one axis pole while preserving all assignments on other axes."""
        axis_pair = next((pair for pair in AXIS_PAIRS.values() if state in pair), None)
        if axis_pair is None:
            raise ValueError(f"Unknown song state: {state!r}")
        opposite = axis_pair[1] if state == axis_pair[0] else axis_pair[0]
        self.transition_state_for_songs(song_ids, opposite, state)

    def replace_state_for_songs(self, song_ids: list[int], state: str) -> None:
        """Compatibility name for the axis-preserving state-set intent.

        State replacement never removes unrelated axes.  New callers should
        use :meth:`set_state_for_songs` or :meth:`transition_state_for_songs`.
        """
        self.set_state_for_songs(song_ids, state)

    def initialize_song_states(self, song_ids: list[int], *, commit: bool = True) -> None:
        """Ensure canonical state vertices and initial negative memberships exist.

        ``commit=False`` is reserved for a repository-owned composite intent
        that commits the song row and its initial assignments together.
        """
        unique_song_ids = list(dict.fromkeys(song_ids))
        if not unique_song_ids:
            return
        with map_persistence_exceptions(self._session):
            with self._session.begin_nested():
                self._session.execute(
                    pg_insert(_S)
                    .values([{"name": name, "description": _STATE_DESCRIPTIONS[name]} for name in ALL_STATE_VERTICES])
                    .on_conflict_do_nothing(index_elements=["name"])
                )
                state_rows = self._session.execute(
                    select(_S.c.name, _S.c.id).where(_S.c.name.in_(_NEGATIVE_STATE_VERTICES))
                )
                state_ids = {str(name): int(state_id) for name, state_id in state_rows}
                now_ms = int(time.time() * 1000)
                assignments = [
                    {"song_id": song_id, "state_id": state_ids[state], "created_at": now_ms}
                    for song_id in unique_song_ids
                    for state in _NEGATIVE_STATE_VERTICES
                    if state in state_ids
                ]
                self._session.execute(
                    pg_insert(_A).values(assignments).on_conflict_do_nothing(index_elements=["song_id", "state_id"])
                )
            if commit:
                self._session.commit()

    def transition_to_hydrated(self, song_ids: list[int]) -> None:
        """Atomically transition songs to ``hydrated`` without dropping other axes.

        For every song in *song_ids* this removes any ``not_hydrated``
        assignment (only if present) and establishes ``hydrated``.  All other
        state axes (processed, scanned, calibrated, …) are left untouched — it
        deliberately does NOT use :meth:`replace_state_for_songs` (which
        wipes every axis).  Idempotent: re-running on already-hydrated songs
        yields the same final assignments (insert is conflict-safe).

        Set-based: one query resolves the two state ids, one delete clears
        ``not_hydrated``, one bulk insert establishes ``hydrated``.

        UoW-safe: never commits internally — the caller's unit of work owns
        the transaction.

        Args:
            song_ids: Songs to transition to ``hydrated``.

        """
        unique_song_ids = list(dict.fromkeys(song_ids))
        if not unique_song_ids:
            return

        # Hydration can be the first state operation after a database is
        # created.  Seed the two vertices this transition needs rather than
        # silently treating an empty lookup table as success.
        state_rows = [
            {"name": STATE_HYDRATED, "description": "Song metadata has been hydrated"},
            {"name": STATE_NOT_HYDRATED, "description": "Song metadata has not been hydrated"},
        ]
        self._session.execute(pg_insert(_S).values(state_rows).on_conflict_do_nothing(index_elements=["name"]))

        # Resolve both state names → ids in ONE query.
        state_stmt = select(_S.c.name, _S.c.id).where(_S.c.name.in_([STATE_HYDRATED, STATE_NOT_HYDRATED]))
        state_ids: dict[str, int] = {str(name): int(sid) for name, sid in self._session.execute(state_stmt)}
        hydrated_id = state_ids.get(STATE_HYDRATED)
        not_hydrated_id = state_ids.get(STATE_NOT_HYDRATED)

        # Drop not_hydrated membership only (other axes preserved).
        if not_hydrated_id is not None:
            self._session.execute(
                delete(_A).where(
                    _A.c.song_id.in_(unique_song_ids),
                    _A.c.state_id == not_hydrated_id,
                )
            )

        # Establish hydrated (conflict-safe ⇒ idempotent).
        if hydrated_id is not None:
            now_ms = int(time.time() * 1000)
            rows = [{"song_id": sid, "state_id": hydrated_id, "created_at": now_ms} for sid in unique_song_ids]
            self._session.execute(
                pg_insert(_A).values(rows).on_conflict_do_nothing(index_elements=["song_id", "state_id"])
            )

    def remove_states_for_songs(self, song_ids: list[int]) -> int:
        """Delete all state assignments for the given song ids."""
        with map_persistence_exceptions(self._session):
            if not song_ids:
                return 0
            unique_song_ids = list(dict.fromkeys(song_ids))
            with self._session.begin_nested():
                count_stmt = select(func.count()).select_from(_A).where(_A.c.song_id.in_(unique_song_ids))
                deleted_count = int(self._session.execute(count_stmt).scalar() or 0)
                self._session.execute(delete(_A).where(_A.c.song_id.in_(unique_song_ids)))
            self._session.commit()
            return deleted_count

    def remove_state_for_songs(self, song_ids: list[int], state: str) -> None:
        """Delete one named state assignment from the given songs."""
        with map_persistence_exceptions(self._session):
            if not song_ids:
                return
            with self._session.begin_nested():
                state_ids = select(_S.c.id).where(_S.c.name == state)
                stmt = delete(_A).where(
                    _A.c.song_id.in_(song_ids),
                    _A.c.state_id.in_(state_ids),
                )
                self._session.execute(stmt)
            self._session.commit()

    def bootstrap_states(self, song_ids: list[int]) -> None:
        """Ensure the 16 canonical axis-pair state vertices exist.

        If ``song_states`` is empty, seeds the 16 vertices from
        ``ALL_STATE_VERTICES`` (bare axis names, one row per name with a
        description), then assigns the positive (``processed``) vertex to
        each song id in *song_ids*. If the table is already non-empty, this
        is a no-op.
        """
        with map_persistence_exceptions(self._session):
            with self._session.begin_nested():
                # Check if states already exist
                count_stmt = select(func.count()).select_from(_S)
                result = self._session.execute(count_stmt)
                if (result.scalar() or 0) > 0:
                    return

                for name in ALL_STATE_VERTICES:
                    insert_one(_S, {"name": name, "description": _STATE_DESCRIPTIONS[name]}, session=self._session)

                # Assign the positive vertex (STATE_PROCESSED) to each song.
                state_stmt = select(_S.c.id).where(_S.c.name == STATE_PROCESSED)
                state_result = self._session.execute(state_stmt)
                state_row = state_result.fetchone()
                if state_row is not None:
                    processed_state_id = state_row[0]
                    for song_id in song_ids:
                        payload = {
                            "song_id": song_id,
                            "state_id": processed_state_id,
                            "created_at": int(time.time() * 1000),
                        }
                        insert_one(_A, payload, session=self._session)
            self._session.commit()

    def count_for_song_and_state(self, song_id: int, state_tag_id: int) -> int:
        """Count assignments for a specific song + state-id combination."""
        with map_persistence_exceptions(self._session):
            stmt = (
                select(func.count())
                .select_from(_A)
                .where(
                    _A.c.song_id == song_id,
                    _A.c.state_id == state_tag_id,
                )
            )
            result = self._session.execute(stmt)
            return result.scalar() or 0

    def ensure_song_state(self, song_id: int, state: str) -> None:
        """Assign *state* to a song only if it has no state assignment yet.

        Used during song upsert to initialize newly created songs with their
        default processing state.  Songs that already carry at least one state
        assignment are left untouched.
        """
        with map_persistence_exceptions(self._session):
            stmt = select(func.count()).select_from(_A).where(_A.c.song_id == song_id)
            result = self._session.execute(stmt)
            if (result.scalar() or 0) > 0:
                return
            self.assign_state(song_id, state)

    def truncate_assignments(self) -> None:
        """Delete all rows from ``song_state_assignments``."""
        with map_persistence_exceptions(self._session):
            with self._session.begin_nested():
                self._session.execute(delete(_A))
            self._session.commit()
