"""Map SQLAlchemy exceptions to persistence-layer domain exceptions.

Translates engine-specific SQLAlchemy errors into the storage-agnostic
exceptions defined in ``nomarr.helpers.exceptions`` so callers above
the persistence boundary never see SQLAlchemy types.

The primary translation mechanism is :func:`map_persistence_exceptions`,
a context manager that uses PostgreSQL error codes (pgcodes) to
discriminate between different failure modes.
"""

from __future__ import annotations

import logging
from contextlib import contextmanager
from typing import TYPE_CHECKING

from sqlalchemy.exc import IntegrityError, NoResultFound, OperationalError, ProgrammingError, SQLAlchemyError
from sqlalchemy.orm import scoped_session

from nomarr.helpers.exceptions import (
    AmbiguousCommitError,
    DatabaseStateError,
    DuplicateEntityError,
    EntityNotFoundError,
    ReferentialIntegrityError,
    RetryableDatabaseError,
)
from nomarr.persistence.exceptions import DuplicateKeyError, PersistenceError

if TYPE_CHECKING:
    from collections.abc import Iterator

    from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

# Session.info flag: True once the current transaction has executed a write.
WROTE_KEY = "nomarr_tx_wrote"


@contextmanager
def map_persistence_exceptions(session: Session | scoped_session[Session] | None = None) -> Iterator[None]:
    """Translate SQLAlchemy exceptions into domain exceptions.

    Catches SQLAlchemy exceptions raised inside the ``with`` block
    and re-raises the appropriate domain exception from
    ``nomarr.helpers.exceptions``.  The original exception chain is
    suppressed (``from None``) so SQLAlchemy internals never leak to
    callers above the persistence boundary.

    Translation table:

    * ``NoResultFound`` → ``EntityNotFoundError``
    * ``IntegrityError`` with pgcode 23505 (unique_violation) → ``DuplicateEntityError``
    * ``IntegrityError`` with pgcode 23503 (foreign_key_violation) → ``ReferentialIntegrityError``
    * ``IntegrityError`` with unknown/missing pgcode → ``DatabaseStateError`` (logged at WARNING)
    * SQLSTATE ``40001``/``40P01``/``55P03`` → ``RetryableDatabaseError``
    * SQLSTATE ``40003`` → ``AmbiguousCommitError``
    * ``OperationalError`` → ``DatabaseStateError``
    * ``ProgrammingError`` → ``DatabaseStateError``

    With ``session``, a transaction the block opens and only reads in is
    closed on exit, so reads never leave a connection idle in a transaction
    (which blocks index builds, VACUUM and DDL). A transaction that wrote is
    left open for its owner to commit, exactly as before. Write tracking comes
    from the session events installed by ``pg_engine.session_factory``.

    If the block raises, a transaction it opened is rolled back whether or not
    it wrote: nothing else owns it, and the request threads keep their session
    between requests, so an abandoned transaction would hold its pool
    connection until the process restarts.
    """
    actual = session() if isinstance(session, scoped_session) else session
    in_transaction = getattr(actual, "in_transaction", None)
    owns = callable(in_transaction) and in_transaction() is False
    try:
        with _translated():
            yield
    except BaseException:
        if owns and actual is not None and actual.in_transaction():
            _rollback_quietly(actual)
        raise
    if owns and actual is not None and actual.in_transaction() and not actual.info.get(WROTE_KEY, True):
        actual.rollback()


def _rollback_quietly(session: Session) -> None:
    """Roll back after a failure without hiding the failure behind a rollback error."""
    try:
        session.rollback()
    except Exception:
        logger.warning("Rollback after a failed database call also failed", exc_info=True)


@contextmanager
def _translated() -> Iterator[None]:
    """Translate SQLAlchemy exceptions raised in the block into domain exceptions."""
    try:
        yield
    except NoResultFound:
        raise EntityNotFoundError("Entity not found") from None
    except IntegrityError as e:
        pgcode = getattr(e.orig, "pgcode", None) if e.orig is not None else None
        if pgcode == "23505":
            raise DuplicateEntityError(f"Duplicate entity: {e}") from None
        if pgcode == "23503":
            raise ReferentialIntegrityError(f"Referential integrity violation: {e}") from None
        logger.warning("IntegrityError with unexpected pgcode=%s: %s", pgcode, e)
        raise DatabaseStateError(f"Database error (pgcode={pgcode}): {e}") from None
    except OperationalError as e:
        pgcode = getattr(e.orig, "pgcode", None) if e.orig is not None else None
        if pgcode in {"40001", "40P01", "55P03"}:
            raise RetryableDatabaseError(f"Database retryable failure (pgcode={pgcode})") from None
        if pgcode == "40003":
            raise AmbiguousCommitError("Database commit outcome is unknown") from None
        raise DatabaseStateError("Database operational error") from None
    except ProgrammingError as e:
        raise DatabaseStateError(f"Database programming error: {e}") from None


# ---------------------------------------------------------------------------
# Deprecated: use map_persistence_exceptions() instead.
#
# This synchronous function maps all IntegrityError to DuplicateKeyError
# without pgcode discrimination, which is incorrect for foreign-key and
# check-constraint violations.  It is retained only for callers that have
# not yet migrated to the context manager above.
# ---------------------------------------------------------------------------


def map_sqlalchemy_error(exc: SQLAlchemyError) -> PersistenceError:
    """Convert a SQLAlchemy exception into the appropriate domain exception.

    .. deprecated::
        Use :func:`map_persistence_exceptions` instead.  This function maps
        *all* ``IntegrityError`` exceptions to ``DuplicateKeyError`` without
        inspecting the PostgreSQL error code, which is incorrect for foreign-key
        and check-constraint violations.

    Args:
        exc: The SQLAlchemy exception caught during a database operation.

    Returns:
        A ``DuplicateKeyError`` for integrity-constraint violations,
        or a generic ``PersistenceError`` for all other SQLAlchemy errors.

    """
    if isinstance(exc, IntegrityError):
        return DuplicateKeyError(str(exc))
    return PersistenceError(str(exc))
