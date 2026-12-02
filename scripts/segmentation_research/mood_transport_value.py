"""Does reading mood section by section change song similarity enough to justify storing it?

Asks whether mood changes the section transport score enough to justify precomputing a joint sound-and-mood
transport per song pair. The design: section transport (earth mover's) over a combined cost, sound distance
plus mood difference, each scaled by its spread over the library and weighted equally.

For random seeds on musicnn (whose sections carry the mood heads' scores), each seed's 1,000
nearest songs by section sound (two-way best match) are ranked four ways per mood:

- E: sound alone, section transport, cost (1 - cos) / s_sound;
- A: E + whole-song mood difference / s_whole           (no section mood, cheap);
- B: E + 1-D transport of the section mood scores / s_mood (separate, cheap, no coupling);
- C: one transport over (1 - cos) / s_sound + |mood difference| / s_mood (joint, expensive).

Reported: how many of C's top 100 are also in A's, B's and E's top 100, and the rank
correlation of C with A and B. If C's lists are nearly A's, section mood adds little.

Result, 200 seeds (2026-12-02, <data>/nomarr-research/eval/mood_transport_value.json):
C shares 69-81% of its top 100 with A (rho 0.93-0.96) but 90-95% with B (rho 0.99+);
any mood term moves 28-50% of the top 100 away from sound alone. So section mood changes
the lists well beyond whole-song mood, while coupling it to the sound pairing (C over B)
changes them by 5-10%.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

import numpy as np

TOP = 100
CANDIDATES = 1000
EPSILON = 0.02
ITERATIONS = 300


def _logsumexp(values: np.ndarray, axis: int) -> np.ndarray:
    top = np.max(values, axis=axis, keepdims=True)
    top = np.where(np.isfinite(top), top, 0.0)
    return np.squeeze(top, axis=axis) + np.log(np.sum(np.exp(values - top), axis=axis))


def transport_cost(cost: np.ndarray, a: np.ndarray, b: np.ndarray, epsilon: float = EPSILON) -> np.ndarray:
    """Entropic transport cost ``[N]`` for costs ``[N, k, M]``, seed weights ``a [k]``, ``b [N, M]`` (0 = padding)."""
    scale = max(float(np.median(cost[np.isfinite(cost)])), 1e-9)  # keep epsilon relative to the costs
    c = cost / scale
    log_a = np.log(np.maximum(a, 1e-300))[None, :]
    log_b = np.where(b > 0, np.log(np.maximum(b, 1e-300)), -np.inf)
    f = np.zeros(c.shape[:2])
    g = np.where(b > 0, 0.0, -np.inf)
    for _ in range(ITERATIONS):
        f = epsilon * log_a - epsilon * _logsumexp((g[:, None, :] - c) / epsilon, axis=2)
        g_new = epsilon * log_b - epsilon * _logsumexp((f[:, :, None] - c) / epsilon, axis=1)
        g_new = np.where(b > 0, g_new, -np.inf)
        done = np.max(np.abs(np.where(b > 0, g_new - g, 0.0)), initial=0.0) < 1e-4
        g = g_new
        if done:
            break
    plan = np.exp((f[:, :, None] + g[:, None, :] - c) / epsilon)
    plan /= np.maximum(plan.sum(axis=(1, 2), keepdims=True), 1e-300)
    return np.sum(plan * cost, axis=(1, 2))


def wasserstein_1d(x: np.ndarray, wx: np.ndarray, y: np.ndarray, wy: np.ndarray) -> float:
    """Exact 1-D earth mover's distance between two weighted point sets."""
    values = np.concatenate([x, y])
    order = np.argsort(values)
    signed = np.concatenate([wx, -wy])[order]
    cdf_gap = np.cumsum(signed)[:-1]
    return float(np.sum(np.abs(cdf_gap) * np.diff(values[order])))


def footrule(rank_x: np.ndarray, rank_y: np.ndarray, k: int) -> float:
    """Total rank change between two rankings' top ``k``, 0 (same order) to 1 (disjoint).

    Every song in either top ``k`` counts; a song beyond position ``k`` in a ranking counts
    as position ``k`` there (Fagin et al.'s footrule for top-k lists, normalised by its maximum,
    ``k * (k + 1)``).
    """
    songs = np.flatnonzero((rank_x < k) | (rank_y < k))
    gap = np.abs(np.minimum(rank_x[songs], k) - np.minimum(rank_y[songs], k))
    return float(gap.sum() / (k * (k + 1)))


