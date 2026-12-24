"""Blind mood duels: mood read by section vs over the whole song.

Requirements proven here:
- unseeded: one ranking by whole-song score, one by share; seeded: the seed is in the mood by
  both readings, candidates by either, ranked by how alike their whole or section profiles are;
- a duel shows its kind and mood (and the seed when seeded), never which pick is which method;
- one answer per duel (A, B, both fit, neither fits) or a skip; tallied overall and per kind,
  mood and kind of pick, hidden until the target or an early reveal;
- without a mood index there is nothing to duel.
"""

from __future__ import annotations

import copy
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from nomarr.components.ml.segmentation.ml_mood_index_comp import MOOD_DIMS, assemble_mood_index
from nomarr.facades import research_moods
from nomarr.facades.research_moods import MoodDuelFacade, unseeded_rankings
from nomarr.facades.research_rankings import ResearchUnavailableError
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity

D = len(MOOD_DIMS)
SONGS = [SongIdentity(library=LibraryIdentity(library_uuid="lib"), normalized_path=f"s{i:02d}.flac") for i in range(60)]


def _mood_index():
    rng = np.random.default_rng(3)
    sections = [rng.uniform(0, 1, size=(int(rng.integers(2, 5)), D)) for _ in SONGS]
    weights = [np.full(len(s), 1 / len(s)) for s in sections]
    whole = np.array([s.mean(axis=0) for s in sections])
    share = np.array([(s >= 0.5).mean(axis=0) for s in sections])
    return assemble_mood_index(SONGS, whole, share, np.full(D, 0.5), sections, weights, threshold=0.55, built_at_ms=1)


def _facade(index=None):
    store: dict = {}
    db = MagicMock()
    db.app.get_mood_duel_state.side_effect = lambda: copy.deepcopy(store.get("doc", {}))
    db.app.set_mood_duel_state.side_effect = lambda doc: store.__setitem__("doc", copy.deepcopy(doc))
    db.library.list_songs_by_identity.side_effect = lambda ids: [MagicMock() for _ in ids]
    sections = MagicMock()
    sections.get_mood.return_value = index if index is not None else _mood_index()
    sections.mood_status.return_value = {"ready": True}
    sections.status.return_value = {"build": {"running": False}}
    return MoodDuelFacade(db, sections), store, db


def _hydrate(_db, _songs, identities):
    return [SimpleNamespace(metadata={"artist": s.normalized_path, "title": s.normalized_path}) for s in identities]


@pytest.fixture(autouse=True)
def _small_library():
    with (
        patch("nomarr.facades.research_rankings.hydrate_songs_with_metadata", side_effect=_hydrate),
        patch.object(research_moods, "TOP_DEPTH", 10),
        patch.object(research_moods, "TOP", 10),
        patch.object(research_moods, "PAUSED", ""),
    ):
        yield


@pytest.mark.spec("20261221-061019-mood-research-compares-whole-song-and-section-based-mood-rankings-blindl")
@pytest.mark.unit
@pytest.mark.proves("compares whole-song mood scores with section-derived mood/share scores")
def test_unseeded_rankings_order_songs_by_share_and_by_whole_score() -> None:
    index = _mood_index()
    h = index.dim("happy")
    by_share, by_whole = unseeded_rankings(index, h, 60)
    assert list(index.share[by_share, h]) == sorted(index.share[:, h], reverse=True)
    assert list(index.whole[by_whole, h]) == sorted(index.whole[:, h], reverse=True)


@pytest.mark.spec("20261222-034755-a-research-comparison-hides-method-and-tally-until-the-target-is-reached")
@pytest.mark.unit
@pytest.mark.proves(
    "Neither the method behind a choice nor any tally is shown before the target number of counted votes"
)
def test_a_duel_shows_kind_mood_and_seed_but_not_the_method() -> None:
    facade, store, _ = _facade()
    seen_kinds = set()
    for _ in range(12):
        duel = facade.next_duel()
        stored = store["doc"]["duels"][-1]
        assert set(duel) == {"id", "kind", "mood", "seed", "a", "b"}
        assert duel["mood"] in research_moods.PLAYLIST_MOODS
        assert (duel["seed"] is None) == (duel["kind"] == "unseeded")
        assert duel["a"]["song"] != duel["b"]["song"]
        assert stored["sections_side"] in ("a", "b") and stored["mode"] in ("top", "outlier")
        seen_kinds.add(duel["kind"])
        facade.vote(duel["id"], None, skip=True)
    assert seen_kinds == {"unseeded", "seeded"}


@pytest.mark.spec("20261222-034755-a-research-comparison-hides-method-and-tally-until-the-target-is-reached")
@pytest.mark.unit
@pytest.mark.proves(
    "Neither the method behind a choice nor any tally is shown before the target number of counted votes"
)
def test_answers_are_tallied_by_method_kind_mood_and_pick_and_hidden_until_the_target() -> None:
    facade, store, _ = _facade()
    facade.new_experiment({"target_votes": 20})
    with pytest.raises(ValueError):
        facade.vote(facade.next_duel()["id"], "same")
    for n in range(20):
        duel = facade.next_duel()
        side = store["doc"]["duels"][-1]["sections_side"]
        state = facade.vote(duel["id"], "neither" if n == 0 else side)
        if n < 19:
            assert state["result"] is None
    result = state["result"]
    assert state["experiment"]["finished"]
    assert (result["overall"]["sections"], result["overall"]["whole_song"], result["overall"]["neither_fits"]) == (
        19,
        0,
        1,
    )
    duels = store["doc"]["duels"]
    for field, key in (("kind", "per_kind"), ("mood", "per_mood"), ("mode", "per_mode")):
        assert set(result[key]) == {d[field] for d in duels}
        assert sum(c["sections"] for c in result[key].values()) == 19


@pytest.mark.spec("20261221-101950-a-request-that-cannot-be-served-because-something-it-needs-is-missing-is")
@pytest.mark.unit
@pytest.mark.proves("the answer is an explicit unavailable or misconfigured error carrying a reason")
def test_without_a_mood_index_there_is_nothing_to_duel() -> None:
    facade, _, _ = _facade()
    facade._sections.get_mood.return_value = None
    with pytest.raises(ResearchUnavailableError):
        facade.next_duel()


@pytest.mark.spec("20261221-073411-while-mood-duels-are-paused-the-mood-duel-offer-is-refused-as-unavailabl")
@pytest.mark.unit
@pytest.mark.proves("the mood-duel offer is refused as unavailable and no duel is stored")
def test_while_paused_no_duel_is_offered() -> None:
    """The duels read mood through the share's unvalidated cut-off, which is itself under decision,
    so they are paused rather than collecting votes.
    """
    facade, store, _ = _facade()
    with patch.object(research_moods, "PAUSED", "paused for redesign"), pytest.raises(ResearchUnavailableError):
        facade.next_duel()
    assert store.get("doc", {}).get("duels", []) == []
