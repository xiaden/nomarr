"""Do whole-song or section rankings agree more with human playlists? (AotM-2011, Spotify MPD.)

Besides the blind duels, both similarity methods are checked against public playlists.

Ground truth is a public set of human-made playlists, read as published:
- Art of the Mix 2011 (AotM-2011, McFee & Lanckriet, ISMIR 2012): 101,343 playlists posted to
  artofthemix.org up to 2011, one ``aotm2011_playlists.json.gz`` (cite the paper if used);
- the Spotify Million Playlist Dataset (MPD: 1,000,000 playlists, research and non-commercial
  use only), its zip or extracted folder. No longer downloadable from AIcrowd (2026-11-29).
Two songs "go together" when people put them in the same playlist. For random seeds from this
library, each method's top-k matches (library songs that also appear in the playlists) are
scored by:

- hit@k: the share of the top k that share at least one playlist with the seed;
- lift@k: the mean of co * P / (n_seed * n_match), co-occurrence against what popularity
  alone would give (P playlists; n = playlists a song is in): 1 is chance;
- the same with the seed's own artist left out (same-artist matches are easy co-occurrences);
- a random baseline: k random matched songs.

Seeds are compared paired: per seed, sections minus whole-song, with a Wilcoxon signed-rank
test and a count of seeds each method wins.

PRIMARY measure, fixed before any real data was read (2026-11-29): lift@25 with the seed's
own artist left out (``lift_other_artists@25``), per backbone. FAILED its sanity check on the
first AotM-2011 run (2026-11-29): as first written, log((co + 0.5) * P / (n_seed * n_match)),
random songs scored above both methods although both hit shared playlists ~4x as often, because
the +0.5 favours rare songs and random picks are mostly rare. The formula is now plain lift,
changed after seeing results, so no measure of that run or later runs is primary: all are
descriptive. Every other number is
descriptive: with 24 comparisons per backbone, a smoke test on random playlists produced
p = 0.015 by chance, so only the primary measure's p-value is read as evidence. Human playlists reward what people put together
(genre, era, scene) as much as how songs sound, so this measures "playlist-worthiness", not
the sound match the duels measure. Songs are matched by normalised artist and title.

Run in the app image on the research stack's network (CPU only; the dataset read once):
    docker run --rm --network nomarr-research_default --entrypoint python3 -w /app \\
        -e PG_DATABASE_URL=... -v <data>/nomarr-research/cache:/app/config/cache:ro \\
        -v $MPD_ZIP:/mpd.zip:ro -v $PWD/scripts:/s:ro -v $OUT:/out nomarr-dev:local \\
        /s/segmentation_research/playlist_cooccurrence_eval.py /mpd.zip --out /out/mpd_eval.json
"""

from __future__ import annotations

import argparse
import gzip
import json
import logging
import math
import os
import random
import re
import sys
import time
import zipfile
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np

if TYPE_CHECKING:
    from collections.abc import Iterator

logging.basicConfig(level=logging.WARNING)
log = logging.getLogger("mpd_eval")

KS = (10, 25, 50)
DEPTH = 400  # each method's ranking depth before keeping only matched songs

_BRACKETS = re.compile(r"[\(\[][^\)\]]*[\)\]]")
_VERSION = re.compile(
    r"\s+-\s+.*\b(remaster|remastered|live|version|edit|mix|mono|stereo|single|radio|demo|acoustic|bonus|deluxe)\b.*$"
)
_FEAT = re.compile(r"\s+(feat\.?|ft\.?|featuring)\s+.*$")
_APOSTROPHES = re.compile(r"['\u2019`]")
_NON_WORD = re.compile(r"[^\w\s]")
_SPACES = re.compile(r"\s+")


def norm_title(title: str) -> str:
    """Title without bracketed notes, " - Remastered"-style suffixes, featured artists or punctuation."""
    text = title.casefold()
    text = _BRACKETS.sub(" ", text)
    text = _VERSION.sub("", text)
    text = _FEAT.sub("", text)
    text = _NON_WORD.sub(" ", _APOSTROPHES.sub("", text))
    return _SPACES.sub(" ", text).strip()


def norm_artist(artist: str) -> str:
    """Main artist: before a featured artist or a comma, no leading "the", no punctuation."""
    text = artist.casefold()
    text = _FEAT.sub("", text)
    text = text.split(",")[0]
    text = _NON_WORD.sub(" ", _APOSTROPHES.sub("", text))
    text = _SPACES.sub(" ", text).strip()
    return text.removeprefix("the ").strip()


