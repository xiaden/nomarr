"""Does mood read by section (share) or over the whole song better match how people file songs by mood?

INVALID as a test of segmentation: the segmented reading here is the share, which cuts section scores at the
unvalidated 0.75 "regular" cut-off (57% of songs tie at share 0 on aggressive), so the result (whole beat
share on all six moods) tests the share tag, not segmenting. Kept only as a record; the segmentation question
is deezer_mood_sections.py (raw section scores).

Mood ground truth from Deezer playlists made for a mood, kept only as counts about the library
(deezer_mood_counts.py: 18,948 playlists, plain and genre-paired terms).

PRIMARY measure, fixed 2026-12-03 before any song's mood score was compared with these counts:
per mood, positives are library recordings in at least ``MIN_PLAYLISTS`` of that mood's
playlists; negatives are library recordings in at least ``MIN_PLAYLISTS`` playlists of other
moods and in none of this mood's (so both sides are songs people put in playlists). Each reading
ranks songs by its score for the mood: the whole-song score (``whole``, as the mood tags read
it) and the share (``share``, as the ``nom:share-*`` tags read it). The primary number is the
ROC AUC of each, and AUC(share) - AUC(whole) with a 95% bootstrap interval (2,000 resamples of
songs), per mood. Six moods are tested; a difference is read as real when its interval excludes
0. Descriptive: the same at 10 playlists, and the strongest section's score (max over sections).
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from playlist_cooccurrence_eval import recording_key

MIN_PLAYLISTS = 3
BOOTSTRAP = 2000


def auc(scores: np.ndarray, positive: np.ndarray) -> float:
    """ROC AUC: the chance a random positive outscores a random negative (ties count half)."""
    order = np.argsort(scores, kind="mergesort")
    ranks = np.empty(scores.size)
    sorted_scores = scores[order]
    # average ranks over ties
    _, first, counts = np.unique(sorted_scores, return_index=True, return_counts=True)
    avg = first + (counts - 1) / 2.0
    ranks[order] = np.repeat(avg, counts) + 1
    n_pos, n_neg = int(positive.sum()), int((~positive).sum())
    return float((ranks[positive].sum() - n_pos * (n_pos + 1) / 2) / (n_pos * n_neg))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--counts", type=Path, required=True, help="deezer_counts.sqlite")
    parser.add_argument("--recordings-of", type=Path, required=True, help="path<TAB>artist<TAB>title per song")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    from nomarr.components.ml.segmentation.ml_mood_index_comp import MOOD_DIMS, PLAYLIST_MOODS, mood_index_file

    cache = Path("/app/config/cache")
    with np.load(mood_index_file(cache, 0.55), allow_pickle=True) as data:
        paths = [str(p) for p in data["song_path"]]
        whole = data["whole"].astype(np.float64)
        share = data["share"].astype(np.float64)
        offsets = np.concatenate([[0], np.cumsum(data["counts"])]).astype(np.int64)
        sections = data["section_scores"].astype(np.float64)
    strongest = np.maximum.reduceat(sections, offsets[:-1], axis=0)

    path_key: dict[str, tuple[str, str]] = {}
    for line in args.recordings_of.read_text(encoding="utf-8").splitlines():
        parts = line.split("\t")
        if len(parts) == 3 and (key := recording_key(parts[1], parts[2])) is not None:
            path_key[parts[0]] = key
    # one row per recording: the first indexed song with that key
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
    report: dict[str, Any] = {"min_playlists": MIN_PLAYLISTS, "moods": {}}
    print(f"recordings with mood scores and a key: {len(rows):,}")
    for threshold in (MIN_PLAYLISTS, 10):
        print(
            f"\npositives: in >= {threshold} of the mood's playlists; negatives: >= {threshold} of other moods', none of this"
        )
        for mood in PLAYLIST_MOODS:
            d = MOOD_DIMS.index(mood)
            other = {k for m, c in counts.items() if m != mood for k, n in c.items()}
            pos = [k for k, n in counts[mood].items() if n >= threshold and k in rows]
            neg = [
                k for k in other
                if k in rows and k not in counts[mood]
                and max(counts[m].get(k, 0) for m in PLAYLIST_MOODS if m != mood) >= threshold
            ]  # fmt: skip
            idx = np.array([rows[k] for k in pos + neg])
            label = np.array([True] * len(pos) + [False] * len(neg))
            readings = {"whole": whole[idx, d], "share": share[idx, d], "strongest": strongest[idx, d]}
            aucs = {name: auc(v, label) for name, v in readings.items()}
            diffs = []
            for _ in range(BOOTSTRAP):
                b = rng.integers(0, idx.size, idx.size)
                if label[b].all() or not label[b].any():
                    continue
                diffs.append(auc(readings["share"][b], label[b]) - auc(readings["whole"][b], label[b]))
            lo, hi = np.percentile(diffs, [2.5, 97.5])
            entry = {
                "positives": len(pos), "negatives": len(neg), "auc": aucs,
                "share_minus_whole": aucs["share"] - aucs["whole"], "ci95": [float(lo), float(hi)],
            }  # fmt: skip
            report["moods"].setdefault(mood, {})[f">={threshold}"] = entry
            mark = "*" if threshold == MIN_PLAYLISTS else " "
            print(
                f" {mark}{mood:10s} pos {len(pos):5,} neg {len(neg):5,}  AUC whole {aucs['whole']:.3f}  "
                f"share {aucs['share']:.3f}  strongest {aucs['strongest']:.3f}  "
                f"share-whole {entry['share_minus_whole']:+.3f} [{lo:+.3f}, {hi:+.3f}]",
                flush=True,
            )
    args.out.write_text(json.dumps(report, indent=1))
    print(f"\nwrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
