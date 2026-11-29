"""Fetch ListenBrainz's similar recordings for every recording in the library, once, resumably.

Every library recording is looked up once, so later evaluations need no further requests. The token
(``--token-file``, sent only as a header, never stored) lets every library recording's artist and title be
sent to ListenBrainz's lookup.

For each distinct recording (normalised artist and title, as the evaluations match songs):
1. ``/1/metadata/lookup`` (needs the token) gives its MusicBrainz recording id;
2. the labs ``similar-recordings`` service (``ALGORITHM``, listening sessions) gives up to 100
   recordings people play with it.
Both answers are stored whole in SQLite (``--store``), so any later evaluation reads them
locally. Every call is committed as it lands; a rerun skips what is done and retries what
failed (up to ``MAX_ATTEMPTS`` per item), so the job can stop and resume at any time.
Rate limits are respected (the lookup's headers; at least ``MIN_INTERVAL_S`` between calls).

    .venv/bin/python listenbrainz_harvest.py --recordings library_recordings.tsv \\
        --store listenbrainz.sqlite --token-file <secrets>/listenbrainz_api_key
    .venv/bin/python listenbrainz_harvest.py --store listenbrainz.sqlite --import-cache listenbrainz_cache.json
"""

from __future__ import annotations

import argparse
import http.client
import json
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # the repo: nomarr.helpers needs no install
from playlist_cooccurrence_eval import recording_key

from nomarr.helpers.time_helper import now_ms as wall_ms

LOOKUP = "https://api.listenbrainz.org/1/metadata/lookup/"
SIMILAR = "https://labs.api.listenbrainz.org/similar-recordings/json"
ALGORITHM = "session_based_days_9000_session_300_contribution_5_threshold_15_limit_50_skip_30"
USER_AGENT = "nomarr-research/0.3 (similarity evaluation)"
MAX_ATTEMPTS = 5
MIN_INTERVAL_S = 0.4

SCHEMA = """
CREATE TABLE IF NOT EXISTS recordings (
    key_artist TEXT NOT NULL, key_title TEXT NOT NULL, artist TEXT NOT NULL, title TEXT NOT NULL,
    PRIMARY KEY (key_artist, key_title));
CREATE TABLE IF NOT EXISTS lookups (
    key_artist TEXT NOT NULL, key_title TEXT NOT NULL,
    status TEXT NOT NULL,            -- ok | none (no match) | error
    mbid TEXT, response TEXT, attempts INTEGER NOT NULL DEFAULT 0, updated_ms INTEGER NOT NULL,
    PRIMARY KEY (key_artist, key_title));
CREATE TABLE IF NOT EXISTS similar (
    mbid TEXT NOT NULL, algorithm TEXT NOT NULL,
    status TEXT NOT NULL,            -- ok (possibly an empty list) | error
    response TEXT, attempts INTEGER NOT NULL DEFAULT 0, updated_ms INTEGER NOT NULL,
    PRIMARY KEY (mbid, algorithm));
"""


