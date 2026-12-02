"""Count, per mood search term, how many Deezer playlists each library recording appears in.

Mood ground truth from playlists people made for a mood: playlists matching a search term are matched to the
library by artist and title, and the matches are counted per term. Deezer's developer terms (27 Oct 2026,
III.4) forbid a local copy of its Content, which includes metadata, so nothing of Deezer's is stored: each
playlist's tracks are matched to the library in memory and dropped. What is kept is about the library only:

- ``song_counts``: per term, per library recording, the number of that term's playlists it is in;
- ``playlists``: per term, a one-way hash of each playlist read (to skip it on a rerun), its
  track count and how many of its tracks matched the library;
- ``members``: per playlist hash, which library recordings it contained (for "people put X
  with Y"), so large playlists can be weighted at analysis time rather than dropped here.

Search terms and their moods are in ``TERMS``; a term's mood is only a label and can change
later. Up to ``SEARCH_MAX`` playlists per term (Deezer's search stops at 300). Requests stay at
``RATE`` per second, under Deezer's documented 50 per 5 seconds.

    .venv/bin/python deezer_mood_counts.py --recordings library_recordings.tsv --store deezer_counts.sqlite
"""

from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import sqlite3
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from playlist_cooccurrence_eval import recording_key

API = "https://api.deezer.com"
USER_AGENT = "nomarr-research/0.3 (mood evaluation)"
RATE = 8.0  # requests per second
WORKERS = 8  # playlists read at once
SEARCH_MAX = 300
TERMS: dict[str, str] = {
    "happy": "happy", "feel good": "happy", "good vibes": "happy",
    "sad": "sad", "sad songs": "sad", "melancholy": "sad", "heartbreak": "sad",
    "chill": "relaxed", "relax": "relaxed", "calm": "relaxed",
    "party": "party", "party hits": "party",
    "angry": "aggressive", "rage": "aggressive", "aggressive": "aggressive", "workout": "aggressive",
    "dance": "danceable", "dance hits": "danceable",
}  # fmt: skip
# Genre-paired terms reach the library's other genres: the library's largest genres, each with one word per
# mood, phrased as playlists are named ("sad country").
GENRES = (
    "rock", "metal", "country", "folk", "indie", "punk", "hip hop",
    "electronic", "blues", "jazz", "r&b", "classic rock",
)  # fmt: skip
MOOD_WORDS = {
    "happy": "happy", "sad": "sad", "relaxed": "chill",
    "party": "party", "aggressive": "angry", "danceable": "dance",
}  # fmt: skip
GENRE_TERMS: dict[str, tuple[str, str]] = {
    f"{word} {genre}": (mood, genre) for genre in GENRES for mood, word in MOOD_WORDS.items()
}
SALT = b"nomarr-deezer-2026-12"

SCHEMA = """
CREATE TABLE IF NOT EXISTS terms (term TEXT PRIMARY KEY, mood TEXT NOT NULL, genre TEXT);
CREATE TABLE IF NOT EXISTS playlists (
    term TEXT NOT NULL, playlist_hash TEXT NOT NULL,
    tracks INTEGER NOT NULL, matched INTEGER NOT NULL,
    PRIMARY KEY (term, playlist_hash));
CREATE TABLE IF NOT EXISTS song_counts (
    term TEXT NOT NULL, key_artist TEXT NOT NULL, key_title TEXT NOT NULL, playlists INTEGER NOT NULL,
    PRIMARY KEY (term, key_artist, key_title));
CREATE TABLE IF NOT EXISTS members (
    playlist_hash TEXT NOT NULL, key_artist TEXT NOT NULL, key_title TEXT NOT NULL,
    PRIMARY KEY (playlist_hash, key_artist, key_title));
"""


def playlist_hash(playlist_id: int | str) -> str:
    """A one-way stand-in for a Deezer playlist id (not Deezer's data; only for skipping on reruns)."""
    return hashlib.sha256(SALT + str(playlist_id).encode()).hexdigest()[:24]


class Client:
    """Thread-safe: callers share one limit of ``RATE`` requests per second."""

    def __init__(self) -> None:
        self._last = 0.0
        self._lock = threading.Lock()

    def get(self, path: str, params: dict[str, Any]) -> Any:
        """The JSON body, or ``None`` after repeated failures."""
        url = f"{API}{path}?{urllib.parse.urlencode(params)}"
        for attempt in range(6):
            with self._lock:  # space request starts at least 1 / RATE apart, across threads
                wait = 1.0 / RATE - (time.perf_counter() - self._last)
                if wait > 0:
                    time.sleep(wait)
                self._last = time.perf_counter()
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            try:
                with urllib.request.urlopen(request, timeout=60) as response:
                    body = json.loads(response.read() or b"null")
                if isinstance(body, dict) and "error" in body:  # Deezer reports quota errors in the body
                    time.sleep(5 * (attempt + 1))
                    continue
                return body
            except (OSError, http.client.HTTPException, ValueError):
                time.sleep(min(2**attempt, 60))
        return None


