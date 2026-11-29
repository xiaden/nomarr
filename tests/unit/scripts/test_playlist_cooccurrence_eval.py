"""Matching library songs to Spotify playlist tracks, and scoring a ranking by co-occurrence.

check both similarity methods against human playlists (Art of the Mix 2011; the Spotify Million Playlist
Dataset). Songs are matched by normalised artist and title, so the same recording must get the same key across
the two catalogues' spelling, and a ranking is scored by how many of its top matches share a playlist with the
seed.
"""

from __future__ import annotations

import gzip
import importlib.util
import json
import math
import zipfile
from pathlib import Path

import numpy as np
import pytest

REPO = Path(__file__).resolve().parents[3]
_spec = importlib.util.spec_from_file_location(
    "mpd_eval", REPO / "scripts/segmentation_research/playlist_cooccurrence_eval.py"
)
assert _spec is not None and _spec.loader is not None
mpd = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mpd)


@pytest.mark.unit
@pytest.mark.parametrize(
    ("library", "spotify"),
    [
        (("The Beatles", "Here Comes The Sun"), ("The Beatles", "Here Comes The Sun - Remastered 2009")),
        (("Hank Williams", "Jambalaya (On The Bayou)"), ("Hank Williams", "Jambalaya")),
        (("Calvin Harris feat. Rihanna", "This Is What You Came For"), ("Calvin Harris", "This Is What You Came For")),
        (("Beatles", "Don't Let Me Down"), ("The Beatles", "Dont Let Me Down")),
        (("AC/DC", "T.N.T."), ("AC/DC", "T.N.T. - Live")),
    ],
)
def test_the_same_recording_gets_the_same_key_in_both_catalogues(library, spotify) -> None:
    assert mpd.recording_key(*library) == mpd.recording_key(*spotify)


@pytest.mark.unit
def test_different_songs_and_empty_names_do_not_match() -> None:
    assert mpd.recording_key("Simon & Garfunkel", "The Boxer") != mpd.recording_key("Simon", "The Boxer")
    assert mpd.recording_key("Song - Part 2", "x") != mpd.recording_key("Song", "x")
    assert mpd.recording_key("", "Title") is None and mpd.recording_key("Artist", "()") is None


@pytest.mark.unit
def test_playlists_are_read_from_the_zip_and_each_recording_counts_once_per_playlist(tmp_path: Path) -> None:
    keys = {("a", "x"): 0, ("b", "y"): 1}
    slice_ = {
        "playlists": [
            {"tracks": [{"artist_name": "A", "track_name": "X"}, {"artist_name": "A", "track_name": "X (Live)"}]},
            {"tracks": [{"artist_name": "B", "track_name": "Y"}, {"artist_name": "C", "track_name": "Z"}]},
            {"tracks": [{"artist_name": "A", "track_name": "X"}, {"artist_name": "B", "track_name": "Y"}]},
        ]
    }
    archive = tmp_path / "mpd.zip"
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("data/mpd.slice.0-999.json", json.dumps(slice_))
    occ, playlists = mpd.read_playlists(archive, keys)
    assert playlists == 3
    assert occ[0].tolist() == [0, 2] and occ[1].tolist() == [1, 2]


@pytest.mark.unit
def test_aotm_playlists_are_read_from_the_published_json_gz(tmp_path: Path) -> None:
    keys = {("a", "x"): 0, ("b", "y"): 1}
    data = [
        {"playlist": [[["A", "X"], "SO1"], [["B", "Y"], None]], "mix_id": 1},
        {"playlist": [[["the b", "y (live)"], None]], "mix_id": 2},
    ]
    path = tmp_path / "aotm2011_playlists.json.gz"
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        json.dump(data, handle)
    occ, playlists = mpd.read_playlists(path, keys)
    assert playlists == 2
    assert occ[0].tolist() == [0] and occ[1].tolist() == [0, 1]


@pytest.mark.unit
def test_a_ranking_scores_by_shared_playlists_against_popularity() -> None:
    occ = [np.array([0, 1, 2]), np.array([1, 2]), np.array([5]), np.array([], dtype=np.int32)]
    scored = mpd.score_list(0, [1, 2], occ, playlists=10, k=2)
    assert scored["hit"] == 0.5 and scored["n"] == 2
    expected = (2 * 10 / (3 * 2) + 0 * 10 / (3 * 1)) / 2  # plain lift: 1 is chance
    assert scored["lift"] == pytest.approx(expected)
    assert math.isnan(mpd.score_list(0, [], occ, playlists=10, k=5)["hit"])