def recording_key(artist: str, title: str) -> tuple[str, str] | None:
    key = (norm_artist(artist), norm_title(title))
    return key if key[0] and key[1] else None


def playlist_tracks(path: Path) -> Iterator[list[tuple[str, str]]]:
    """Each playlist's ``(artist, title)`` pairs: AotM-2011 ``.json.gz``, or MPD zip/folder."""
    if path.name.endswith(".json.gz"):  # AotM-2011: [{"playlist": [[[artist, title], msd_id], ...]}, ...]
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            for playlist in json.load(handle):
                yield [(str(pair[0][0]), str(pair[0][1])) for pair in playlist["playlist"]]
        return

    def slices() -> Iterator[tuple[str, bytes]]:
        if path.is_dir():
            for file in sorted(path.glob("**/mpd.slice.*.json")):
                yield file.name, file.read_bytes()
        else:
            with zipfile.ZipFile(path) as archive:
                for name in sorted(n for n in archive.namelist() if re.search(r"mpd\.slice\.[\d-]+\.json$", n)):
                    yield name, archive.read(name)

    for _name, raw in slices():
        for playlist in json.loads(raw)["playlists"]:
            yield [(t["artist_name"], t["track_name"]) for t in playlist["tracks"]]


def read_playlists(path: Path, keys: dict[tuple[str, str], int]) -> tuple[list[np.ndarray], int]:
    """Playlist ids each matched recording appears in, and the number of playlists read."""
    occurrences: list[list[int]] = [[] for _ in range(len(set(keys.values())))]
    playlists = 0
    started = time.perf_counter()
    for tracks in playlist_tracks(path):
        seen: set[int] = set()
        for artist, title in tracks:
            key = recording_key(artist, title)
            rid = keys.get(key) if key else None
            if rid is not None and rid not in seen:
                seen.add(rid)
                occurrences[rid].append(playlists)
        playlists += 1
        if playlists % 100_000 == 0:
            print(f"  {playlists:,} playlists, {time.perf_counter() - started:.0f} s", flush=True)
    return [np.asarray(o, dtype=np.int32) for o in occurrences], playlists


def cooccurrence(a: np.ndarray, b: np.ndarray) -> int:
    if a.size == 0 or b.size == 0:
        return 0
    return int(np.intersect1d(a, b, assume_unique=True).size)


