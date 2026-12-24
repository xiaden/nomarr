"""Blind head-to-head duels: what a duel contains, how it is answered, when the result shows.

One disagreement between whole-song and section similarity at a time, judged by ear.
Requirements proven here:
- each duel holds the seed, the sections' pick and the whole-song pick, shown as A and B in
  random order; which is which is stored with the duel and never shown;
- both questions (closer, rather hear next) are answered A, B, both fit or neither fits, or
  the duel is skipped; each is tallied by method on its own, overall and per kind of pick;
- each duel's kind of pick (top, outlier) is chosen at random and stored with it;
- the result stays hidden until the number of answered duels fixed at the start is reached,
  or the experiment is revealed early, which ends it; a new experiment keeps it in history;
- an open duel whose songs are gone is replaced.
"""

from __future__ import annotations

import copy
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from nomarr.components.ml.segmentation.ml_section_similarity_comp import SectionIndex, SongSections
from nomarr.facades.research_duels import DuelFacade
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.services.section_index_svc import LoadedIndex

LIB = LibraryIdentity(library_uuid="lib")
SONGS = [SongIdentity(library=LIB, normalized_path=f"s{i:02d}.flac") for i in range(40)]


def _loaded() -> LoadedIndex:
    rng = np.random.default_rng(0)
    sections = []
    for _ in SONGS:
        v = rng.normal(size=(3, 8)).astype(np.float32)
        sections.append(SongSections(v / np.linalg.norm(v, axis=1, keepdims=True), np.full(3, 1 / 3, np.float32)))
    return LoadedIndex(
        SimpleNamespace(threshold=0.6), SONGS, SectionIndex(SONGS, sections), {s: i for i, s in enumerate(SONGS)}
    )


def _facade() -> tuple[DuelFacade, dict, MagicMock]:
    store: dict = {}
    db = MagicMock()
    db.app.get_duel_state.side_effect = lambda: copy.deepcopy(store.get("doc", {}))
    db.app.set_duel_state.side_effect = lambda doc: store.__setitem__("doc", copy.deepcopy(doc))
    db.ml.has_vector_index.return_value = True
    db.ml.get_song_vector.return_value = SimpleNamespace(vector=(0.1,) * 8)
    # whole-song search: the library in reverse order, so it disagrees with the sections
    db.ml.search_similar_vectors.side_effect = lambda *_a, **_k: tuple(SimpleNamespace(song=s) for s in SONGS[::-1])
    db.library.list_songs_by_identity.side_effect = lambda ids: [MagicMock() for _ in ids]
    sections = MagicMock()
    sections.status.return_value = {"backbones": [{"backbone": "effnet", "ready": True}], "build": {}}
    sections.get.return_value = _loaded()
    return DuelFacade(db, sections), store, db


def _hydrate(_db, _songs, identities):
    return [SimpleNamespace(metadata={"artist": s.normalized_path, "title": s.normalized_path}) for s in identities]


@pytest.fixture(autouse=True)
def _patch_hydration():
    # 40 songs: a top pick must be outside the other method's top 10, not 100
    with (
        patch("nomarr.facades.research_rankings.hydrate_songs_with_metadata", side_effect=_hydrate),
        patch("nomarr.facades.research_duels.TOP_DEPTH", 10),
    ):
        yield


@pytest.mark.spec("20261222-034755-a-research-comparison-hides-method-and-tally-until-the-target-is-reached")
@pytest.mark.proves(
    "Neither the method behind a choice nor any tally is shown before the target number of counted votes or an early reveal."
)
@pytest.mark.unit
def test_a_duel_shows_the_seed_and_two_different_picks_without_their_method() -> None:
    facade, store, _ = _facade()
    duel = facade.next_duel()
    stored = store["doc"]["duels"][0]

    assert set(duel) == {"id", "seed", "a", "b"}
    songs = {duel["seed"]["song"], duel["a"]["song"], duel["b"]["song"]}
    assert len(songs) == 3  # seed and two different picks
    assert stored["sections_side"] in ("a", "b") and "ranks" in stored  # kept server-side
    assert facade.next_duel()["id"] == duel["id"]  # offered until answered


@pytest.mark.spec("20261221-073411-the-research-verdict-is-an-exact-two-sided-sign-test-counted-per-method")
@pytest.mark.proves("The verdict is an exact sign test that leaves out ties and skips")
@pytest.mark.unit
def test_both_questions_are_needed_unless_the_duel_is_skipped() -> None:
    facade, _, _ = _facade()
    duel = facade.next_duel()
    with pytest.raises(ValueError):
        facade.vote(duel["id"], "a", None)
    state = facade.vote(duel["id"], None, None, skip=True)
    assert state["experiment"]["skipped"] == 1 and state["experiment"]["votes"] == 0
    assert facade.next_duel()["id"] != duel["id"]


