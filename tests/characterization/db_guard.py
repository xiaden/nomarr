"""Tests only ever write to a database whose name says it is disposable.

Tests that remove every library run against whatever ``NOMARR_TEST_DATABASE_URL`` names, so a wrong value
could wipe a real library. A live Nomarr database is named after the app (``nomarr``); every database the
tests create is ``*_test``. So an override that names any other database is refused before a single statement
runs.
"""

from __future__ import annotations

from sqlalchemy.engine import make_url

DISPOSABLE_SUFFIX = "_test"


class NotATestDatabaseError(RuntimeError):
    """The URL points at a database the tests must not touch."""


def require_test_database(url: str) -> str:
    """Return *url* when its database name ends in ``_test``; otherwise raise."""
    name = make_url(url).database or ""
    if not name.endswith(DISPOSABLE_SUFFIX):
        msg = (
            f"refusing to run tests against database {name!r}: test fixtures delete every library, "
            f"so only a database named '*{DISPOSABLE_SUFFIX}' may be used (NOMARR_TEST_DATABASE_URL)"
        )
        raise NotATestDatabaseError(msg)
    return url
