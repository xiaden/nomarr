"""Song path and song alchemy on PostgreSQL: seasonal songs stay out by default, queries stay cheap, no song is lost.

Seasonal songs stay out of every list that is not their season's.
"""

from __future__ import annotations

import numpy as np
import pytest
from sqlalchemy import create_engine, event, text

from nomarr.components.ml.vectors.ml_song_path_comp import SongPathError
from nomarr.helpers.constants.seasons import MARK_CONFIRMED
from nomarr.helpers.dataclasses.season_dataclass import SeasonalFilter
from nomarr.helpers.song_locator_codec import decode_song_locator
from nomarr.workflows.song_mix import SongMixSeedError, find_song_alchemy, find_song_path, find_song_path_wf

from .song_mix_seed import SeededLibrary, remove_library, seed_library

pytestmark = [pytest.mark.integration, pytest.mark.requires_database]

_COUNT = 800
_BACKBONE = "mixseason"


@pytest.fixture(scope="module")
def library(run_alembic_migrations, db):
    engine = create_engine(run_alembic_migrations)
    seeded = seed_library(engine, _BACKBONE, _COUNT, 32, artists=120, clusters=25)
    yield seeded
    remove_library(engine, seeded)
    engine.dispose()


@pytest.fixture
def mark(db, library):
    """Mark songs as confirmed Christmas songs; every mark is cleared after the test."""
    marked: list = []

    def _mark(*indexes: int) -> None:
        songs = [library.songs[i] for i in indexes]
        db.seasonal.set_marks(songs, season="christmas", status=MARK_CONFIRMED, source="user")
        marked.extend(songs)

    yield _mark
    if marked:
        db.seasonal.set_marks(marked, season=None, status=None, source=None)


def _indexes(songs) -> list[int]:
    return [
        int(decode_song_locator(s["nomarr_file_key"] or "").path.removeprefix("s").removesuffix(".flac")) for s in songs
    ]


def _far_pair(library: SeededLibrary) -> tuple[int, int]:
    return 0, int(np.argmin(library.vectors @ library.vectors[0]))


@pytest.mark.spec("20261223-055921-confirmed-seasonal-songs-are-left-out-of-every-list-that-is-not-their-se")
@pytest.mark.proves(
    "A request leaves them out unless a starting song is itself confirmed for such a season or the request asks to include them."
)
def test_a_seasonal_song_on_the_way_is_left_out_of_a_path_unless_included_or_an_endpoint(library, db, mark) -> None:
    start, end = _far_pair(library)
    plain = _indexes(
        find_song_path(library.songs[start], library.songs[end], 15, _BACKBONE, db, kept_out=("christmas",))
    )
    middle = plain[7]
    mark(middle)
    by_default = _indexes(
        find_song_path(library.songs[start], library.songs[end], 15, _BACKBONE, db, kept_out=("christmas",))
    )
    included = _indexes(find_song_path(library.songs[start], library.songs[end], 15, _BACKBONE, db, kept_out=()))
    assert middle not in by_default
    assert len(by_default) == 15
    assert middle in included
    assert included == plain
    mark(start)  # a seasonal endpoint turns the exclusion off
    assert middle in _indexes(
        find_song_path(library.songs[start], library.songs[end], 15, _BACKBONE, db, kept_out=("christmas",))
    )


@pytest.mark.spec("20261223-055921-confirmed-seasonal-songs-are-left-out-of-every-list-that-is-not-their-se")
@pytest.mark.proves(
    "A request leaves them out unless a starting song is itself confirmed for such a season or the request asks to include them."
)
def test_a_seasonal_end_song_turns_the_exclusion_off_too(library, db, mark) -> None:
    start, end = _far_pair(library)
    plain = _indexes(
        find_song_path(library.songs[start], library.songs[end], 15, _BACKBONE, db, kept_out=("christmas",))
    )
    mark(plain[7], end)
    assert plain[7] in _indexes(
        find_song_path(library.songs[start], library.songs[end], 15, _BACKBONE, db, kept_out=("christmas",))
    )


@pytest.mark.spec("20261223-055921-confirmed-seasonal-songs-are-left-out-of-every-list-that-is-not-their-se")
@pytest.mark.proves(
    "A request leaves them out unless a starting song is itself confirmed for such a season or the request asks to include them."
)
def test_a_seasonal_song_is_left_out_of_an_alchemy_mix_unless_included_or_added(library, db, mark) -> None:
    a, b = 0, 400
    plain = _indexes(find_song_alchemy([(library.songs[a], 1.0)], [], 30, _BACKBONE, db, kept_out=("christmas",)))
    nearest = plain[0]
    mark(nearest)
    assert nearest not in _indexes(
        find_song_alchemy([(library.songs[a], 1.0)], [], 30, _BACKBONE, db, kept_out=("christmas",))
    )
    included = find_song_alchemy([(library.songs[a], 1.0)], [], 30, _BACKBONE, db, kept_out=())
    assert nearest in _indexes(included)
    # a seasonal song among the added ones turns the exclusion off
    mark(b)
    with_seasonal_added = find_song_alchemy(
        [(library.songs[a], 1.0), (library.songs[b], 1.0)], [], 30, _BACKBONE, db, kept_out=("christmas",)
    )
    include_all = find_song_alchemy(
        [(library.songs[a], 1.0), (library.songs[b], 1.0)], [], 30, _BACKBONE, db, kept_out=()
    )
    assert _indexes(with_seasonal_added) == _indexes(include_all)


