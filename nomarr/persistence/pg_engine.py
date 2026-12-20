"""PostgreSQL sync engine factory, session factory, and session generator.

PostgreSQL sync engine factory for Nomarr.
"""

from collections.abc import Generator
from typing import Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import ORMExecuteState, Session, sessionmaker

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
        connect_args={
            "options": "-c statement_timeout=30000",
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
        if not state.is_select:
            state.session.info[WROTE_KEY] = True

    @event.listens_for(factory, "after_flush")
    def _mark_flush(session: Session, _context: Any) -> None:
        session.info[WROTE_KEY] = True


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
