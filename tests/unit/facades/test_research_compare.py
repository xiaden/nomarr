"""Blind playlist comparison: what a trial contains and when the result may be seen.

Requirements proven here:
- both playlists come from one seed and follow the same rules (seed left out, each recording
  once, equal length, no cap per artist); only the similarity differs;
- the listener never sees which side is which; the mapping is stored with the trial;
- the result stays hidden until the number of votes fixed at the start is reached, or the
  experiment is revealed early, which ends it;
- a new experiment keeps the previous result in history.
"""

from __future__ import annotations

import copy
from collections import Counter
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from nomarr.components.ml.segmentation.ml_section_similarity_comp import SectionIndex, SongSections
from nomarr.facades.research_compare import CompareFacade, CompareUnavailableError
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.services.section_index_svc import LoadedIndex

LIB = LibraryIdentity(library_uuid="lib")
SONGS = [SongIdentity(library=LIB, normalized_path=f"s{i:02d}.flac") for i in range(40)]
ARTIST = {s: f"artist{i // 3}" for i, s in enumerate(SONGS)}  # three songs per artist


def _loaded() -> LoadedIndex:
    rng = np.random.default_rng(0)
    sections = []
    for _ in SONGS:
        v = rng.normal(size=(3, 8)).astype(np.float32)
        sections.append(SongSections(v / np.linalg.norm(v, axis=1, keepdims=True), np.full(3, 1 / 3, np.float32)))
    index = SectionIndex(SONGS, sections)
    info = SimpleNamespace(threshold=0.6)
    return LoadedIndex(info, SONGS, index, {s: i for i, s in enumerate(SONGS)})


def _facade() -> tuple[CompareFacade, dict]:
    store: dict = {}
    db = MagicMock()
    db.app.get_compare_state.side_effect = lambda: copy.deepcopy(store.get("doc", {}))
    db.app.set_compare_state.side_effect = lambda doc: store.__setitem__("doc", copy.deepcopy(doc))
    db.ml.has_vector_index.return_value = True
    db.ml.get_song_vector.return_value = SimpleNamespace(vector=(0.1,) * 8)
    db.ml.search_similar_vectors.side_effect = lambda *_a, **_k: tuple(SimpleNamespace(song=s) for s in SONGS)
    db.library.list_songs_by_identity.side_effect = lambda ids: [MagicMock() for _ in ids]
    sections = MagicMock()
    sections.status.return_value = {"backbones": [{"backbone": "effnet", "ready": True}], "build": {}}
    sections.get.return_value = _loaded()
    return CompareFacade(db, sections), store


def _hydrate(_db, songs, identities):
    return [SimpleNamespace(metadata={"artist": ARTIST[s], "title": s.normalized_path}) for s in identities]


@pytest.fixture(autouse=True)
def _patch_hydration():
    with patch("nomarr.facades.research_rankings.hydrate_songs_with_metadata", side_effect=_hydrate):
        yield


@pytest.mark.spec("20261221-073411-a-blind-trial-offers-one-seed-and-two-playlists-whose-method-is-hidden")
@pytest.mark.unit
@pytest.mark.proves("which side is which method is kept server-side")
def test_both_playlists_follow_the_same_rules_and_hide_their_method() -> None:
    facade, store = _facade()
    facade.new_experiment({"length": 10})
    trial = facade.next_trial()
    stored = store["doc"]["trials"][0]

    seed = trial["seed"]["song"]
    assert len(trial["a"]) == len(trial["b"]) == 10
    for side in ("a", "b"):
        songs = [c["song"] for c in trial[side]]
        assert seed not in songs
        assert len(set(songs)) == len(songs)
    # no cap per artist: with three songs per artist, ten songs must include an artist 3 times
    whole = [c["song"] for c in trial["a" if stored["sections_side"] == "b" else "b"]]
    assert max(Counter(ARTIST[s] for s in whole).values()) == 3
    assert stored["sections_side"] in ("a", "b")  # kept server-side...
    assert "sections_side" not in trial and "backbone" not in trial  # ...never shown


@pytest.mark.spec("20261221-073411-a-blind-trial-offers-one-seed-and-two-playlists-whose-method-is-hidden")
@pytest.mark.unit
@pytest.mark.proves("The same trial is offered until voted")
def test_the_same_trial_is_offered_until_it_is_voted_on() -> None:
    facade, _ = _facade()
    first = facade.next_trial()
    assert facade.next_trial()["id"] == first["id"]
    facade.vote(first["id"], "a")
    assert facade.next_trial()["id"] != first["id"]


