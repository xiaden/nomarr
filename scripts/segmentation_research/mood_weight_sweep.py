"""Where does each mood's weight against sound peak, judged by what ListenBrainz listeners play together?

The combined sound-and-mood section scores need a weighting, and the right ratio is unknown. Matching against
ListenBrainz should peak at a certain weight; this looks for the peak per seed song, or shows that there is
none.

For every seed with ListenBrainz ground truth (listenbrainz_full_eval: at least 3 co-listened
library recordings by other artists) on musicnn, whose sections carry the mood heads' scores:
1. its 1,000 nearest songs by section sound (two-way best match), the seed's artist left out
   (ListenBrainz's own lists leave it out);
2. sound cost E: section transport of (1 - cos) / s_sound, computed once;
3. per mood, mood cost M: the 1-D transport of the section mood scores / s_mood, computed once
   (the "separate" form: cheap to sweep; the combined form is checked on a sample afterwards);
4. for each weight w on a grid, rank by E + w * M and score the ranking by average precision
   of the seed's co-listened songs among the candidates (rank-based, so each seed's curve has a
   shape rather than steps), and by hit@100.

Seeds are split in two by a hash of their path: the "tune" half finds each mood's peak, the
"test" half checks it. Reported per mood: the mean curve on each half, the weight where it peaks,
the gain at the peak over w = 0 (sound alone), the spread of per-seed peaks, and the share of
seeds whose curve is flat. Per-seed curves are saved for inspection.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from listenbrainz_full_eval import ground_truth
from mood_transport_value import transport_cost, wasserstein_1d
from playlist_cooccurrence_eval import recording_key

CANDIDATES = 1000
BATCH = 64
WEIGHTS = np.concatenate([[0.0], np.geomspace(0.02, 50, 40)])  # mood weight relative to sound
MIN_TRUTH_IN_CANDIDATES = 1


def average_precision(order: np.ndarray, relevant: np.ndarray) -> float:
    """Average precision of the relevant candidates in ``order`` (indices into the candidate list)."""
    hits = relevant[order]
    if not hits.any():
        return 0.0
    ranks = np.flatnonzero(hits) + 1
    return float(np.mean(np.arange(1, ranks.size + 1) / ranks))


def half(song: Any) -> str:
    digest = hashlib.sha256(f"{song.library.library_uuid}/{song.normalized_path}".encode()).digest()
    return "tune" if digest[0] % 2 == 0 else "test"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--store", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True, help="summary JSON; per-seed curves go next to it (.npz)")
    parser.add_argument("--limit", type=int, default=0)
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
    truth = ground_truth(args.store, keys, rid_artist)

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
    moods = [MOOD_DIMS.index(m) for m in PLAYLIST_MOODS]

    seeds = []
    taken: set[int] = set()
    for song in songs:
        rid = song_rid.get(song)
        i = position.get(song)
        if rid is None or i is None or i not in to_mood or rid in taken or len(truth.get(rid, ())) < 3:
            continue
        taken.add(rid)
        seeds.append(i)
    if args.limit:
        seeds = seeds[: args.limit]
    print(f"seeds: {len(seeds):,} on musicnn with ListenBrainz truth and aligned mood sections", flush=True)

    ap = np.full((len(seeds), len(moods), WEIGHTS.size), np.nan, dtype=np.float32)
    hit = np.full((len(seeds), len(moods), WEIGHTS.size), np.nan, dtype=np.float32)
    halves = np.array([half(index_keys[i]) for i in seeds])
    started = time.perf_counter()
    for start in range(0, len(seeds), BATCH):
        batch = seeds[start : start + BATCH]
        sections = [
            SongSections(
                vectors[int(index.offsets[i]) : int(index.offsets[i + 1])].astype(np.float32),
                index.weights[int(index.offsets[i]) : int(index.offsets[i + 1])].astype(np.float32),
            )
            for i in batch
        ]
        near_all = index.scores_many(sections)
        for b, seed in enumerate(batch):
            row = start + b
            seed_rid = song_rid[index_keys[seed]]
            artist = rid_artist[seed_rid]
            cands = []
            for c in np.argsort(-near_all[b]):
                rid = song_rid.get(index_keys[c])
                if c == seed or c not in to_mood or rid is None or rid == seed_rid or rid_artist[rid] == artist:
                    continue
                cands.append(int(c))
                if len(cands) == CANDIDATES:
                    break
            cands_arr = np.array(cands)
            relevant = np.array([song_rid[index_keys[c]] in truth[seed_rid] for c in cands])
            if relevant.sum() < MIN_TRUTH_IN_CANDIDATES:
                continue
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
            seed_sec = sections[b]
            slo = int(m_offsets[to_mood[seed]])
            sm = m_sections[slo : slo + seed_sec.vectors.shape[0]]
            a = seed_sec.weights.astype(np.float64)
            sound = (1.0 - np.einsum("kd,nmd->nkm", seed_sec.vectors, cv).astype(np.float64)) / s_sound
            e_cost = transport_cost(sound, a, cw)
            for j, d in enumerate(moods):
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
                    order = np.argsort(e_cost + w * m_cost, kind="stable")
                    ap[row, j, w_i] = average_precision(order, relevant)
                    hit[row, j, w_i] = relevant[order[:100]].mean()
        done = min(start + BATCH, len(seeds))
        if done % 512 < BATCH:
            print(f"  {done:,}/{len(seeds):,} seeds, {time.perf_counter() - started:.0f} s", flush=True)

    curves_path = args.out.with_suffix(".curves.npz")
    np.savez(curves_path, weights=WEIGHTS, ap=ap, hit=hit, halves=halves, moods=np.array(PLAYLIST_MOODS))
    summary: dict[str, Any] = {"seeds": int(np.isfinite(ap[:, 0, 0]).sum()), "weights": WEIGHTS.tolist(), "moods": {}}
    print("\nper mood: peak weight on the tune half, its gain over sound alone (w=0) on tune and test,")
    print("per-seed peak quartiles (tune), and the share of seeds with a flat curve:")
    for j, mood in enumerate(PLAYLIST_MOODS):
        out: dict[str, Any] = {}
        for name in ("tune", "test"):
            rows = ap[(halves == name) & np.isfinite(ap[:, j, 0]), j, :]
            out[f"{name}_mean_ap"] = rows.mean(axis=0).tolist()
            out[f"{name}_se_ap"] = (rows.std(axis=0) / np.sqrt(max(len(rows), 1))).tolist()
            out[f"{name}_mean_hit100"] = np.nanmean(hit[(halves == name), j, :], axis=0).tolist()
        tune_curve = np.array(out["tune_mean_ap"])
        peak = int(np.argmax(tune_curve))
        test_curve = np.array(out["test_mean_ap"])
        tune_rows = ap[(halves == "tune") & np.isfinite(ap[:, j, 0]), j, :]
        flat = np.isclose(tune_rows.max(axis=1), tune_rows.min(axis=1))
        per_seed_peak = WEIGHTS[np.argmax(tune_rows[~flat], axis=1)] if (~flat).any() else np.array([np.nan])
        out.update(
            peak_weight=float(WEIGHTS[peak]),
            gain_tune=float(tune_curve[peak] - tune_curve[0]),
            gain_test=float(test_curve[peak] - test_curve[0]),
            test_best_weight=float(WEIGHTS[int(np.argmax(test_curve))]),
            per_seed_peak_quartiles=np.percentile(per_seed_peak, [25, 50, 75]).tolist(),
            flat_share=float(flat.mean()),
        )
        summary["moods"][mood] = out
        q = out["per_seed_peak_quartiles"]
        print(
            f"  {mood:10s} peak w {out['peak_weight']:6.3f} (test's own best {out['test_best_weight']:6.3f})  "
            f"AP gain tune {out['gain_tune']:+.4f} test {out['gain_test']:+.4f} (AP at w=0 {tune_curve[0]:.4f})  "
            f"per-seed peaks {q[0]:.2f}/{q[1]:.2f}/{q[2]:.2f}  flat {out['flat_share']:.0%}"
        )
    args.out.write_text(json.dumps(summary, indent=1))
    print(f"\nwrote {args.out} and {curves_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
