"""Mood weight against sound, judged by Deezer playlists made for a mood (continuous values only).

Tests the other use of section moods, matching a seed's mood shape (deezer_mood_sections.py tests
raw section moods). Same method as mood_weight_sweep_aotm.py, with Deezer mood playlists
(deezer_mood_counts.py: kept only as which library recordings shared a playlist, and the playlist's
mood terms) as ground truth. Only raw continuous scores are used: section sound transport and the
1-D transport of section mood scores. No shares, tiers or cut-offs.

For each mood, seeds are library recordings that share at least one of that mood's playlists with
at least ``MIN_TRUTH`` library recordings by other artists (a random ``MAX_SEEDS`` when there are
more); a seed's ground truth is those playlist-mates. Each seed's 1,000 nearest songs by section
sound (seed's artist left out) are ranked by sound + w * mood transport for every mood's weight
(the matching mood, and the others as controls), scored by average precision of the playlist-mates.
Seeds are split by hash into tune and test halves as in mood_weight_sweep.py.

PRIMARY measure, fixed 2026-12-03 before running: per playlist mood, the test-half gain in mean AP
from that mood's own weight at the tune half's peak weight over w = 0 (sound alone), with a 95%
bootstrap interval over test seeds (2,000 resamples). Six moods; a gain is read as real when its
interval excludes 0. Control moods' curves are descriptive.
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mood_transport_value import transport_cost, wasserstein_1d
from mood_weight_sweep import WEIGHTS, average_precision, half
from playlist_cooccurrence_eval import recording_key

CANDIDATES = 1000
MIN_TRUTH = 2
MAX_SEEDS = 1500
BOOTSTRAP = 2000


def mood_truth(
    store: Path, keys: dict[tuple[str, str], int], rid_artist: dict[int, str]
) -> dict[str, dict[int, set[int]]]:
    """Per mood: each library recording's playlist-mates (other artists) in that mood's Deezer playlists."""
    db = sqlite3.connect(f"file:{store}?mode=ro", uri=True)
    playlist_moods: dict[str, set[str]] = defaultdict(set)
    for h, mood in db.execute("SELECT p.playlist_hash, t.mood FROM playlists p JOIN terms t ON t.term = p.term"):
        playlist_moods[h].add(mood)
    members: dict[str, set[int]] = defaultdict(set)
    for h, artist, title in db.execute("SELECT playlist_hash, key_artist, key_title FROM members"):
        rid = keys.get((artist, title))
        if rid is not None:
            members[h].add(rid)
    truth: dict[str, dict[int, set[int]]] = defaultdict(lambda: defaultdict(set))
    for h, rids in members.items():
        for mood in playlist_moods.get(h, ()):
            for rid in rids:
                truth[mood][rid] |= {r for r in rids if r != rid and rid_artist[r] != rid_artist[rid]}
    return {m: {r: s for r, s in t.items() if len(s) >= MIN_TRUTH} for m, t in truth.items()}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--store", type=Path, required=True, help="deezer_counts.sqlite")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    from nomarr.components.ml.segmentation.ml_mood_index_comp import MOOD_DIMS, PLAYLIST_MOODS, mood_index_file
    from nomarr.components.ml.segmentation.ml_section_index_comp import index_file, load_section_index
    from nomarr.components.ml.segmentation.ml_section_similarity_comp import SongSections
    from nomarr.facades.research_rankings import song_metadata
    from nomarr.helpers.constants.file_states import STATE_PROCESSED
    from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity
    from nomarr.persistence.db import Database

    db = Database(url=os.environ["PG_DATABASE_URL"])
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
    for song in songs:
        m = meta.get(song, {})
        key = recording_key(str(m.get("artist", "")), str(m.get("title", "")))
        if key is not None:
            rid = keys.setdefault(key, len(keys))
            song_rid[song] = rid
            rid_artist[rid] = key[0]
    truth = mood_truth(args.store, keys, rid_artist)
    print("seeds available per mood: " + ", ".join(f"{m} {len(t):,}" for m, t in sorted(truth.items())), flush=True)

    cache = Path(os.environ.get("NOMARR_CONFIG", "/app/config/config.yaml")).parent / "cache"
    threshold = 0.55
    _info, index_keys, index = load_section_index(index_file(cache, "musicnn", threshold))
    with np.load(mood_index_file(cache, threshold), allow_pickle=True) as data:
        m_paths = [str(p) for p in data["song_path"]]
        m_offsets = np.concatenate([[0], np.cumsum(data["counts"])]).astype(np.int64)
        m_sections = data["section_scores"].astype(np.float32)
    mood_pos = {p: i for i, p in enumerate(m_paths)}
    s_counts = np.diff(index.offsets)
    to_mood = {
        i: j
        for i, k in enumerate(index_keys)
        if (j := mood_pos.get(k.normalized_path)) is not None and m_offsets[j + 1] - m_offsets[j] == s_counts[i]
    }
    position = {k: i for i, k in enumerate(index_keys)}
    rng = np.random.default_rng(20261202)
    vectors = index.vectors
    a_idx, b_idx = rng.integers(0, vectors.shape[0], 20000), rng.integers(0, vectors.shape[0], 20000)
    s_sound = float(np.std(1.0 - np.sum(vectors[a_idx].astype(np.float32) * vectors[b_idx].astype(np.float32), axis=1)))
    ma, mb = rng.integers(0, m_sections.shape[0], 20000), rng.integers(0, m_sections.shape[0], 20000)
    s_mood = np.std(np.abs(m_sections[ma] - m_sections[mb]), axis=0)
    dims = [MOOD_DIMS.index(m) for m in PLAYLIST_MOODS]

    report: dict[str, Any] = {"weights": WEIGHTS.tolist(), "max_seeds": MAX_SEEDS, "playlist_moods": {}}
    started = time.perf_counter()
    for playlist_mood in PLAYLIST_MOODS:
        mood_truths = truth.get(playlist_mood, {})
        seeds, taken = [], set()
        for song in songs:
            rid, i = song_rid.get(song), position.get(song)
            if rid is None or i is None or i not in to_mood or rid in taken or rid not in mood_truths:
                continue
            taken.add(rid)
            seeds.append(i)
        eligible = len(seeds)
        if eligible > MAX_SEEDS:
            seeds = sorted(np.random.default_rng(20261203).choice(seeds, MAX_SEEDS, replace=False).tolist())
        ap = np.full((len(seeds), len(dims), WEIGHTS.size), np.nan, dtype=np.float32)
        halves = np.array([half(index_keys[i]) for i in seeds])
        for row, seed in enumerate(seeds):
            lo, hi = int(index.offsets[seed]), int(index.offsets[seed + 1])
            seed_sec = SongSections(vectors[lo:hi].astype(np.float32), index.weights[lo:hi].astype(np.float32))
            seed_rid = song_rid[index_keys[seed]]
            artist = rid_artist[seed_rid]
            cands = []
            for c in np.argsort(-index.scores(seed_sec)):
                rid = song_rid.get(index_keys[c])
                if c == seed or c not in to_mood or rid is None or rid == seed_rid or rid_artist[rid] == artist:
                    continue
                cands.append(int(c))
                if len(cands) == CANDIDATES:
                    break
            relevant = np.array([song_rid[index_keys[c]] in mood_truths[seed_rid] for c in cands])
            if not relevant.any():
                continue
            cands_arr = np.array(cands)
            width = int(s_counts[cands_arr].max())
            cv = np.zeros((len(cands), width, vectors.shape[1]), dtype=np.float32)
            cw = np.zeros((len(cands), width))
            cm = np.zeros((len(cands), width, len(MOOD_DIMS)), dtype=np.float32)
            for r, c in enumerate(cands):
                clo, chi = int(index.offsets[c]), int(index.offsets[c + 1])
                mlo = int(m_offsets[to_mood[c]])
                cv[r, : chi - clo] = vectors[clo:chi]
                cw[r, : chi - clo] = index.weights[clo:chi]
                cm[r, : chi - clo] = m_sections[mlo : mlo + chi - clo]
            slo = int(m_offsets[to_mood[seed]])
            sm = m_sections[slo : slo + hi - lo]
            a = seed_sec.weights.astype(np.float64)
            sound = (1.0 - np.einsum("kd,nmd->nkm", seed_sec.vectors, cv).astype(np.float64)) / s_sound
            e_cost = transport_cost(sound, a, cw)
            for j, d in enumerate(dims):
                m_cost = (
                    np.array(
                        [
                            wasserstein_1d(sm[:, d], a, cm[r, : int(s_counts[c]), d], cw[r, : int(s_counts[c])])
                            for r, c in enumerate(cands)
                        ]
                    )
                    / s_mood[d]
                )
                for w_i, w in enumerate(WEIGHTS):
                    ap[row, j, w_i] = average_precision(np.argsort(e_cost + w * m_cost, kind="stable"), relevant)
            if (row + 1) % 100 == 0:
                print(f"  {playlist_mood}: {row + 1}/{len(seeds)} ({time.perf_counter() - started:.0f} s)", flush=True)
        used = np.isfinite(ap[:, 0, 0])
        out: dict[str, Any] = {"eligible": eligible, "seeds": int(used.sum()), "weights_by_mood": {}}
        print(
            f"\n{playlist_mood} playlists: {used.sum()} seeds of {eligible:,} eligible"
            f" ({time.perf_counter() - started:.0f} s)",
            flush=True,
        )
        for j, mood in enumerate(PLAYLIST_MOODS):
            curves = {}
            for name in ("tune", "test"):
                rows = ap[used & (halves == name), j, :]
                curves[name] = (rows.mean(axis=0), rows.std(axis=0) / np.sqrt(max(len(rows), 1)))
            peak = int(np.argmax(curves["tune"][0]))
            test = curves["test"][0]
            test_rows = ap[used & (halves == "test"), j, :]
            gains = test_rows[:, peak] - test_rows[:, 0]
            boot = [gains[rng.integers(0, gains.size, gains.size)].mean() for _ in range(BOOTSTRAP)]
            ci = np.percentile(boot, [2.5, 97.5])
            out["weights_by_mood"][mood] = {
                "tune_mean_ap": curves["tune"][0].tolist(),
                "test_mean_ap": test.tolist(),
                "test_se_ap": curves["test"][1].tolist(),
                "peak_weight": float(WEIGHTS[peak]),
                "gain_test_at_peak": float(test[peak] - test[0]),
                "gain_ci95": [float(ci[0]), float(ci[1])],
            }
            mark = "*" if mood == playlist_mood else " "
            pick = [
                0,
                int(np.argmin(abs(WEIGHTS - 0.5))),
                int(np.argmin(abs(WEIGHTS - 1))),
                int(np.argmin(abs(WEIGHTS - 3))),
            ]
            print(
                f" {mark}{mood:10s} weight: peak {WEIGHTS[peak]:6.3f}, test gain {test[peak] - test[0]:+.4f}"
                f" [{ci[0]:+.4f}, {ci[1]:+.4f}]; test AP at w=0/0.5/1/3: " + " ".join(f"{test[i]:.4f}" for i in pick),
                flush=True,
            )
        report["playlist_moods"][playlist_mood] = out
        args.out.write_text(json.dumps(report, indent=1))
    print(f"\nwrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
