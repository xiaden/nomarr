"""Do whole-song or section rankings agree more with what ListenBrainz listeners play together?

The seeds' artist and title are sent to ListenBrainz with the user's API token. Never print or store the
token.

Ground truth: ListenBrainz's similar recordings, computed from real listening sessions
(labs.api.listenbrainz.org, algorithm ``ALGORITHM``, up to 100 per recording). For random
seeds from this library, the seed is looked up (``/1/metadata/lookup``, needs the token), its
similar recordings are fetched and matched back to the library by normalised artist and title
(as in playlist_cooccurrence_eval). Each method's top-k is then scored by:

- hit@k: the share of the top k that are among the seed's similar recordings;
- recall@k: the share of the seed's similar recordings (in the library) found in the top k;
- both again with the seed's own artist left out of the ranking and the ground truth.

Seeds are compared paired (sections minus whole-song per seed) with a Wilcoxon signed-rank
test. A seed is used only when at least ``MIN_TRUTH`` of its similar recordings by other
artists are in the library: chosen from the ground truth alone, never from the methods.

PRIMARY measure, fixed before any ListenBrainz data was read (2026-11-29): hit@25 with the
seed's own artist left out (``hit_other_artists@25``), per backbone. Every other number is
descriptive. Sessions reward what people listen to together, so like playlists this measures
"goes together" more than "sounds alike".

API responses are cached in ``--cache`` (JSON) so a rerun asks ListenBrainz nothing new.
Run in the app image on the research stack's network:
    docker run --rm --network nomarr-research_default --entrypoint python3 -w /app \\
        -e PG_DATABASE_URL=... -v <data>/nomarr-research/cache:/app/config/cache:ro \\
        -v <secrets>/listenbrainz_api_key:/token:ro -v $PWD/scripts:/s:ro \\
        -v $OUT:/out nomarr-dev:local /s/segmentation_research/listenbrainz_similarity_eval.py \\
        --token-file /token --cache /out/listenbrainz_cache.json --out /out/listenbrainz_eval.json
"""

from __future__ import annotations

import argparse
import http.client
import json
import os
import random
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from playlist_cooccurrence_eval import KS, recording_key

LOOKUP = "https://api.listenbrainz.org/1/metadata/lookup/"
SIMILAR = "https://labs.api.listenbrainz.org/similar-recordings/json"
ALGORITHM = "session_based_days_9000_session_300_contribution_5_threshold_15_limit_50_skip_30"
MIN_TRUTH = 3
DEPTH = 400
USER_AGENT = "nomarr-research/0.3 (similarity evaluation)"


class Api:
    """ListenBrainz calls with on-disk caching and the rate limit respected."""

    def __init__(self, token: str, cache_path: Path) -> None:
        self._token = token
        self._cache_path = cache_path
        self._cache: dict[str, Any] = json.loads(cache_path.read_text()) if cache_path.exists() else {}
        self._calls = 0

    def save(self) -> None:
        tmp = self._cache_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._cache))
        tmp.replace(self._cache_path)

    def _get(self, url: str, *, auth: bool) -> Any:
        if url in self._cache:
            return self._cache[url]
        for attempt in range(6):
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            if auth:
                request.add_header("Authorization", f"Token {self._token}")
            try:
                with urllib.request.urlopen(request, timeout=60) as response:
                    try:
                        body = json.loads(response.read() or b"null")
                    except ValueError:  # an error page instead of JSON (seen 2026-11-29): try again
                        time.sleep(2**attempt)
                        continue
                    remaining = int(response.headers.get("X-RateLimit-Remaining", "10"))
                    reset_in = float(response.headers.get("X-RateLimit-Reset-In", "0"))
                    if remaining <= 1:
                        time.sleep(reset_in + 0.5)
                    break
            except urllib.error.HTTPError as error:
                if error.code == 429:
                    time.sleep(float(error.headers.get("X-RateLimit-Reset-In", "5")) + 0.5)
                    continue
                if error.code in (400, 404):
                    body = None
                    break
                time.sleep(2**attempt)
            except (OSError, http.client.HTTPException):  # dropped connections, timeouts, URLError
                time.sleep(2**attempt)
        else:
            return None  # gave up: not cached, so a rerun tries again
        self._cache[url] = body
        self._calls += 1
        if self._calls % 100 == 0:
            self.save()
        return body

    def lookup(self, artist: str, title: str) -> str | None:
        query = urllib.parse.urlencode({"artist_name": artist, "recording_name": title})
        body = self._get(f"{LOOKUP}?{query}", auth=True)
        return body.get("recording_mbid") if isinstance(body, dict) else None

    def similar(self, mbid: str) -> list[dict[str, Any]]:
        query = urllib.parse.urlencode({"recording_mbids": mbid, "algorithm": ALGORITHM})
        body = self._get(f"{SIMILAR}?{query}", auth=False)
        return body if isinstance(body, list) else []


