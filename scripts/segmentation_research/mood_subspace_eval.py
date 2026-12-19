"""Mood-head subspace similarity: "happy, but a different happy" against "the same happy" (pre-registered).

Compares the mood subspaces of two songs with each other instead of averaging them, which tells "happy, but
differently" from "happy in the same way". Follows mood_head_units.py, which found the 100 per-unit
contributions of each musicnn mood head are rich (12-14 principal components for 90% of variance, no dead
units).

Each musicnn mood head is 200 -> dense 100 + ReLU -> dense 2 -> softmax. For a patch embedding ``e``:
``h = relu(e W1 + b1)``, ``v = W2[:, mood] - W2[:, not_mood]``, and the 100 contributions
``c_i = h_i * v_i`` sum (plus bias) to the patch's mood logit. Embeddings and contributions are never
averaged.

Arms (musicnn only; effnet has no mood heads), for mood m and song s:
- A (subspace). Pooling: MEDOID patch. M_m(s) is the contribution vector c of the audible patch
  (silence_mask) that minimises the summed cosine distance to the song's other audible patches'
  contribution vectors (the same mood). sim_A(s, t) = cosine(M_m(s), M_m(t)).
- B (scalar baseline). Pooling: MEDIAN over audible patches of the head's mood probability
  p_m(s) (recomputed from the head weights; mood_head_units.py showed these match the stored
  stream to <1e-3). sim_B(s, t) = -|p_m(s) - p_m(t)|.
- C (secondary only). Pooling: as A per mood; sim_C = sum over the 6 moods of sim_A, equal weight.

PRIMARY measure, fixed 2026-12-18 before any scoring: Deezer mood playlists (deezer_mood_counts.py
store; kept in memory only, never written out). Per mood m, each library-matched seed recording
sharing a mood-m playlist with at least MIN_TRUTH library recordings by other artists is a seed
(mood_weight_sweep_deezer.mood_truth). Every other library song (seed's artist left out, one song per
recording) is ranked by sim_A and by sim_B; hit@100 = fraction of the seed's same-playlist songs by
OTHER artists found in the top 100. Test: paired one-sided Wilcoxon signed-rank over all
(mood, seed) pairs pooled across moods, H1: A > B, alpha 0.025. Effect (median and mean paired
difference, A and B means) is reported per mood and pooled, with seed counts.

SECONDARY (descriptive, no test claims): ListenBrainz co-listening hit_other_artists@100 for arm C on
the seeds of listenbrainz_medoid_eval.py, beside that script's musicnn medoid, mean-whole and
sections results.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from listenbrainz_full_eval import ground_truth
from listenbrainz_similarity_eval import DEPTH, score
from mood_head_units import MOODS, head_weights
from mood_weight_sweep_deezer import mood_truth
from playlist_cooccurrence_eval import recording_key

ALPHA = 0.025
TOP = 100
BATCH = 128


def song_features(e: np.ndarray, heads: dict[str, dict[str, np.ndarray]], mood_class: dict[str, int]):
    """Per mood: the medoid contribution vector (unit length) and the median mood probability."""
    medoids = np.zeros((len(MOODS), 100), dtype=np.float32)
    median_p = np.zeros(len(MOODS), dtype=np.float32)
    for k, m in enumerate(MOODS):
        w, j = heads[m], mood_class[m]
        h = np.maximum(e @ w["W1"] + w["b1"], 0)
        v = w["W2"][:, j] - w["W2"][:, 1 - j]
        c = h * v
        logit = c.sum(axis=1) + w["b2"][j] - w["b2"][1 - j]
        median_p[k] = np.median(1.0 / (1.0 + np.exp(-logit)))
        norm = np.linalg.norm(c, axis=1, keepdims=True)
        u = np.divide(c, norm, out=np.zeros_like(c), where=norm > 0)
        # minimum summed cosine distance == maximum summed cosine similarity to all the patches
        medoids[k] = u[int(np.argmax(u @ u.sum(axis=0)))]
    return medoids, median_p


def build_features(db: Any, songs: list[Any], weights: Path, cache: Path):
    from nomarr.components.ml.inference.ml_embedding_stream_comp import stream_embeddings, stream_loudness_db
    from nomarr.components.ml.segmentation.ml_mood_index_comp import _HEAD_OF
    from nomarr.components.ml.segmentation.ml_segmentation_comp import silence_mask

    if cache.exists():
        with np.load(cache, allow_pickle=True) as data:
            return list(data["library"]), list(data["path"]), data["medoids"], data["median_p"]
    heads = head_weights(weights)
    mood_class = {m: _HEAD_OF[m][1] for m in MOODS}
    kept, medoids, probs = [], [], []
    started = time.perf_counter()
    for done, song in enumerate(songs, start=1):
        stream = db.ml.get_embedding_stream(song, "musicnn")
        if stream is not None:
            e = stream_embeddings(stream)[silence_mask(stream_loudness_db(stream))].astype(np.float64)
            if e.shape[0]:
                md, p = song_features(e, heads, mood_class)
                kept.append(song)
                medoids.append(md)
                probs.append(p)
        if done % 2000 == 0:
            print(f"  features {done:,}/{len(songs):,} ({time.perf_counter() - started:.0f} s)", flush=True)
    tmp = cache.with_name(cache.name + ".tmp.npz")
    np.savez(
        tmp,
        medoids=np.stack(medoids),
        median_p=np.stack(probs),
        library=np.array([s.library.library_uuid for s in kept], dtype=object),
        path=np.array([s.normalized_path for s in kept], dtype=object),
    )
    os.replace(tmp, cache)
    with np.load(cache, allow_pickle=True) as data:
        return list(data["library"]), list(data["path"]), data["medoids"], data["median_p"]


def top_recordings(sims: np.ndarray, rid_of: np.ndarray, artist_of: np.ndarray, seed_rid: int, seed_artist: int):
    """The first TOP distinct recordings by descending sim, seed's artist and own recording left out."""
    s = np.where((artist_of == seed_artist) | (rid_of == seed_rid) | (rid_of < 0), -np.inf, sims)
    top = np.argpartition(-s, DEPTH)[:DEPTH]
    out: list[int] = []
    for i in top[np.argsort(-s[top], kind="stable")]:
        r = int(rid_of[i])
        if r not in out:
            out.append(r)
            if len(out) == TOP:
                break
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--weights", type=Path, default=Path("<data>/nomarr-research/cache/mood_head_weights.npz"))
    parser.add_argument(
        "--deezer-store", type=Path, default=Path("<data>/nomarr-research/datasets/deezer/deezer_counts.sqlite")
    )
    parser.add_argument(
        "--lb-store", type=Path, default=Path("<data>/nomarr-research/datasets/listenbrainz/listenbrainz.sqlite")
    )
    parser.add_argument(
        "--earlier-rows", type=Path, default=Path("<data>/nomarr-research/eval/listenbrainz_full_eval.rows.jsonl")
    )
    parser.add_argument(
        "--medoid-json", type=Path, default=Path("<data>/nomarr-research/eval/listenbrainz_medoid_eval.json")
    )
    parser.add_argument("--cache", type=Path, default=Path("<data>/nomarr-research/cache/mood_subspace_medoids.npz"))
    parser.add_argument(
        "--sound-medoids", type=Path, default=Path("<data>/nomarr-research/eval/whole-medoid-musicnn.npz")
    )
    parser.add_argument("--out", type=Path, default=Path("<data>/nomarr-research/eval/mood_subspace_eval.json"))
    parser.add_argument("--limit", type=int, default=0, help="smoke test: first N songs (separate cache advised)")
    args = parser.parse_args()

    from scipy.stats import wilcoxon

    from nomarr.components.ml.segmentation.ml_section_index_comp import processed_songs
    from nomarr.facades.research_rankings import song_metadata
    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.persistence.db import Database

    started = time.perf_counter()
    db = Database(url=os.environ["PG_DATABASE_URL"])
    songs = processed_songs(db)
    if args.limit:
        songs = songs[: args.limit]
    lib_of = {s.library.library_uuid: s.library for s in songs}
    libs, paths, medoids, median_p = build_features(db, songs, args.weights, args.cache)
    index_keys = [
        SongIdentity(library=lib_of[str(a)], normalized_path=str(b)) for a, b in zip(libs, paths, strict=True)
    ]
    position = {k: i for i, k in enumerate(index_keys)}
    n = len(index_keys)
    print(f"{n:,} songs with features ({time.perf_counter() - started:.0f} s)", flush=True)

    meta: dict[Any, dict[str, Any]] = {}
    for i in range(0, n, 2000):
        meta.update(song_metadata(db, index_keys[i : i + 2000]))
    keys: dict[tuple[str, str], int] = {}
    song_rid: dict[Any, int] = {}
    rid_artist: dict[int, str] = {}
    for song in index_keys:
        m = meta.get(song, {})
        key = recording_key(str(m.get("artist", "")), str(m.get("title", "")))
        if key is None:
            continue
        rid = keys.setdefault(key, len(keys))
        song_rid[song] = rid
        rid_artist[rid] = key[0]
    artist_ids = {a: i for i, a in enumerate(sorted(set(rid_artist.values())))}
    rid_of = np.array([song_rid.get(k, -1) for k in index_keys])
    artist_of = np.array([artist_ids[rid_artist[r]] if r >= 0 else -1 for r in rid_of])

    # ---- primary: Deezer mood playlists (membership held in memory only) ----
    truth = mood_truth(args.deezer_store, keys, rid_artist)
    first_song: dict[int, int] = {}
    for i, r in enumerate(rid_of):
        if r >= 0 and r not in first_song:
            first_song[int(r)] = i
    report: dict[str, Any] = {
        "alpha": ALPHA,
        "pooling": {
            "A": "medoid patch contribution vector (min summed cosine distance), cosine similarity",
            "B": "median over audible patches of mood probability, -|difference|",
            "C": "sum over 6 moods of A cosine, equal weight (secondary only)",
        },
        "songs_with_features": n,
        "deezer": {"moods": {}},
    }
    pooled_a: list[float] = []
    pooled_b: list[float] = []
    for k, mood in enumerate(MOODS):
        seeds = [(r, first_song[r]) for r in sorted(truth.get(mood, {})) if r in first_song]
        a_hits, b_hits = [], []
        for start in range(0, len(seeds), BATCH):
            batch = seeds[start : start + BATCH]
            idx = [s for _, s in batch]
            sim_a = medoids[idx, k, :] @ medoids[:, k, :].T
            sim_b = -np.abs(median_p[idx, k][:, None] - median_p[:, k][None, :])
            for row, (rid, song_i) in enumerate(batch):
                want = truth[mood][rid]
                for sims, hits in ((sim_a[row], a_hits), (sim_b[row], b_hits)):
                    got = top_recordings(sims, rid_of, artist_of, rid, int(artist_of[song_i]))
                    hits.append(sum(1 for r in got if r in want) / len(want))
        a, b = np.array(a_hits), np.array(b_hits)
        diff = a - b
        report["deezer"]["moods"][mood] = {
            "seeds": len(seeds),
            "A_mean": float(a.mean()),
            "B_mean": float(b.mean()),
            "diff_mean": float(diff.mean()),
            "diff_median": float(np.median(diff)),
            "seeds_A_better": int((diff > 0).sum()),
            "seeds_B_better": int((diff < 0).sum()),
        }
        print(
            f"deezer {mood:10s} seeds {len(seeds):,}  A {a.mean():.4f}  B {b.mean():.4f}  diff {diff.mean():+.4f}",
            flush=True,
        )
        pooled_a += a_hits
        pooled_b += b_hits
    a, b = np.array(pooled_a), np.array(pooled_b)
    diff = a - b
    nonzero = diff[diff != 0]
    p = float(wilcoxon(nonzero, alternative="greater").pvalue)
    report["deezer"]["pooled"] = {
        "seeds": int(diff.size),
        "nonzero_pairs": int(nonzero.size),
        "A_mean": float(a.mean()),
        "B_mean": float(b.mean()),
        "diff_mean": float(diff.mean()),
        "diff_median": float(np.median(diff)),
        "wilcoxon_one_sided_greater_p": p,
        "passes_alpha_0.025": bool(p < ALPHA),
    }

    # ---- post-hoc, descriptive only (added after the primary result; not pre-registered) ----
    # D: plain sound similarity, cosine of the musicnn whole-song medoid embedding (listenbrainz_medoid_eval).
    # Chance: a random ranking finds TOP of the candidate recordings, so expected hit@100 = TOP / candidates.
    with np.load(args.sound_medoids, allow_pickle=True) as sound:  # our own cache file
        sound_pos = {(str(a), str(b)): i for i, (a, b) in enumerate(zip(sound["library"], sound["path"], strict=True))}
        sound_vec = sound["vectors"].astype(np.float32)
    sound_vec /= np.maximum(np.linalg.norm(sound_vec, axis=1, keepdims=True), 1e-12)
    order = np.array([sound_pos[(str(a), str(b))] for a, b in zip(libs, paths, strict=True)])
    sound_vec = sound_vec[order]
    candidates = len({int(r) for r in rid_of if r >= 0})
    post: dict[str, Any] = {"D_pooling": "musicnn whole-song medoid embedding, cosine", "moods": {}}
    pooled_d: list[float] = []
    for mood in MOODS:
        seeds = [(r, first_song[r]) for r in sorted(truth.get(mood, {})) if r in first_song]
        d_hits: list[float] = []
        for start in range(0, len(seeds), BATCH):
            batch = seeds[start : start + BATCH]
            sim_d = sound_vec[[s for _, s in batch]] @ sound_vec.T
            for row, (rid, song_i) in enumerate(batch):
                got = top_recordings(sim_d[row], rid_of, artist_of, rid, int(artist_of[song_i]))
                d_hits.append(sum(1 for r in got if r in truth[mood][rid]) / len(truth[mood][rid]))
        post["moods"][mood] = {"D_mean": float(np.mean(d_hits)), "A_mean": report["deezer"]["moods"][mood]["A_mean"]}
        pooled_d += d_hits
    d = np.array(pooled_d)
    post["pooled"] = {
        "D_mean": float(d.mean()),
        "A_minus_D_mean": float((a - d).mean()),
        "seeds_A_better": int((a > d).sum()),
        "seeds_D_better": int((a < d).sum()),
        "chance_hit_at_100": TOP / candidates,
        "candidate_recordings": candidates,
    }
    report["deezer"]["post_hoc_descriptive"] = post
    print(f"POST-HOC D (sound medoid) {d.mean():.4f}  A {a.mean():.4f}  chance {TOP / candidates:.4f}", flush=True)
    print(
        f"POOLED seeds {diff.size:,}  A {a.mean():.4f}  B {b.mean():.4f}  diff mean {diff.mean():+.4f} "
        f"median {np.median(diff):+.4f}  p={p:.3g}  pass={p < ALPHA}",
        flush=True,
    )
    args.out.write_text(json.dumps(report, indent=1))

    # ---- secondary: ListenBrainz co-listening, arm C ----
    lb_truth = ground_truth(args.lb_store, keys, rid_artist)
    by_id = {f"{s.library.library_uuid}/{s.normalized_path}": s for s in index_keys}
    earlier: dict[str, dict[str, Any]] = {}
    for line in args.earlier_rows.read_text().splitlines():
        entry = json.loads(line)
        if entry["backbone"] == "musicnn":
            earlier[entry["seed"]] = entry["row"]
    seeds = [
        by_id[sid] for sid in earlier if sid in by_id and by_id[sid] in song_rid and song_rid[by_id[sid]] in lb_truth
    ]
    c_hits: list[float] = []
    for start in range(0, len(seeds), BATCH):
        batch = seeds[start : start + BATCH]
        idx = [position[s] for s in batch]
        sims = sum(medoids[idx, k, :] @ medoids[:, k, :].T for k in range(len(MOODS)))
        for row, song in enumerate(batch):
            rid = song_rid[song]
            got = top_recordings(sims[row], rid_of, artist_of, rid, int(artist_of[position[song]]))
            c_hits.append(score(got, lb_truth[rid], TOP)["hit"])
    base = json.loads(args.medoid_json.read_text())["backbones"]["musicnn"]["hit_other_artists@100"]
    report["listenbrainz"] = {
        "metric": "hit_other_artists@100",
        "seeds_scored_C": len(c_hits),
        "C_mean": float(np.nanmean(c_hits)),
        "baseline_seeds": json.loads(args.medoid_json.read_text())["backbones"]["musicnn"]["seeds"],
        "musicnn_medoid_mean": base["medoid_mean"],
        "musicnn_whole_mean": base["whole_mean"],
        "musicnn_sections_mean": base["sections_mean"],
    }
    print(
        f"LB C {np.nanmean(c_hits):.4f} (seeds {len(c_hits):,}); medoid {base['medoid_mean']:.4f} "
        f"whole {base['whole_mean']:.4f} sections {base['sections_mean']:.4f}",
        flush=True,
    )
    report["run_seconds"] = time.perf_counter() - started
    args.out.write_text(json.dumps(report, indent=1))
    print(f"wrote {args.out} ({report['run_seconds']:.0f} s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