def rank_biased_overlap(order_x: np.ndarray, order_y: np.ndarray, k: int, p: float = 0.9) -> float:
    """Rank-biased overlap of the first ``k`` (Webber et al. 2010): top-weighted agreement, 1 = same."""
    seen_x: set[int] = set()
    seen_y: set[int] = set()
    total = 0.0
    for depth in range(1, k + 1):
        seen_x.add(int(order_x[depth - 1]))
        seen_y.add(int(order_y[depth - 1]))
        total += p ** (depth - 1) * len(seen_x & seen_y) / depth
    return float((1 - p) * total / (1 - p**k))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seeds", type=int, default=100)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--rng", type=int, default=20261202)
    args = parser.parse_args()

    from scipy.stats import spearmanr

    from nomarr.components.ml.segmentation.ml_mood_index_comp import MOOD_DIMS, PLAYLIST_MOODS, mood_index_file
    from nomarr.components.ml.segmentation.ml_section_index_comp import index_file, load_section_index
    from nomarr.components.ml.segmentation.ml_section_similarity_comp import SongSections

    cache = Path("/app/config/cache")
    threshold = 0.55
    _info, keys, index = load_section_index(index_file(cache, "musicnn", threshold))
    with np.load(mood_index_file(cache, threshold), allow_pickle=True) as data:
        mood_keys = [f"{p}" for p in data["song_path"]]
        m_offsets = np.concatenate([[0], np.cumsum(data["counts"])]).astype(np.int64)
        m_sections = data["section_scores"].astype(np.float32)
        m_whole = data["whole"].astype(np.float32)
    mood_pos = {p: i for i, p in enumerate(mood_keys)}
    s_counts = np.diff(index.offsets)

    # songs whose sound sections and mood sections are the same cuts
    aligned = np.array(
        [
            i
            for i, k in enumerate(keys)
            if (j := mood_pos.get(k.normalized_path)) is not None and m_offsets[j + 1] - m_offsets[j] == s_counts[i]
        ]
    )
    to_mood = {i: mood_pos[keys[i].normalized_path] for i in aligned}
    print(f"songs with aligned sound and mood sections: {aligned.size:,} of {len(keys):,}", flush=True)

    rng = np.random.default_rng(args.rng)
    vectors = index.vectors
    # library spreads: sound cost over random section pairs; mood differences per dimension
    a_idx, b_idx = rng.integers(0, vectors.shape[0], 20000), rng.integers(0, vectors.shape[0], 20000)
    s_sound = float(np.std(1.0 - np.sum(vectors[a_idx].astype(np.float32) * vectors[b_idx].astype(np.float32), axis=1)))
    ma, mb = rng.integers(0, m_sections.shape[0], 20000), rng.integers(0, m_sections.shape[0], 20000)
    s_mood = np.std(np.abs(m_sections[ma] - m_sections[mb]), axis=0)
    wa, wb = rng.integers(0, m_whole.shape[0], 20000), rng.integers(0, m_whole.shape[0], 20000)
    s_whole = np.std(np.abs(m_whole[wa] - m_whole[wb]), axis=0)
    print(
        f"spreads: sound {s_sound:.4f}; mood sections {dict(zip(MOOD_DIMS, s_mood.round(4), strict=False))}", flush=True
    )

    seeds = random.Random(args.rng).sample(list(aligned), args.seeds)
    moods = [MOOD_DIMS.index(m) for m in PLAYLIST_MOODS]
    results: dict[str, list[dict[str, float]]] = {MOOD_DIMS[d]: [] for d in moods}
    for n, seed in enumerate(seeds, start=1):
        lo, hi = int(index.offsets[seed]), int(index.offsets[seed + 1])
        seed_sec = SongSections(vectors[lo:hi].astype(np.float32), index.weights[lo:hi].astype(np.float32))
        near = np.argsort(-index.scores(seed_sec))
        cands = np.array([c for c in near[: CANDIDATES * 2] if c in to_mood and c != seed][:CANDIDATES])
        width = int(s_counts[cands].max())
        cv = np.zeros((cands.size, width, vectors.shape[1]), dtype=np.float32)
        cw = np.zeros((cands.size, width))
        cm = np.zeros((cands.size, width, len(MOOD_DIMS)), dtype=np.float32)
        for r, c in enumerate(cands):
            clo, chi = int(index.offsets[c]), int(index.offsets[c + 1])
            mlo = int(m_offsets[to_mood[c]])
            cv[r, : chi - clo] = vectors[clo:chi]
            cw[r, : chi - clo] = index.weights[clo:chi]
            cm[r, : chi - clo] = m_sections[mlo : mlo + chi - clo]
        sm = m_sections[int(m_offsets[to_mood[seed]]) : int(m_offsets[to_mood[seed]]) + hi - lo]
        a = seed_sec.weights.astype(np.float64)
        sound = (1.0 - np.einsum("kd,nmd->nkm", seed_sec.vectors, cv).astype(np.float64)) / s_sound
        e_cost = transport_cost(sound, a, cw)
        for d in moods:
            mood_cost = np.abs(sm[None, :, d, None] - cm[:, None, :, d]).astype(np.float64) / s_mood[d]
            c_cost = transport_cost(sound + mood_cost, a, cw)
            whole_gap = np.abs(m_whole[to_mood[seed], d] - m_whole[[to_mood[c] for c in cands], d]) / s_whole[d]
            a_cost = e_cost + whole_gap
            b_cost = (
                e_cost
                + np.array(
                    [
                        wasserstein_1d(sm[:, d], a, cm[r, : int(s_counts[c]), d], cw[r, : int(s_counts[c])])
                        for r, c in enumerate(cands)
                    ]
                )
                / s_mood[d]
            )
            top = lambda costs: set(np.argsort(costs)[:TOP].tolist())  # noqa: E731
            tc = top(c_cost)
            order_c, order_b = np.argsort(c_cost), np.argsort(b_cost)
            rank_b = np.empty(order_b.size, dtype=np.int64)
            rank_b[order_b] = np.arange(order_b.size)
            c_top = order_c[:TOP]
            shift = np.abs(rank_b[c_top] - np.arange(TOP))  # where C's top 100 sit in B's ranking
            outside = rank_b[c_top][rank_b[c_top] >= TOP]  # C's top-100 songs B ranks below 100
            order_a = np.argsort(a_cost)
            rank_a = np.empty(order_a.size, dtype=np.int64)
            rank_a[order_a] = np.arange(order_a.size)
            rank_c = np.empty(order_c.size, dtype=np.int64)
            rank_c[order_c] = np.arange(order_c.size)
            results[MOOD_DIMS[d]].append(
                {
                    "CB_footrule": footrule(rank_c, rank_b, TOP),
                    "CA_footrule": footrule(rank_c, rank_a, TOP),
                    "CB_rbo": rank_biased_overlap(order_c, order_b, TOP),
                    "CA_rbo": rank_biased_overlap(order_c, order_a, TOP),
                    "CB_top10": len(set(order_c[:10]) & set(order_b[:10])) / 10,
                    "CB_top25": len(set(order_c[:25]) & set(order_b[:25])) / 25,
                    "CB_rho_top100": float(spearmanr(c_cost[c_top], b_cost[c_top]).statistic),
                    "CB_median_shift": float(np.median(shift)),
                    "CB_p90_shift": float(np.percentile(shift, 90)),
                    "CB_outside_median_rank": float(np.median(outside)) + 1 if outside.size else float("nan"),
                    "CB_outside_max_rank": float(outside.max()) + 1 if outside.size else float("nan"),
                    "C_in_A": len(tc & top(a_cost)) / TOP,
                    "C_in_B": len(tc & top(b_cost)) / TOP,
                    "C_in_E": len(tc & top(e_cost)) / TOP,
                    "A_in_E": len(top(a_cost) & top(e_cost)) / TOP,
                    "rho_CA": float(spearmanr(c_cost, a_cost).statistic),
                    "rho_CB": float(spearmanr(c_cost, b_cost).statistic),
                }
            )
        if n % 10 == 0:
            print(f"  {n}/{len(seeds)} seeds", flush=True)

    summary = {
        mood: {k: float(np.nanmean([r[k] for r in rows])) for k in rows[0]} for mood, rows in results.items() if rows
    }
    print("\nper mood, mean over seeds (top-100 overlaps as fractions; rho = Spearman over the 1,000):")
    for mood, s in summary.items():
        print(
            f"  {mood:10s} C∩A {s['C_in_A']:.2f}  C∩B {s['C_in_B']:.2f}  C∩E {s['C_in_E']:.2f}  A∩E {s['A_in_E']:.2f}"
            f"  rho(C,A) {s['rho_CA']:.3f}  rho(C,B) {s['rho_CB']:.3f}"
        )
    print("\nTotal change of the top 100 (footrule: 0 same order, 1 disjoint; RBO p=0.9: 1 same, top-weighted):")
    for mood, s in summary.items():
        print(
            f"  {mood:10s} C vs B: footrule {s['CB_footrule']:.3f}  RBO {s['CB_rbo']:.3f}   "
            f"C vs A: footrule {s['CA_footrule']:.3f}  RBO {s['CA_rbo']:.3f}"
        )
    print("\nC vs B at the top (mean over seeds): overlap of the first 10 and 25, rank correlation inside C's")
    print("top 100, how far C's top 100 sit in B's ranking (median, 90th percentile), and B's rank of the")
    print("C top-100 songs B leaves out of its own top 100 (median, max):")
    for mood, s in summary.items():
        print(
            f"  {mood:10s} top10 {s['CB_top10']:.2f}  top25 {s['CB_top25']:.2f}  rho@100 {s['CB_rho_top100']:.3f}"
            f"  shift med {s['CB_median_shift']:.1f} p90 {s['CB_p90_shift']:.1f}"
            f"  left-out rank med {s['CB_outside_median_rank']:.0f} max {s['CB_outside_max_rank']:.0f}"
        )
    args.out.write_text(json.dumps({"seeds": len(seeds), "summary": summary}, indent=1))
    print(f"\nwrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