def library_keys(tsv: Path) -> set[tuple[str, str]]:
    keys = set()
    for line in tsv.read_text(encoding="utf-8").splitlines():
        if "\t" in line:
            key = recording_key(*line.split("\t", 1))
            if key is not None:
                keys.add(key)
    return keys


def playlist_tracks(client: Client, playlist_id: int) -> list[tuple[str, str]] | None:
    """Every track's (artist, title) of one playlist, following pages; ``None`` if it could not be read."""
    tracks: list[tuple[str, str]] = []
    index = 0
    while True:
        body = client.get(f"/playlist/{playlist_id}/tracks", {"limit": 1000, "index": index})
        if body is None:
            return None
        page = body.get("data", [])
        tracks += [(t.get("artist", {}).get("name", ""), t.get("title", "")) for t in page]
        if not page or "next" not in body:
            return tracks
        index += len(page)


def collect(
    db: sqlite3.Connection, client: Client, keys: set[tuple[str, str]], terms: dict[str, str | tuple[str, str]]
) -> None:
    """Read each term's playlists; a term maps to its mood, or to ``(mood, genre)``."""
    for term, label in terms.items():
        mood, genre = label if isinstance(label, tuple) else (label, None)
        db.execute("INSERT OR REPLACE INTO terms VALUES (?, ?, ?)", (term, mood, genre))
        done = {h for (h,) in db.execute("SELECT playlist_hash FROM playlists WHERE term = ?", (term,))}
        ids: list[int] = []
        for index in range(0, SEARCH_MAX, 100):
            body = client.get("/search/playlist", {"q": term, "limit": 100, "index": index})
            page = (body or {}).get("data", [])
            ids += [p["id"] for p in page]
            if len(page) < 100:
                break
        read = 0
        todo = [(pid, playlist_hash(pid)) for pid in ids if playlist_hash(pid) not in done]
        # Deezer answers a playlist in 1.5-5 s (2026-12-02), so several are read at once; the
        # client still keeps all of them under RATE requests per second.
        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            fetched = pool.map(lambda item: (item[1], playlist_tracks(client, item[0])), todo)
            for h, tracks in fetched:
                if tracks is None:
                    continue  # not recorded: a rerun tries it again
                if h in done:
                    continue
                matched = {k for a, t in tracks if (k := recording_key(a, t)) is not None and k in keys}
                db.execute("INSERT INTO playlists VALUES (?, ?, ?, ?)", (term, h, len(tracks), len(matched)))
                for key_artist, key_title in matched:
                    db.execute(
                        """INSERT INTO song_counts VALUES (?, ?, ?, 1)
                           ON CONFLICT (term, key_artist, key_title) DO UPDATE SET playlists = playlists + 1""",
                        (term, key_artist, key_title),
                    )
                    db.execute("INSERT OR IGNORE INTO members VALUES (?, ?, ?)", (h, key_artist, key_title))
                db.commit()
                done.add(h)
                read += 1
        print(f"  {term!r} ({mood}): {len(ids)} found, {read} read now, {len(done)} in total", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--recordings", type=Path, required=True, help="artist<TAB>title per line (the library)")
    parser.add_argument("--store", type=Path, required=True)
    parser.add_argument("--genre-terms", action="store_true", help="read the genre-paired terms instead")
    args = parser.parse_args()
    db = sqlite3.connect(args.store)
    db.executescript(SCHEMA)
    if "genre" not in {row[1] for row in db.execute("PRAGMA table_info(terms)")}:  # stores made before genres
        db.execute("ALTER TABLE terms ADD COLUMN genre TEXT")
    keys = library_keys(args.recordings)
    terms: dict[str, str | tuple[str, str]] = dict(GENRE_TERMS) if args.genre_terms else dict(TERMS)
    print(f"library recordings: {len(keys):,}; terms: {len(terms)}", flush=True)
    collect(db, Client(), keys, terms)
    for mood in sorted(MOOD_WORDS):
        row = db.execute(
            """SELECT count(DISTINCT p.playlist_hash), count(DISTINCT s.key_artist || '/' || s.key_title)
               FROM terms t JOIN playlists p ON p.term = t.term
               LEFT JOIN song_counts s ON s.term = t.term WHERE t.mood = ?""",
            (mood,),
        ).fetchone()
        print(f"{mood:10s} playlists {row[0]:,}  library recordings found in them {row[1]:,}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
