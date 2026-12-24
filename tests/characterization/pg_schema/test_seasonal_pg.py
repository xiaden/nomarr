"""Season marks live on the song row; confirmed ones narrow every vector search.

Seasonal songs stay out of every other playlist all year and appear only in the seasonal mix; inferred marks
wait for the user's review.
"""

from __future__ import annotations

import pytest
from sqlalchemy import text

from nomarr.helpers.constants.seasons import MARK_CONFIRMED, MARK_REJECTED, MARK_SUGGESTED
from nomarr.helpers.dataclasses.season_dataclass import SeasonalFilter, SeasonSuggestion
from nomarr.helpers.dataclasses.song_tag_dataclass import SongTagAssignment

pytestmark = [pytest.mark.requires_database, pytest.mark.characterization]


def _suggestion(song, season="christmas", source="tag", score=1.0):
    return SeasonSuggestion(song, season, source, "genre test", score)


@pytest.mark.spec("20261223-055921-seasonal-suggestions-are-reviewed-in-curate-accept-reject-mark-yourself-")
@pytest.mark.proves("rejecting keeps it out of later suggestions")
def test_suggestions_wait_for_review_and_decisions_are_remembered(db, seed_data) -> None:
    """Spec: suggestions affect nothing until accepted; a rejected song is never suggested again."""
    first, second, third = seed_data["song_identities"]
    stored = db.seasonal.replace_suggestions([_suggestion(first), _suggestion(second, "halloween", "text", 0.8)])
    assert stored == 2
    assert db.seasonal.list_confirmed() == {}

    # Spec: a suggestion is accepted, and from then on it is a confirmed mark of its season.
    assert db.seasonal.change_status([first], status=MARK_CONFIRMED, from_statuses=(MARK_SUGGESTED,)) == 1
    assert db.seasonal.list_confirmed() == {first: "christmas"}

    # Spec: a rejected suggestion keeps its rejection through the next scan.
    assert db.seasonal.change_status([second], status=MARK_REJECTED, from_statuses=(MARK_SUGGESTED,)) == 1
    db.seasonal.replace_suggestions([_suggestion(first, "halloween"), _suggestion(second), _suggestion(third)])
    total, suggested = db.seasonal.list_marks(status=MARK_SUGGESTED, limit=10)
    assert [m.song for m in suggested] == [third] and total == 1
    assert db.seasonal.list_confirmed() == {first: "christmas"}  # a scan never overwrites a mark
    _total, rejected = db.seasonal.list_marks(status=MARK_REJECTED, limit=10)
    assert [m.song for m in rejected] == [second]

    # Spec: the user's own mark replaces whatever the song had, and clearing forgets it.
    assert db.seasonal.set_marks([second], season="christmas", status=MARK_CONFIRMED, source="user") == 1
    assert db.seasonal.list_confirmed(["christmas"]).keys() == {first, second}
    assert db.seasonal.set_marks([first, second], season=None, status=None, source=None) == 2
    assert db.seasonal.list_confirmed() == {}
    db.seasonal.replace_suggestions([])
    assert db.seasonal.count_marks() == []


@pytest.mark.spec("20261224-111039-a-season-mark-a-person-made-is-never-erased-by-a-later-seasonal-scan")
@pytest.mark.proves("A mark a person made stays, also after they sent it back to review.")
def test_a_mark_a_person_put_back_to_review_survives_the_next_scan(db, seed_data) -> None:
    """Spec: "mark yourself" is the user's word; sending it back to review must not let a scan erase it."""
    first, second, _third = seed_data["song_identities"]
    db.seasonal.set_marks([first], season="christmas", status=MARK_CONFIRMED, source="user")
    db.seasonal.replace_suggestions([_suggestion(second)])
    assert db.seasonal.change_status([first, second], status=MARK_SUGGESTED, from_statuses=(MARK_CONFIRMED,)) == 1

    db.seasonal.replace_suggestions([])  # a scan that finds no evidence at all

    _total, suggested = db.seasonal.list_marks(status=MARK_SUGGESTED, limit=10)
    assert [(m.song, m.source) for m in suggested] == [(first, "user")]


@pytest.mark.spec("20261223-055921-seasonal-suggestions-are-reviewed-in-curate-accept-reject-mark-yourself-")
@pytest.mark.proves("Accepting turns a suggestion into a confirmed mark")
def test_a_status_change_only_moves_songs_in_a_listed_status(db, seed_data) -> None:
    """Spec: accepting a song that is not waiting for review changes nothing."""
    first, second, _third = seed_data["song_identities"]
    db.seasonal.set_marks([first], season="halloween", status=MARK_REJECTED, source="user")
    assert db.seasonal.change_status([first, second], status=MARK_CONFIRMED, from_statuses=(MARK_SUGGESTED,)) == 0
    assert db.seasonal.list_confirmed() == {}
    db.seasonal.set_marks([first], season=None, status=None, source=None)


