"""Deezer mood counts: per search term, how many playlists each library recording is in.

Deezer's terms forbid a local copy of its Content (metadata included), so only facts about the library are
stored: counts, which library recordings shared a playlist, a playlist's size, and a one-way hash in place of
its id.
"""

from __future__ import annotations

import importlib.util
import sqlite3
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "scripts/segmentation_research"))
_spec = importlib.util.spec_from_file_location("deezer", REPO / "scripts/segmentation_research/deezer_mood_counts.py")
assert _spec is not None and _spec.loader is not None
dz = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(dz)

PLAYLISTS = {
    101: [("Adele", "Someone Like You"), ("Sinead O'Connor", "Nothing Compares 2 U"), ("Not Mine", "Unknown")],
    102: [("Adele", "Someone Like You (Live)"), ("Other", "Elsewhere")],
}


class FakeClient:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def get(self, path: str, params: dict):
        self.calls.append(path)
        if path == "/search/playlist":
            return {"data": [{"id": 101}, {"id": 102}]} if params["index"] == 0 else {"data": []}
        playlist_id = int(path.split("/")[2])
        return {"data": [{"artist": {"name": a}, "title": t} for a, t in PLAYLISTS[playlist_id]]}


def _run(tmp_path: Path, client: FakeClient) -> sqlite3.Connection:
    db = sqlite3.connect(tmp_path / "dz.sqlite")
    db.executescript(dz.SCHEMA)
    keys = {("adele", "someone like you"), ("sinead oconnor", "nothing compares 2 u")}
    dz.collect(db, client, keys, {"sad songs": "sad"})
    return db


@pytest.mark.unit
def test_each_library_recording_is_counted_once_per_playlist_it_is_in(tmp_path: Path) -> None:
    db = _run(tmp_path, FakeClient())
    counts = {(a, t): n for a, t, n in db.execute("SELECT key_artist, key_title, playlists FROM song_counts")}
    assert counts == {("adele", "someone like you"): 2, ("sinead oconnor", "nothing compares 2 u"): 1}
    sizes = sorted(db.execute("SELECT tracks, matched FROM playlists").fetchall())
    assert sizes == [(2, 1), (3, 2)]
    assert db.execute("SELECT count(*) FROM members").fetchone()[0] == 3


@pytest.mark.unit
def test_nothing_of_deezers_is_stored_and_a_rerun_skips_read_playlists(tmp_path: Path) -> None:
    db = _run(tmp_path, FakeClient())
    stored = " ".join(
        str(v)
        for table in ("terms", "playlists", "song_counts", "members")
        for row in db.execute(f"SELECT * FROM {table}")
        for v in row
    )
    for foreign in ("101", "102", "Unknown", "Elsewhere", "Not Mine", "Other"):
        assert foreign not in stored.split()
    again = FakeClient()
    _run(tmp_path, again)
    assert again.calls == ["/search/playlist"]  # both playlists already read