@pytest.mark.spec("20261223-055921-confirmed-seasonal-songs-are-left-out-of-every-list-that-is-not-their-se")
@pytest.mark.proves(
    "A request leaves them out unless a starting song is itself confirmed for such a season or the request asks to include them."
)
def test_a_seasonal_subtracted_song_does_not_turn_the_exclusion_off(library, db, mark) -> None:
    a, b = 0, 400
    plain = _indexes(
        find_song_alchemy(
            [(library.songs[a], 1.0)], [(library.songs[b], 1.0)], 30, _BACKBONE, db, kept_out=("christmas",)
        )
    )
    mark(plain[0], b)
    assert plain[0] not in _indexes(
        find_song_alchemy(
            [(library.songs[a], 1.0)], [(library.songs[b], 1.0)], 30, _BACKBONE, db, kept_out=("christmas",)
        )
    )


class _Statements:
    """The SQL statements an engine runs while it is attached."""

    def __init__(self, engine) -> None:
        self.engine = engine
        self.seen: list[tuple[str, object]] = []

    def _record(self, _conn, _cursor, statement, parameters, _context, _many) -> None:
        self.seen.append((statement, parameters))

    def __enter__(self) -> _Statements:
        event.listen(self.engine, "before_cursor_execute", self._record)
        return self

    def __exit__(self, *_exc) -> None:
        event.remove(self.engine, "before_cursor_execute", self._record)

    def data_statements(self) -> list[tuple[str, object]]:
        return [s for s in self.seen if not s[0].lstrip().upper().startswith(("SET ", "BEGIN", "COMMIT", "ROLLBACK"))]


@pytest.mark.spec("20261224-131634-song-path-and-song-alchemy-build-playlists-by-moving-through-the-sound-s")
@pytest.mark.proves("Both answer on a library of tens of thousands of songs in well under a second.")
def test_the_neighbour_query_uses_the_hnsw_index_with_the_seasonal_condition(library, db) -> None:
    """The lateral lookup must stay an index scan with the exclusion inside it (planner forced off seq scans:
    the generated library is too small for cost to choose the index on its own)."""
    queries = library.vectors[:3]
    with _Statements(db._pg_engine) as statements:
        db.ml.search_neighbours_batch(
            _BACKBONE, queries, limit=40, seasonal=SeasonalFilter("exclude", ("christmas", "halloween"))
        )
    lateral = [s for s in statements.data_statements() if "LATERAL" in s[0]]
    assert len(lateral) == 1
    statement, parameters = lateral[0]
    assert "season_status" in statement
    with db._pg_engine.connect() as conn, conn.begin():
        conn.execute(text("SET LOCAL enable_seqscan = off"))
        conn.execute(text("SET LOCAL enable_sort = off"))
        plan = "\n".join(
            row[0]
            for row in conn.exec_driver_sql("EXPLAIN " + statement, parameters).all()  # type: ignore[arg-type]
        )
    assert f"ix_embeddings_cold_hnsw_{_BACKBONE}" in plan, plan


@pytest.mark.spec("20261225-100103-a-track-counts-as-talk-when-its-sound-is-closer-to-descriptions-of-talk-")
@pytest.mark.proves("Talk is left out inside the vector search, because filtering afterwards would return short lists.")
def test_both_searches_keep_the_hnsw_index_with_the_left_out_songs_inside(library, db) -> None:
    """The left-out condition is in the query itself, and the planner (seq scans forced off) still picks the index."""
    left_out = frozenset(library.songs[:40])
    with _Statements(db._pg_engine) as statements:
        db.ml.search_neighbours_batch(_BACKBONE, library.vectors[:3], limit=40, leave_out=left_out)
        db.ml.search_similar_vectors(_BACKBONE, library.vectors[0].tolist(), limit=40, leave_out=left_out)
    ordered = [s for s in statements.data_statements() if "ORDER BY" in s[0] and "embeddings" in s[0]]
    assert len(ordered) == 2
    for statement, parameters in ordered:
        assert "<> ALL" in statement or "!= ALL" in statement, statement
        with db._pg_engine.connect() as conn, conn.begin():
            conn.execute(text("SET LOCAL enable_seqscan = off"))
            conn.execute(text("SET LOCAL enable_sort = off"))
            plan = "\n".join(row[0] for row in conn.exec_driver_sql("EXPLAIN " + statement, parameters).all())  # type: ignore[arg-type]
        assert f"ix_embeddings_cold_hnsw_{_BACKBONE}" in plan, plan


@pytest.mark.spec("20261224-131634-song-path-and-song-alchemy-build-playlists-by-moving-through-the-sound-s")
@pytest.mark.proves(
    "A request they cannot honour is refused with the reason, and never answered with a shorter or different list."
)
def test_a_path_that_lost_a_song_is_an_error_not_a_shorter_path(library, db, monkeypatch) -> None:
    start, end = _far_pair(library)
    whole = find_song_path(library.songs[start], library.songs[end], 15, _BACKBONE, db, kept_out=("christmas",))
    real = find_song_path_wf.descriptors_for_locators

    def without(drop):
        return lambda database, locators: {k: v for k, v in real(database, locators).items() if k != drop}

    monkeypatch.setattr(find_song_path_wf, "descriptors_for_locators", without(library.songs[_indexes(whole)[7]]))
    with pytest.raises(SongPathError, match="no longer exist"):
        find_song_path(library.songs[start], library.songs[end], 15, _BACKBONE, db, kept_out=("christmas",))
    for gone in (start, end):
        monkeypatch.setattr(find_song_path_wf, "descriptors_for_locators", without(library.songs[gone]))
        with pytest.raises(SongMixSeedError):
            find_song_path(library.songs[start], library.songs[end], 15, _BACKBONE, db, kept_out=("christmas",))