def score(ranked: list[int], truth: set[int], k: int) -> dict[str, float]:
    top = ranked[:k]
    found = sum(1 for r in top if r in truth)
    return {
        "hit": found / len(top) if top else float("nan"),
        "recall": found / len(truth) if truth else float("nan"),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--token-file", type=Path, required=True)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seeds", type=int, default=1000, help="seeds with enough ground truth")
    parser.add_argument("--max-lookups", type=int, default=5000)
    parser.add_argument("--rng", type=int, default=20261129)
    args = parser.parse_args()

    from scipy.stats import wilcoxon

    from nomarr.components.ml.segmentation.ml_section_index_comp import index_file, load_section_index
    from nomarr.components.ml.segmentation.ml_section_settings_comp import load_section_thresholds
    from nomarr.facades.research_rankings import section_ranking, section_scores, song_metadata, whole_song_ranking
    from nomarr.helpers.constants.file_states import STATE_PROCESSED
    from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity
    from nomarr.persistence.db import Database
    from nomarr.services.section_index_svc import LoadedIndex

    api = Api(args.token_file.read_text().strip(), args.cache)
    db = Database(url=os.environ["PG_DATABASE_URL"])
    rng = random.Random(args.rng)

    songs = []
    for library in db.library.list_libraries():
        identity = LibraryIdentity(library_uuid=library.library_uuid, name=library.name, root_path=library.root_path)
        songs += [c.identity for c in db.library.list_songs_in_any_state([STATE_PROCESSED], library=identity)]
    meta: dict[Any, dict[str, Any]] = {}
    for i in range(0, len(songs), 2000):
        meta.update(song_metadata(db, songs[i : i + 2000]))
    keys: dict[tuple[str, str], int] = {}
    song_rid: dict[Any, int] = {}
    rid_artist: dict[int, str] = {}
    raw_name: dict[Any, tuple[str, str]] = {}
    for song in songs:
        m = meta.get(song, {})
        artist, title = str(m.get("artist", "")), str(m.get("title", ""))
        key = recording_key(artist, title)
        if key is None:
            continue
        rid = keys.setdefault(key, len(keys))
        song_rid[song] = rid
        rid_artist[rid] = key[0]
        raw_name[song] = (artist, title)
    print(f"library: {len(songs):,} songs, {len(keys):,} recordings with artist and title")

    thresholds = load_section_thresholds(db)
    cache_dir = Path(os.environ.get("NOMARR_CONFIG", "/app/config/config.yaml")).parent / "cache"
    indexes = {}
    for backbone, threshold in thresholds.items():
        path = index_file(cache_dir, backbone, threshold)
        if path.exists():
            info, index_keys, index = load_section_index(path)
            indexes[backbone] = LoadedIndex(info, index_keys, index, {s: i for i, s in enumerate(index_keys)})
    common = [s for s in songs if s in song_rid and all(s in ix.position for ix in indexes.values())]

    # 1. seeds with enough ground truth (chosen from ListenBrainz alone)
    seeds: list[tuple[Any, set[int], set[int]]] = []
    seen_rids: set[int] = set()
    lookups = 0
    started = time.perf_counter()
    for song in rng.sample(common, len(common)):
        if len(seeds) >= args.seeds or lookups >= args.max_lookups:
            break
        rid = song_rid[song]
        if rid in seen_rids:
            continue
        seen_rids.add(rid)
        lookups += 1
        mbid = api.lookup(*raw_name[song])
        if mbid is None:
            continue
        truth: set[int] = set()
        for item in api.similar(mbid):
            key = recording_key(str(item.get("artist_credit_name", "")), str(item.get("recording_name", "")))
            other = keys.get(key) if key else None
            if other is not None and other != rid:
                truth.add(other)
        truth_other = {r for r in truth if rid_artist[r] != rid_artist[rid]}
        if len(truth_other) >= MIN_TRUTH:
            seeds.append((song, truth, truth_other))
        if lookups % 100 == 0:
            print(f"  {lookups} looked up, {len(seeds)} seeds, {time.perf_counter() - started:.0f} s", flush=True)
    api.save()
    print(f"seeds: {len(seeds)} with >= {MIN_TRUTH} similar library recordings by other artists ({lookups} looked up)")

    report: dict[str, Any] = {"algorithm": ALGORITHM, "seeds": len(seeds), "lookups": lookups, "backbones": {}}
    for backbone, loaded in indexes.items():
        rows: list[dict[str, Any]] = []
        for song, truth, truth_other in seeds:
            vector = db.ml.get_song_vector(backbone, song)
            if vector is None:
                continue
            rid = song_rid[song]
            ranked = {
                "whole": whole_song_ranking(db, backbone, vector, DEPTH),
                "sections": section_ranking(loaded, section_scores(loaded, song), DEPTH),
            }
            row: dict[str, Any] = {}
            for method, ranking in ranked.items():
                for exclude_artist in (False, True):
                    rids: list[int] = []
                    for candidate in ranking:
                        r = song_rid.get(candidate)
                        if r is None or r == rid or r in rids:
                            continue
                        if exclude_artist and rid_artist[r] == rid_artist[rid]:
                            continue
                        rids.append(r)
                    tag = method + ("_other_artists" if exclude_artist else "")
                    for k in KS:
                        row[f"{tag}@{k}"] = score(rids, truth_other if exclude_artist else truth, k)
            rows.append(row)
        summary: dict[str, Any] = {"seeds": len(rows), "primary": "hit_other_artists@25"}
        for tag in ("", "_other_artists"):
            for k in KS:
                for metric in ("hit", "recall"):
                    whole = np.array([r[f"whole{tag}@{k}"][metric] for r in rows])
                    sect = np.array([r[f"sections{tag}@{k}"][metric] for r in rows])
                    diff = sect - whole
                    nonzero = diff[diff != 0]
                    summary[f"{metric}{tag}@{k}"] = {
                        "whole_song": float(np.nanmean(whole)),
                        "sections": float(np.nanmean(sect)),
                        "sections_minus_whole": float(np.nanmean(diff)),
                        "seeds_sections_better": int((diff > 0).sum()),
                        "seeds_whole_better": int((diff < 0).sum()),
                        "seeds_tied": int((diff == 0).sum()),
                        "wilcoxon_p": float(wilcoxon(nonzero).pvalue) if nonzero.size >= 10 else None,
                    }
        report["backbones"][backbone] = summary
        print(f"\n{backbone} ({len(rows)} seeds): mean per seed, sections vs whole-song")
        for name, s in summary.items():
            if name in ("seeds", "primary"):
                continue
            mark = "*" if name == summary["primary"] else " "
            p = s["wilcoxon_p"]
            print(
                f" {mark}{name:24s} sections {s['sections']:.3f}  whole {s['whole_song']:.3f}"
                f"  | seeds better: sections {s['seeds_sections_better']} / whole {s['seeds_whole_better']}"
                f"  p={'n/a' if p is None else f'{p:.2g}'}"
            )
    args.out.write_text(json.dumps(report, indent=1))
    print(f"\nwrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