def _embed(db, songs, backbone, vectors) -> None:
    repo = db._vector_repo
    for song, vector in zip(songs, vectors, strict=True):
        repo.insert_embedding(repo._resolve_song_storage_id(song), backbone, "model", vector)
    repo.drain_hot_to_cold(backbone)


def _cleanup_embeddings(db, backbone) -> None:
    db._scoped.execute(text("DELETE FROM embeddings WHERE backbone_id = :b"), {"b": backbone})
    db._scoped.execute(text(f"DROP INDEX IF EXISTS ix_embeddings_cold_hnsw_{backbone}"))
    db._scoped.commit()


@pytest.mark.spec("20261223-055921-confirmed-seasonal-songs-are-left-out-of-every-list-that-is-not-their-se")
@pytest.mark.spec("20261223-055921-the-seasonal-mix-is-built-from-the-user-s-own-taste-restricted-to-confir")
@pytest.mark.proves("Suggested and rejected marks never exclude anything.")
def test_searches_leave_out_confirmed_seasonal_songs_and_a_season_mix_keeps_only_its_own(db, seed_data) -> None:
    """Spec: the search leaves confirmed seasonal songs out; a season's search returns only its confirmed songs."""
    first, second, third = seed_data["song_identities"]
    backbone = "bb_seasonal"
    try:
        _embed(db, [first, second, third], backbone, [[1.0, 0.0], [0.9, 0.1], [0.0, 1.0]])
        query = [1.0, 0.0]

        def songs(**kw):
            return [m.song for m in db.ml.search_similar_vectors(backbone, query, limit=10, **kw)]

        assert songs() == [first, second, third]
        # Spec: a suggested or rejected song is not seasonal; it stays in everyday mixes.
        db.seasonal.set_marks([first], season="christmas", status=MARK_SUGGESTED, source="tag")
        db.seasonal.set_marks([second], season="halloween", status=MARK_REJECTED, source="user")
        everywhere = SeasonalFilter("exclude", ("halloween", "christmas"))
        assert songs(seasonal=everywhere) == [first, second, third]

        db.seasonal.set_marks([first], season="christmas", status=MARK_CONFIRMED, source="user")
        db.seasonal.set_marks([third], season="halloween", status=MARK_CONFIRMED, source="user")
        assert songs(seasonal=everywhere) == [second]
        # Spec: only the seasons the user keeps out are left out; Halloween's songs play all year here.
        assert songs(seasonal=SeasonalFilter("exclude", ("christmas",))) == [second, third]
        assert db.seasonal.list_confirmed(["christmas"]) == {first: "christmas"}
        assert songs(seasonal=None) == [first, second, third]
        # Spec: a season's mix holds that season's songs only, ranked by closeness.
        assert songs(seasonal=SeasonalFilter("only", ("christmas",))) == [first]
        assert songs(seasonal=SeasonalFilter("only", ("halloween",))) == [third]
        assert songs(seasonal=SeasonalFilter("only", ("nonesuch",))) == []
    finally:
        db.seasonal.set_marks(list(seed_data["song_identities"]), season=None, status=None, source=None)
        _cleanup_embeddings(db, backbone)


@pytest.mark.spec("20261223-055921-seasonal-suggestions-are-reviewed-in-curate-accept-reject-mark-yourself-")
@pytest.mark.proves("Accepting turns a suggestion into a confirmed mark")
def test_scan_suggests_from_tags_and_text_and_lists_them_by_strength(db, seed_data) -> None:
    """Spec: a scan reads genre, title, album and artist tags and stores suggestions, strongest evidence first."""
    from nomarr.facades.seasonal import SeasonalFacade

    class Config:
        def get(self, key, default=None):
            return {"pp_backbone_id": "bb_none"}.get(key, default)

    first, second, third = seed_data["song_identities"]
    db.library.replace_song_tags(
        first,
        [SongTagAssignment(name="genre", value="Christmas Music", namespace="default", confidence=1, source="file")],
    )
    db.library.replace_song_tags(
        second,
        [SongTagAssignment(name="title", value="Last Christmas", namespace="default", confidence=1, source="file")],
    )
    db.library.replace_song_tags(
        third, [SongTagAssignment(name="title", value="Santa Monica", namespace="default", confidence=1, source="file")]
    )
    facade = SeasonalFacade(db, Config())  # type: ignore[arg-type]
    result = facade.scan()
    assert result["songs_read"] >= 3
    page = facade.list_songs(status="suggested", season=None, source=None, limit=10)
    assert [(s["title"], s["source"]) for s in page["songs"]] == [("Last Christmas", "list"), ("", "genre")]
    # Spec: nothing is a mark until accepted.
    assert db.seasonal.list_confirmed() == {}
    facade.decide([s["file_id"] for s in page["songs"]], "confirm")
    assert set(db.seasonal.list_confirmed().values()) == {"christmas"}
    assert {s["season"]: s["songs"] for s in facade.seasons() if s["songs"]} == {"christmas": 2}
    facade.decide([s["file_id"] for s in page["songs"]], "clear")


