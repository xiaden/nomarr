"""Mood weight against sound, judged by human playlists made for a mood (Art of the Mix 2011).

ListenBrainz co-listening showed no peak for any mood weight (mood_weight_sweep.py), as co-listening
isn't mood-driven, so this uses playlists made for a mood. AotM-2011 playlists carry a category; the
mood ones map to the mood heads:

    sad       <- Depression, Break Up
    relaxed   <- Sleep, Ambient
    danceable <- Dance/House

For each of those moods, seeds are library songs in at least one playlist of its categories;
a seed's ground truth is its playlist-mates there that are in the library, by other artists
(at least ``MIN_TRUTH``). Each seed's 1,000 nearest songs by section sound (seed's artist left
out) are ranked by sound transport + w * mood transport, for every mood's weight (the matching
mood and the others as controls), and scored by average precision of the playlist-mates. Seeds
are split by hash into tune and test halves as in mood_weight_sweep.py. A mood weight that
helps only when it matches the playlists' mood is evidence of mood fit; one that helps for any
mood is not.
"""

from __future__ import annotations

import argparse
import gzip
import json
import os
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

CATEGORIES = {"sad": ("Depression", "Break Up"), "relaxed": ("Sleep", "Ambient"), "danceable": ("Dance/House",)}
CANDIDATES = 1000
MIN_TRUTH = 2


def mood_truth(
    path: Path, keys: dict[tuple[str, str], int], rid_artist: dict[int, str]
) -> dict[str, dict[int, set[int]]]:
    """Per mood: each library recording's playlist-mates (other artists) in that mood's playlists."""
    category_mood = {c: m for m, cats in CATEGORIES.items() for c in cats}
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        playlists = json.load(handle)
    truth: dict[str, dict[int, set[int]]] = {m: defaultdict(set) for m in CATEGORIES}
    for playlist in playlists:
        mood = category_mood.get(playlist.get("category", ""))
        if mood is None:
            continue
        rids = set()
        for pair in playlist["playlist"]:
            key = recording_key(str(pair[0][0]), str(pair[0][1]))
            rid = keys.get(key) if key else None
            if rid is not None:
                rids.add(rid)
        for rid in rids:
            truth[mood][rid] |= {r for r in rids if r != rid and rid_artist[r] != rid_artist[rid]}
    return {m: {r: s for r, s in t.items() if len(s) >= MIN_TRUTH} for m, t in truth.items()}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--aotm", type=Path, required=True)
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
    truth = mood_truth(args.aotm, keys, rid_artist)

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

    report: dict[str, Any] = {"weights": WEIGHTS.tolist(), "playlist_moods": {}}
    started = time.perf_counter()
    for playlist_mood, mood_truths in truth.items():
        seeds, taken = [], set()
        for song in songs:
            rid, i = song_rid.get(song), position.get(song)
            if rid is None or i is None or i not in to_mood or rid in taken or rid not in mood_truths:
                continue
            taken.add(rid)
            seeds.append(i)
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
        used = np.isfinite(ap[:, 0, 0])
        out: dict[str, Any] = {"seeds": int(used.sum()), "weights_by_mood": {}}
        print(f"\n{playlist_mood} playlists: {used.sum()} seeds ({time.perf_counter() - started:.0f} s)", flush=True)
        for j, mood in enumerate(PLAYLIST_MOODS):
            curves = {}
            for name in ("tune", "test"):
                rows = ap[used & (halves == name), j, :]
                curves[name] = (rows.mean(axis=0), rows.std(axis=0) / np.sqrt(max(len(rows), 1)))
            peak = int(np.argmax(curves["tune"][0]))
            test = curves["test"][0]
            out["weights_by_mood"][mood] = {
                "tune_mean_ap": curves["tune"][0].tolist(),
                "test_mean_ap": test.tolist(),
                "test_se_ap": curves["test"][1].tolist(),
                "peak_weight": float(WEIGHTS[peak]),
                "gain_test_at_peak": float(test[peak] - test[0]),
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
                f" (se {curves['test'][1][0]:.4f}); test AP at w=0/0.5/1/3: "
                + " ".join(f"{test[i]:.4f}" for i in pick),
                flush=True,
            )
        report["playlist_moods"][playlist_mood] = out
    args.out.write_text(json.dumps(report, indent=1))
    print(f"\nwrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
