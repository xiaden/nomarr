"""Do a song's raw section mood scores add anything to its whole-song mood, for how people file songs by mood?

deezer_mood_fit.py is invalid for this question: its segmented reading was the share, cut at the
unvalidated 0.75 cut-off. Only continuous values are used here: no shares, tiers or cut-offs.

Labels (Deezer mood playlists, kept only as counts about the library): per mood, positives are
library recordings in at least ``MIN_PLAYLISTS`` of that mood's playlists; negatives are recordings
in at least ``MIN_PLAYLISTS`` playlists of other moods and none of this mood's.

Features, per song and mood, from the mood index (calibrated per-patch scores; sections are the
musicnn sections, each scored by the trimmed mean of its audible patches):
- A: the whole-song score (trimmed mean of all audible patches);
- B: A plus the section-score distribution: duration-weighted mean, max, min, weighted standard
  deviation, and weighted 25th/50th/75th percentiles.

PRIMARY measure, fixed 2026-12-03 before any of these features was compared with the labels: per
mood, AUC(B) - AUC(A) on held-out songs (5-fold cross-validation, L2 logistic regression on
standardised features, out-of-fold predictions), with a 95% bootstrap interval over songs (2,000
resamples). Six moods; a gain is read as real when its interval excludes 0. Descriptive: a model
on the section features alone, and the same at 10 playlists.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any

import numpy as np
from scipy.optimize import minimize

sys.path.insert(0, str(Path(__file__).resolve().parent))
from deezer_mood_fit import auc
from playlist_cooccurrence_eval import recording_key

MIN_PLAYLISTS = 3
FOLDS = 5
BOOTSTRAP = 2000
L2 = 1.0
SECTION_FEATURES = ("mean", "max", "min", "std", "q25", "q50", "q75")


def weighted_quantile(values: np.ndarray, weights: np.ndarray, q: float) -> float:
    order = np.argsort(values)
    cum = np.cumsum(weights[order])
    return float(values[order][np.searchsorted(cum, q * cum[-1])])


def section_features(scores: np.ndarray, weights: np.ndarray) -> list[float]:
    w = weights / weights.sum()
    mean = float(w @ scores)
    return [
        mean,
        float(scores.max()),
        float(scores.min()),
        float(np.sqrt(w @ (scores - mean) ** 2)),
        weighted_quantile(scores, w, 0.25),
        weighted_quantile(scores, w, 0.5),
        weighted_quantile(scores, w, 0.75),
    ]


def fit_logistic(x: np.ndarray, y: np.ndarray, l2: float = L2) -> np.ndarray:
    """L2-regularised logistic regression; returns [bias, *weights]."""
    xb = np.hstack([np.ones((x.shape[0], 1)), x])

    def loss(beta: np.ndarray) -> tuple[float, np.ndarray]:
        z = xb @ beta
        p = 1 / (1 + np.exp(-z))
        nll = float(np.sum(np.logaddexp(0, z) - y * z)) + 0.5 * l2 * float(beta[1:] @ beta[1:])
        grad = xb.T @ (p - y)
        grad[1:] += l2 * beta[1:]
        return nll, grad

    return minimize(loss, np.zeros(xb.shape[1]), jac=True, method="L-BFGS-B").x


def out_of_fold(x: np.ndarray, y: np.ndarray, folds: np.ndarray) -> np.ndarray:
    """Held-out predictions: each fold scored by a model fitted on the others (features standardised there)."""
    pred = np.empty(y.size)
    for f in range(FOLDS):
        train, test = folds != f, folds == f
        mu, sd = x[train].mean(axis=0), x[train].std(axis=0) + 1e-9
        beta = fit_logistic((x[train] - mu) / sd, y[train].astype(float))
        pred[test] = np.hstack([np.ones((test.sum(), 1)), (x[test] - mu) / sd]) @ beta
    return pred


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--counts", type=Path, required=True)
    parser.add_argument("--recordings-of", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    from nomarr.components.ml.segmentation.ml_mood_index_comp import MOOD_DIMS, PLAYLIST_MOODS, mood_index_file

    with np.load(mood_index_file(Path("/app/config/cache"), 0.55), allow_pickle=True) as data:
        paths = [str(p) for p in data["song_path"]]
        whole = data["whole"].astype(np.float64)
        offsets = np.concatenate([[0], np.cumsum(data["counts"])]).astype(np.int64)
        sec_scores = data["section_scores"].astype(np.float64)
        sec_weights = data["section_weights"].astype(np.float64)

    path_key: dict[str, tuple[str, str]] = {}
    for line in args.recordings_of.read_text(encoding="utf-8").splitlines():
        parts = line.split("\t")
        if len(parts) == 3 and (key := recording_key(parts[1], parts[2])) is not None:
            path_key[parts[0]] = key
    rows: dict[tuple[str, str], int] = {}
    for i, p in enumerate(paths):
        key = path_key.get(p)
        if key is not None and key not in rows:
            rows[key] = i

    db = sqlite3.connect(f"file:{args.counts}?mode=ro", uri=True)
    counts: dict[str, dict[tuple[str, str], int]] = {m: {} for m in PLAYLIST_MOODS}
    for mood, artist, title, n in db.execute(
        """SELECT t.mood, s.key_artist, s.key_title, SUM(s.playlists) FROM song_counts s
           JOIN terms t ON t.term = s.term GROUP BY t.mood, s.key_artist, s.key_title"""
    ):
        if mood in counts:
            counts[mood][(artist, title)] = int(n)

    rng = np.random.default_rng(20261203)
    report: dict[str, Any] = {"features": ["whole", *SECTION_FEATURES], "moods": {}}
    for threshold in (MIN_PLAYLISTS, 10):
        print(
            f"\npositives: >= {threshold} of the mood's playlists; negatives: >= {threshold} of other moods', none of this"
        )
        for mood in PLAYLIST_MOODS:
            d = MOOD_DIMS.index(mood)
            pos = [k for k, n in counts[mood].items() if n >= threshold and k in rows]
            neg = [
                k for k in {k for m, c in counts.items() if m != mood for k in c}
                if k in rows and k not in counts[mood]
                and max(counts[m].get(k, 0) for m in PLAYLIST_MOODS if m != mood) >= threshold
            ]  # fmt: skip
            idx = np.array([rows[k] for k in pos + neg])
            y = np.array([True] * len(pos) + [False] * len(neg))
            sec = np.array(
                [
                    section_features(
                        sec_scores[offsets[i] : offsets[i + 1], d], sec_weights[offsets[i] : offsets[i + 1]]
                    )
                    for i in idx
                ]
            )
            feats = {"A": whole[idx, d][:, None], "B": np.hstack([whole[idx, d][:, None], sec]), "S": sec}
            folds = rng.permutation(np.arange(idx.size) % FOLDS)
            preds = {name: out_of_fold(x, y, folds) for name, x in feats.items()}
            aucs = {name: auc(p, y) for name, p in preds.items()}
            diffs = []
            for _ in range(BOOTSTRAP):
                b = rng.integers(0, idx.size, idx.size)
                if y[b].all() or not y[b].any():
                    continue
                diffs.append(auc(preds["B"][b], y[b]) - auc(preds["A"][b], y[b]))
            lo, hi = np.percentile(diffs, [2.5, 97.5])
            entry = {
                "positives": len(pos), "negatives": len(neg), "auc": aucs,
                "gain_B_minus_A": aucs["B"] - aucs["A"], "ci95": [float(lo), float(hi)],
            }  # fmt: skip
            report["moods"].setdefault(mood, {})[f">={threshold}"] = entry
            mark = "*" if threshold == MIN_PLAYLISTS else " "
            print(
                f" {mark}{mood:10s} pos {len(pos):5,} neg {len(neg):5,}  AUC whole {aucs['A']:.3f}  "
                f"whole+sections {aucs['B']:.3f}  sections only {aucs['S']:.3f}  "
                f"gain {entry['gain_B_minus_A']:+.3f} [{lo:+.3f}, {hi:+.3f}]",
                flush=True,
            )
    args.out.write_text(json.dumps(report, indent=1))
    print(f"\nwrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