def connect(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(path)
    db.executescript(SCHEMA)
    db.execute("PRAGMA journal_mode=WAL")
    return db


def now_ms() -> int:
    return wall_ms().value


class Client:
    """One call at a time, with the rate limit respected and transient failures retried."""

    def __init__(self, token: str) -> None:
        self._token = token
        self._last = 0.0

    def get(self, url: str, *, auth: bool) -> tuple[str, Any]:
        """``("ok", body)``, ``("none", None)`` for 400/404, or ``("error", message)``."""
        last_error = ""
        for attempt in range(6):
            wait = MIN_INTERVAL_S - (time.perf_counter() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.perf_counter()
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            if auth:
                request.add_header("Authorization", f"Token {self._token}")
            try:
                with urllib.request.urlopen(request, timeout=60) as response:
                    raw = response.read()
                    remaining = int(response.headers.get("X-RateLimit-Remaining", "10"))
                    reset_in = float(response.headers.get("X-RateLimit-Reset-In", "0"))
                    if remaining <= 1:
                        time.sleep(reset_in + 0.5)
                try:
                    return "ok", json.loads(raw or b"null")
                except ValueError:
                    last_error = "not JSON"
            except urllib.error.HTTPError as error:
                if error.code == 429:
                    time.sleep(float(error.headers.get("X-RateLimit-Reset-In", "5")) + 0.5)
                    continue
                if error.code in (400, 404):
                    return "none", None
                last_error = f"HTTP {error.code}"
            except (OSError, http.client.HTTPException) as error:  # timeouts, dropped connections
                last_error = type(error).__name__
            time.sleep(min(2**attempt, 60))
        return "error", last_error


def load_recordings(db: sqlite3.Connection, tsv: Path) -> int:
    """Add the library's recordings from ``artist<TAB>title`` lines (first spelling of a key wins)."""
    added = 0
    for line in tsv.read_text(encoding="utf-8").splitlines():
        if "\t" not in line:
            continue
        artist, title = line.split("\t", 1)
        key = recording_key(artist, title)
        if key is None:
            continue
        cur = db.execute("INSERT OR IGNORE INTO recordings VALUES (?, ?, ?, ?)", (key[0], key[1], artist, title))
        added += cur.rowcount
    db.commit()
    return added


def import_cache(db: sqlite3.Connection, cache: Path) -> tuple[int, int]:
    """Bring in the responses the first evaluation cached (``{url: body}``)."""
    lookups = similars = 0
    for url, body in json.loads(cache.read_text()).items():
        query = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        if url.startswith(LOOKUP):
            key = recording_key(query.get("artist_name", ""), query.get("recording_name", ""))
            if key is None:
                continue
            mbid = body.get("recording_mbid") if isinstance(body, dict) else None
            db.execute(
                "INSERT OR REPLACE INTO lookups VALUES (?, ?, ?, ?, ?, 1, ?)",
                (key[0], key[1], "ok" if mbid else "none", mbid, json.dumps(body), now_ms()),
            )
            lookups += 1
        elif url.startswith(SIMILAR) and query.get("algorithm") == ALGORITHM and isinstance(body, list):
            db.execute(
                "INSERT OR REPLACE INTO similar VALUES (?, ?, 'ok', ?, 1, ?)",
                (query["recording_mbids"], ALGORITHM, json.dumps(body), now_ms()),
            )
            similars += 1
    db.commit()
    return lookups, similars


def pending(db: sqlite3.Connection) -> list[tuple[str, str, str, str]]:
    """Recordings whose lookup, or whose similar recordings, still need fetching."""
    return db.execute(
        """
        SELECT r.key_artist, r.key_title, r.artist, r.title FROM recordings r
        LEFT JOIN lookups l ON l.key_artist = r.key_artist AND l.key_title = r.key_title
        LEFT JOIN similar s ON s.mbid = l.mbid AND s.algorithm = ?
        WHERE (l.status IS NULL OR (l.status = 'error' AND l.attempts < ?))
           OR (l.status = 'ok' AND (s.status IS NULL OR (s.status = 'error' AND s.attempts < ?)))
        ORDER BY r.key_artist, r.key_title
        """,
        (ALGORITHM, MAX_ATTEMPTS, MAX_ATTEMPTS),
    ).fetchall()


def harvest(db: sqlite3.Connection, client: Client) -> None:
    todo = pending(db)
    total = len(todo)
    started = time.perf_counter()
    print(f"{total:,} recordings to fetch", flush=True)
    for n, (key_artist, key_title, artist, title) in enumerate(todo, start=1):
        row = db.execute(
            "SELECT status, mbid, attempts FROM lookups WHERE key_artist = ? AND key_title = ?", (key_artist, key_title)
        ).fetchone()
        mbid = row[1] if row and row[0] == "ok" else None
        if mbid is None:
            query = urllib.parse.urlencode({"artist_name": artist, "recording_name": title})
            status, body = client.get(f"{LOOKUP}?{query}", auth=True)
            if status == "ok":
                mbid = body.get("recording_mbid") if isinstance(body, dict) else None
                status = "ok" if mbid else "none"
            db.execute(
                "INSERT OR REPLACE INTO lookups VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    key_artist, key_title, status, mbid,
                    json.dumps(body) if status != "error" else str(body),
                    (row[2] if row else 0) + 1, now_ms(),
                ),
            )  # fmt: skip
            db.commit()
        if mbid is not None:
            done = db.execute(
                "SELECT status, attempts FROM similar WHERE mbid = ? AND algorithm = ?", (mbid, ALGORITHM)
            ).fetchone()
            if done is None or done[0] == "error":
                query = urllib.parse.urlencode({"recording_mbids": mbid, "algorithm": ALGORITHM})
                status, body = client.get(f"{SIMILAR}?{query}", auth=False)
                if status == "none":
                    status, body = "ok", []  # the service answers 400 for recordings it has nothing on
                db.execute(
                    "INSERT OR REPLACE INTO similar VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        mbid, ALGORITHM, status, json.dumps(body) if status == "ok" else str(body),
                        (done[1] if done else 0) + 1, now_ms(),
                    ),
                )  # fmt: skip
                db.commit()
        if n % 200 == 0 or n == total:
            rate = n / max(time.perf_counter() - started, 1e-9)
            left = (total - n) / rate / 3600 if rate else float("inf")
            print(f"  {n:,}/{total:,} ({rate:.2f}/s, about {left:.1f} h left)", flush=True)


def summary(db: sqlite3.Connection) -> None:
    rows = dict(db.execute("SELECT status, count(*) FROM lookups GROUP BY status").fetchall())
    sim = dict(db.execute("SELECT status, count(*) FROM similar GROUP BY status").fetchall())
    total = db.execute("SELECT count(*) FROM recordings").fetchone()[0]
    print(f"recordings {total:,}; lookups {rows}; similar {sim}", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--store", type=Path, required=True)
    parser.add_argument("--recordings", type=Path, help="artist<TAB>title per line")
    parser.add_argument("--token-file", type=Path)
    parser.add_argument("--import-cache", type=Path)
    args = parser.parse_args()
    db = connect(args.store)
    if args.recordings:
        print(f"recordings added: {load_recordings(db, args.recordings):,}", flush=True)
    if args.import_cache:
        print(f"imported (lookups, similar): {import_cache(db, args.import_cache)}", flush=True)
    if args.token_file:
        harvest(db, Client(args.token_file.read_text().strip()))
    summary(db)
    return 0


if __name__ == "__main__":
    sys.exit(main())
