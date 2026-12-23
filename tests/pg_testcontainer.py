"""The throwaway PostgreSQL container that database tests start when no test database is given.

Tests run on a shared host, so the container must not be reachable from the network and must
not be able to take the host's memory:

- its port is published on 127.0.0.1 only (testcontainers' own ``with_bind_ports`` cannot name
  an interface, so the Docker port map is set directly);
- it has a memory cap (``TEST_PG_MEMORY_LIMIT``);
- the Ryuk reaper is off by default: testcontainers publishes Ryuk's control port on every
  interface and Ryuk deletes any container matching a filter sent to it. The ``with`` block
  below removes the container instead. Set ``TESTCONTAINERS_RYUK_DISABLED=false`` to turn
  Ryuk back on, for example in a CI job that may be killed mid-run.
"""

from __future__ import annotations

import os

from testcontainers.community.postgres import PostgresContainer

os.environ.setdefault("TESTCONTAINERS_RYUK_DISABLED", "true")

TEST_PG_IMAGE = "pgvector/pgvector:pg17"
TEST_PG_MEMORY_LIMIT = "2g"
TEST_PG_BIND_HOST = "127.0.0.1"


def loopback_postgres(*, username: str, password: str, dbname: str) -> PostgresContainer:
    """Return an unstarted pgvector container published on localhost only, with a memory cap.

    Use it as a context manager: ``with loopback_postgres(...) as pg:``.
    """
    pg = PostgresContainer(
        image=TEST_PG_IMAGE,
        username=username,
        password=password,
        dbname=dbname,
        port=5432,
        mem_limit=TEST_PG_MEMORY_LIMIT,
    )
    # Docker SDK port map: (host interface, None) = that interface, any free port.
    pg.ports = {str(pg.port): (TEST_PG_BIND_HOST, None)}  # type: ignore[dict-item]
    return pg


def loopback_postgres_url(pg: PostgresContainer) -> str:
    """SQLAlchemy psycopg2 URL of a started container from ``loopback_postgres``."""
    port = pg.get_exposed_port(pg.port)
    return f"postgresql+psycopg2://{pg.username}:{pg.password}@{TEST_PG_BIND_HOST}:{port}/{pg.dbname}"