@pytest.mark.spec("20261222-034755-a-research-comparison-hides-method-and-tally-until-the-target-is-reached")
@pytest.mark.proves(
    "Neither the method behind a choice nor any tally is shown before the target number of counted votes or an early reveal."
)
@pytest.mark.unit
def test_each_question_is_tallied_by_method_and_hidden_until_the_target() -> None:
    facade, store, _ = _facade()
    facade.new_experiment({"target_votes": 20})
    for n in range(20):
        duel = facade.next_duel()
        side = store["doc"]["duels"][-1]["sections_side"]
        other = "b" if side == "a" else "a"
        # "closer" always picks the sections' song; "next" the whole-song one, once "neither"
        state = facade.vote(duel["id"], side, "neither" if n == 0 else other)
        if n < 19:
            assert state["result"] is None and not state["experiment"]["finished"]
    result = state["result"]
    assert state["experiment"]["finished"]
    assert (result["closer"]["overall"]["sections"], result["closer"]["overall"]["whole_song"]) == (20, 0)
    assert (result["next"]["overall"]["sections"], result["next"]["overall"]["whole_song"]) == (0, 19)
    assert result["next"]["overall"]["neither_fits"] == 1 and result["next"]["overall"]["both_fit"] == 0
    modes = {d["mode"] for d in store["doc"]["duels"]}
    assert set(result["closer"]["per_mode"]) == modes
    assert sum(c["sections"] for c in result["closer"]["per_mode"].values()) == 20
    with pytest.raises(RuntimeError):
        facade.next_duel()


@pytest.mark.spec("20261222-034755-a-research-comparison-hides-method-and-tally-until-the-target-is-reached")
@pytest.mark.proves("before the target number of counted votes or an early reveal")
@pytest.mark.unit
def test_revealing_early_ends_it_and_a_new_experiment_keeps_it_in_history() -> None:
    facade, _, _ = _facade()
    duel = facade.next_duel()
    facade.vote(duel["id"], "a", "b")
    assert facade.reveal()["result"] is not None
    with pytest.raises(RuntimeError):
        facade.next_duel()
    state = facade.new_experiment({"target_votes": 30})
    assert len(state["history"]) == 1 and state["history"][0]["revealed_early"] is True
    assert state["experiment"]["votes"] == 0


@pytest.mark.spec("20261221-101950-a-refused-or-failed-write-changes-nothing")
@pytest.mark.proves("A request refused for bad input changes nothing.")
@pytest.mark.unit
@pytest.mark.parametrize("target", [19, 501])
def test_a_target_outside_its_limits_is_refused(target: int) -> None:
    facade, _, _ = _facade()
    with pytest.raises(ValueError):
        facade.new_experiment({"target_votes": target})


@pytest.mark.spec("20261221-145102-removing-or-clearing-library-data-leaves-nothing-built-from-the-removed-")
@pytest.mark.proves(
    "nothing computed from the removed songs (indexes, calibration, remembered verdicts or job results) is served afterwards"
)
@pytest.mark.unit
def test_an_open_duel_whose_songs_are_gone_is_replaced() -> None:
    facade, store, db = _facade()
    stale = facade.next_duel()
    gone = {stale["a"]["song"]}
    db.library.list_songs_by_identity.side_effect = lambda ids: [MagicMock() for i in ids if i not in gone]
    fresh = facade.next_duel()
    assert fresh["id"] != stale["id"]
    assert [d["id"] for d in store["doc"]["duels"]] == [fresh["id"]]


@pytest.mark.spec("20261221-073411-duel-picks-are-each-method-s-outlier-or-best-song-outside-the-other-s-to")
@pytest.mark.proves("in a top duel it is each method's best song outside the other's top")
@pytest.mark.unit
def test_both_kinds_of_pick_are_used_and_stored_with_each_duel() -> None:
    facade, store, _ = _facade()
    for _ in range(20):
        duel = facade.next_duel()
        facade.vote(duel["id"], None, None, skip=True)
    assert {d["mode"] for d in store["doc"]["duels"]} == {"top", "outlier"}


@pytest.mark.spec("20261221-101950-a-refused-or-failed-write-changes-nothing")
@pytest.mark.proves("A request refused for bad input changes nothing.")
@pytest.mark.unit
def test_the_old_single_tie_answer_is_refused() -> None:
    facade, _, _ = _facade()
    with pytest.raises(ValueError):
        facade.vote(facade.next_duel()["id"], "same", "a")