def score_list(seed_rid: int, matches: list[int], occ: list[np.ndarray], playlists: int, k: int) -> dict[str, float]:
    top = matches[:k]
    if not top:
        return {"hit": math.nan, "lift": math.nan, "n": 0}
    n_seed = occ[seed_rid].size
    co = [cooccurrence(occ[seed_rid], occ[r]) for r in top]
    lift = [c * playlists / (n_seed * max(occ[r].size, 1)) for c, r in zip(co, top, strict=True)]
    return {"hit": sum(c > 0 for c in co) / len(top), "lift": float(np.mean(lift)), "n": len(top)}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("playlists", type=Path, help="aotm2011_playlists.json.gz, or the MPD zip or folder")
    parser.add_argument("--seeds", type=int, default=1000, help="seeds per backbone")
    parser.add_argument("--min-playlists", type=int, default=20, help="a seed must be in at least this many playlists")
    parser.add_argument("--out", type=Path, default=Path("mpd_eval.json"))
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

    db = Database(url=os.environ["PG_DATABASE_URL"])
    rng = random.Random(args.rng)

    # 1. the library's recordings
    songs = []
    for library in db.library.list_libraries():
        identity = LibraryIdentity(library_uuid=library.library_uuid, name=library.name, root_path=library.root_path)
        songs += [c.identity for c in db.library.list_songs_in_any_state([STATE_PROCESSED], library=identity)]
    meta: dict[Any, dict[str, Any]] = {}
    for i in range(0, len(songs), 2000):
        meta.update(song_metadata(db, songs[i : i + 2000]))
    keys: dict[tuple[str, str], int] = {}
    song_rid: dict[Any, int] = {}
    song_artist: dict[Any, str] = {}
    for song in songs:
        m = meta.get(song, {})
        key = recording_key(str(m.get("artist", "")), str(m.get("title", "")))
        if key is None:
            continue
        rid = keys.setdefault(key, len(keys))
        song_rid[song] = rid
        song_artist[song] = key[0]
    print(f"library: {len(songs):,} songs, {len(keys):,} recordings with artist and title")

    # 2. the MPD
    occ, playlists = read_playlists(args.playlists, keys)
    in_mpd = sum(1 for o in occ if o.size)
    print(f"playlists: {playlists:,}; {in_mpd:,} of {len(keys):,} library recordings appear in them")

    report: dict[str, Any] = {
        "dataset": args.playlists.name,
        "playlists": playlists,
        "library_songs": len(songs),
        "library_recordings": len(keys),
        "recordings_in_mpd": in_mpd,
        "backbones": {},
    }
    thresholds = load_section_thresholds(db)
    cache_dir = Path(os.environ.get("NOMARR_CONFIG", "/app/config/config.yaml")).parent / "cache"
    matched_rids = [r for r, o in enumerate(occ) if o.size]

    for backbone, threshold in thresholds.items():
        path = index_file(cache_dir, backbone, threshold)
        if not path.exists():
            print(f"{backbone}: no section index at {path.name}, skipped")
            continue
        info, index_keys, index = load_section_index(path)
        loaded = LoadedIndex(info, index_keys, index, {s: i for i, s in enumerate(index_keys)})
        pool = [s for s in index_keys if s in song_rid and occ[song_rid[s]].size >= args.min_playlists]
        seeds = rng.sample(pool, min(args.seeds, len(pool)))
        print(f"{backbone}: {len(pool):,} possible seeds, {len(seeds)} used")
        rows: list[dict[str, Any]] = []
        started = time.perf_counter()
        for n, seed in enumerate(seeds):
            vector = db.ml.get_song_vector(backbone, seed)
            if vector is None:
                continue
            seed_rid, seed_artist = song_rid[seed], song_artist[seed]
            ranked = {
                "whole": whole_song_ranking(db, backbone, vector, DEPTH),
                "sections": section_ranking(loaded, section_scores(loaded, seed), DEPTH),
            }
            row: dict[str, Any] = {}
            for method, ranking in ranked.items():
                for exclude_artist in (False, True):
                    matches: list[int] = []
                    for song in ranking:
                        rid = song_rid.get(song)
                        if rid is None or rid == seed_rid or rid in matches or not occ[rid].size:
                            continue
                        if exclude_artist and song_artist[song] == seed_artist:
                            continue
                        matches.append(rid)
                    tag = method + ("_other_artists" if exclude_artist else "")
                    for k in KS:
                        row[f"{tag}@{k}"] = score_list(seed_rid, matches, occ, playlists, k)
            baseline = [r for r in rng.sample(matched_rids, min(max(KS) * 2, len(matched_rids))) if r != seed_rid]
            for k in KS:
                row[f"random@{k}"] = score_list(seed_rid, baseline, occ, playlists, k)
            rows.append(row)
            if n % 100 == 0:
                print(f"  {n}/{len(seeds)} seeds, {time.perf_counter() - started:.0f} s", flush=True)

        summary: dict[str, Any] = {"seeds": len(rows)}
        for tag in ("", "_other_artists"):
            for k in KS:
                for metric in ("hit", "lift"):
                    whole = np.array([r[f"whole{tag}@{k}"][metric] for r in rows])
                    sect = np.array([r[f"sections{tag}@{k}"][metric] for r in rows])
                    ok = ~(np.isnan(whole) | np.isnan(sect))
                    diff = sect[ok] - whole[ok]
                    nonzero = diff[diff != 0]
                    p = float(wilcoxon(nonzero).pvalue) if nonzero.size >= 10 else None
                    rand = np.array([r[f"random@{k}"][metric] for r in rows])
                    summary[f"{metric}{tag}@{k}"] = {
                        "whole_song": float(np.nanmean(whole)),
                        "sections": float(np.nanmean(sect)),
                        "random": float(np.nanmean(rand)),
                        "sections_minus_whole": float(diff.mean()) if diff.size else None,
                        "seeds_sections_better": int((diff > 0).sum()),
                        "seeds_whole_better": int((diff < 0).sum()),
                        "seeds_tied": int((diff == 0).sum()),
                        "wilcoxon_p": p,
                    }
        summary["primary"] = None  # the pre-set primary measure failed its sanity check (see the docstring)
        report["backbones"][backbone] = summary
        print(f"\n{backbone} ({len(rows)} seeds): mean per seed, sections vs whole-song (random)")
        for name, s in summary.items():
            if name in ("seeds", "primary"):
                continue
            p = s["wilcoxon_p"]
            mark = " "
            print(
                f" {mark}{name:24s} sections {s['sections']:.3f}  whole {s['whole_song']:.3f}  random {s['random']:.3f}"
                f"  | seeds better: sections {s['seeds_sections_better']} / whole {s['seeds_whole_better']}"
                f"  p={'n/a' if p is None else f'{p:.2g}'}"
            )
    args.out.write_text(json.dumps(report, indent=1))
    print(f"\nwrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
