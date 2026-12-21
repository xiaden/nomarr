"""PostgreSQL sync engine factory, session factory, and session generator.

PostgreSQL sync engine factory for Nomarr.
"""

import re
from collections.abc import Generator
from typing import Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import ORMExecuteState, Session, sessionmaker
from sqlalchemy.sql.elements import TextClause

from nomarr.helpers.telemetry import trace_engine


def create_pg_engine(
    database_url: str,
    echo: bool = False,
    pool_size: int = 5,
    max_overflow: int = 10,
) -> Engine:
    """Create a configured sync PostgreSQL engine.

    Args:
        database_url: Full connection string (e.g.
            ``postgresql+psycopg2://user:pass@host:5432/db``).
        echo: If ``True``, log all SQL statements (default: ``False``).
        pool_size: Connection pool size (default: 5).
        max_overflow: Max overflow connections beyond pool_size (default: 10).

    Returns:
        Configured Engine instance.

    """
    engine = create_engine(
        database_url,
        echo=echo,
        pool_size=pool_size,
        max_overflow=max_overflow,
        pool_pre_ping=True,
        # JIT compiling a plan costs 0.1-0.3 s up front, more than the short reads
        # behind the web pages take to run: the re-acquire list ran 389 ms with it
        # and 62 ms without.
        connect_args={
            "options": "-c statement_timeout=30000 -c jit=off",
        },
    )
    trace_engine(engine)
    return engine


def session_factory(
    engine: Engine,
) -> sessionmaker[Session]:
    """Create a sync session factory bound to the given engine.

    Args:
        engine: Engine instance from :func:`create_pg_engine`.

    Returns:
        Sync sessionmaker with ``expire_on_commit=False``.

    """
    from nomarr.persistence.sql.exceptions import WROTE_KEY

    factory = sessionmaker(
        bind=engine,
        expire_on_commit=False,
        info={WROTE_KEY: False},
    )
    _track_writes(factory)
    return factory


def _track_writes(factory: sessionmaker[Session]) -> None:
    """Flag each transaction that writes, so read-only ones can be closed early.

    ``map_persistence_exceptions`` ends transactions that only read; the flag
    keeps it from touching any transaction with pending writes.
    """
    from nomarr.persistence.sql.exceptions import WROTE_KEY

    # do_orm_execute fires before the connection begins, so the flag is reset
    # when a root transaction ends rather than when one begins.
    @event.listens_for(factory, "after_transaction_end")
    def _reset(session: Session, transaction: Any) -> None:
        if transaction.parent is None:
            session.info[WROTE_KEY] = False

    @event.listens_for(factory, "do_orm_execute")
    def _mark_statement(state: ORMExecuteState) -> None:
        if not _is_plain_read(state):
            state.session.info[WROTE_KEY] = True

    @event.listens_for(factory, "after_flush")
    def _mark_flush(session: Session, _context: Any) -> None:
        session.info[WROTE_KEY] = True


# Raw SQL that only reads. SET LOCAL lasts until the transaction ends, so closing
# the transaction after it loses nothing. Anything else (WITH, DML, DDL, plain SET)
# counts as a write and keeps the transaction open for its owner.
_READ_ONLY_TEXT = re.compile(r"^\s*(select\b|show\b|set\s+local\b)", re.IGNORECASE)


def _is_plain_read(state: ORMExecuteState) -> bool:
    """True for a statement that neither writes nor takes row locks."""
    statement = state.statement
    if isinstance(statement, TextClause):
        text = statement.text
        return (
            bool(_READ_ONLY_TEXT.match(text)) and "for update" not in text.lower() and "for share" not in text.lower()
        )
    if not state.is_select:
        return False
    # SELECT ... FOR UPDATE/SHARE holds locks its caller relies on until it commits.
    return getattr(statement, "_for_update_arg", None) is None


def get_session(
    session_factory: sessionmaker[Session],
) -> Generator[Session, None, None]:
    """Yield a :class:`Session` with automatic cleanup.

    Args:
        session_factory: Pre-configured sessionmaker (from
            :func:`session_factory`).

    Yields:
        Session bound to the engine.

    """
    session = session_factory()
    try:
        yield session
    finally:
        session.close()