@pytest.mark.spec("20261221-073411-the-trial-result-stays-hidden-until-the-target-of-counted-votes-or-an-ea")
@pytest.mark.unit
@pytest.mark.proves("Skips do not count toward the target number of votes")
def test_the_result_stays_hidden_until_the_target_is_reached() -> None:
    facade, _ = _facade()
    facade.new_experiment({"target_votes": 10})
    for n in range(10):
        trial = facade.next_trial()
        state = facade.vote(trial["id"], "skip" if n == 0 else "a")
        if n < 9:
            assert state["result"] is None and not state["experiment"]["finished"]
    trial = facade.next_trial()  # the skip did not count toward the target
    state = facade.vote(trial["id"], "same")
    assert state["experiment"]["finished"] and state["experiment"]["votes"] == 10
    result = state["result"]["overall"]
    assert result["sections"] + result["whole_song"] == 9 and result["same"] == 1 and result["skipped"] == 1
    with pytest.raises(RuntimeError):
        facade.next_trial()


@pytest.mark.spec("20261221-073411-the-trial-result-stays-hidden-until-the-target-of-counted-votes-or-an-ea")
@pytest.mark.unit
@pytest.mark.proves("once the experiment is revealed it has ended and later votes and trials are refused")
def test_revealing_early_shows_the_result_and_ends_the_experiment() -> None:
    facade, _ = _facade()
    facade.vote(facade.next_trial()["id"], "b")
    state = facade.reveal()
    assert state["experiment"]["finished"] and state["result"] is not None
    with pytest.raises(RuntimeError):
        facade.vote("anything", "a")


@pytest.mark.spec("20261221-073411-the-trial-result-stays-hidden-until-the-target-of-counted-votes-or-an-ea")
@pytest.mark.unit
@pytest.mark.proves("a new experiment keeps the finished one in history except one with only skips")
def test_a_new_experiment_keeps_the_last_result_in_history() -> None:
    facade, _ = _facade()
    facade.vote(facade.next_trial()["id"], "a")
    state = facade.new_experiment({"target_votes": 40, "length": 8})
    assert len(state["history"]) == 1 and state["history"][0]["revealed_early"] is False
    assert state["experiment"]["votes"] == 0 and state["experiment"]["target_votes"] == 40
    assert len(facade.next_trial()["a"]) == 8


@pytest.mark.spec("20261221-073411-trial-votes-and-settings-outside-their-allowed-values-are-refused")
@pytest.mark.unit
@pytest.mark.parametrize("settings", [{"target_votes": 5}, {"length": 101}])
@pytest.mark.proves("settings outside limits (target votes below the minimum, length above 100)")
def test_settings_outside_their_limits_are_refused(settings: dict) -> None:
    facade, _ = _facade()
    with pytest.raises(ValueError):
        facade.new_experiment(settings)


@pytest.mark.spec("20261221-073411-trial-votes-and-settings-outside-their-allowed-values-are-refused")
@pytest.mark.unit
@pytest.mark.proves("votes outside that set, an unknown trial id")
def test_bad_votes_are_refused() -> None:
    facade, _ = _facade()
    trial = facade.next_trial()
    with pytest.raises(ValueError):
        facade.vote(trial["id"], "maybe")
    with pytest.raises(LookupError):
        facade.vote("not-a-trial", "a")


@pytest.mark.spec("20261221-073411-a-blind-trial-offers-one-seed-and-two-playlists-whose-method-is-hidden")
@pytest.mark.unit
@pytest.mark.proves("without a section index there is nothing to compare (unavailable)")
def test_without_a_section_index_there_is_nothing_to_compare() -> None:
    facade, _ = _facade()
    facade._sections.get.return_value = None
    with pytest.raises(CompareUnavailableError):
        facade.next_trial()


@pytest.mark.spec("20261221-073411-the-trial-result-stays-hidden-until-the-target-of-counted-votes-or-an-ea")
@pytest.mark.unit
@pytest.mark.proves("except one with only skips")
def test_an_experiment_with_only_skips_leaves_no_history() -> None:
    facade, _ = _facade()
    facade.vote(facade.next_trial()["id"], "skip")
    assert facade.new_experiment()["history"] == []


@pytest.mark.spec("20261221-073411-the-trial-result-stays-hidden-until-the-target-of-counted-votes-or-an-ea")
@pytest.mark.unit
@pytest.mark.proves("an open trial whose songs no longer exist is replaced while voted trials stay")
def test_an_open_trial_whose_songs_are_gone_is_replaced_and_votes_are_kept() -> None:
    """An open trial from before a library was created anew points at songs that no longer exist, so
    none of them can be played.

    An open trial has no vote, so it is replaced by a playable one. Voted trials stay as they
    are: they are the experiment's result.
    """
    facade, store = _facade()
    facade.vote(facade.next_trial()["id"], "a")
    stale = facade.next_trial()
    gone = {stale["seed"]["song"]}
    facade._db.library.list_songs_by_identity.side_effect = lambda ids: [MagicMock() for i in ids if i not in gone]

    fresh = facade.next_trial()

    assert fresh["id"] != stale["id"]
    trials = store["doc"]["trials"]
    assert [t["id"] for t in trials if t["vote"] is None] == [fresh["id"]]
    assert stale["id"] not in [t["id"] for t in trials]
    assert [t["vote"] for t in trials if t["vote"] is not None] == ["a"]