@pytest.mark.spec("20261224-111039-removing-a-duplicate-passes-its-season-decision-to-the-kept-song")
@pytest.mark.proves("The kept song takes over the season decision of a removed copy unless it has one of its own.")
def test_a_kept_song_takes_over_a_removed_copys_decision_only_when_it_has_none(db, seed_data) -> None:
    """Spec: a seasonal song stays out of everyday lists; its copy being removed must not let it back in."""
    keep, copy, other = seed_data["song_identities"]
    db.seasonal.set_marks([copy], season="christmas", status=MARK_CONFIRMED, source="tag", reason="genre")

    assert db.seasonal.carry_decision(keep, [copy]) is True
    assert db.seasonal.list_confirmed() == {keep: "christmas", copy: "christmas"}
    _total, marks = db.seasonal.list_marks(status=MARK_CONFIRMED, limit=10)
    carried = next(m for m in marks if m.song == keep)
    assert (carried.season, carried.source, carried.reason) == ("christmas", "tag", "genre")

    # The kept song's own decision wins, even a rejection against a confirmed copy.
    db.seasonal.set_marks([keep], season="halloween", status=MARK_REJECTED, source="tag")
    assert db.seasonal.carry_decision(keep, [copy]) is False
    _total, rejected = db.seasonal.list_marks(status=MARK_REJECTED, limit=10)
    assert [(m.song, m.season) for m in rejected] == [(keep, "halloween")]

    # A suggestion is not a decision: it is replaced; and copies without a decision change nothing.
    db.seasonal.set_marks([keep], season=None, status=None, source=None)
    db.seasonal.replace_suggestions([_suggestion(keep, "halloween")])
    db.seasonal.replace_suggestions([_suggestion(keep, "halloween"), _suggestion(other)])
    assert db.seasonal.carry_decision(keep, [other]) is False
    assert db.seasonal.carry_decision(keep, [copy]) is True
    assert db.seasonal.list_confirmed(["christmas"]).keys() == {keep, copy}

    db.seasonal.set_marks([keep, copy, other], season=None, status=None, source=None)
    db.seasonal.replace_suggestions([])


@pytest.mark.spec("20261224-111123-a-person-s-season-decision-beats-other-sources-when-removed-copies-disag")
@pytest.mark.proves(
    "When removed copies disagree about a season, a mark the user set beats one from another source, and after that a confirmation beats a rejection."
)
def test_among_removed_copies_a_user_mark_beats_another_source_then_confirmed_beats_rejected(db, seed_data) -> None:
    """Spec: when copies disagree the person's word counts most, then a yes over a no."""
    keep, a, b = seed_data["song_identities"]
    db.seasonal.set_marks([a], season="christmas", status=MARK_CONFIRMED, source="tag")
    db.seasonal.set_marks([b], season="halloween", status=MARK_REJECTED, source="user")
    assert db.seasonal.carry_decision(keep, [a, b]) is True
    _total, rejected = db.seasonal.list_marks(status=MARK_REJECTED, limit=10)
    assert [(m.song, m.season, m.source) for m in rejected if m.song == keep] == [(keep, "halloween", "user")]

    db.seasonal.set_marks([keep, a, b], season=None, status=None, source=None)
    db.seasonal.set_marks([a], season="christmas", status=MARK_REJECTED, source="text")
    db.seasonal.set_marks([b], season="halloween", status=MARK_CONFIRMED, source="text")
    assert db.seasonal.carry_decision(keep, [a, b]) is True
    assert db.seasonal.list_confirmed() == {keep: "halloween", b: "halloween"}

    db.seasonal.set_marks([keep, a, b], season=None, status=None, source=None)
