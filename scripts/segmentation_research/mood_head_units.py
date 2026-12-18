"""How many independent "reasons" does each musicnn mood head have? (descriptive measurement)

Finds which directions of the embedding activate a mood score, and with what magnitudes; the classifier has
only a single hidden layer, so this can be solved. It comes before any subspace similarity.

Each musicnn mood head is 200 -> dense 100 + ReLU -> dense 2 -> softmax (weights read from the
bundled ONNX files into mood_head_weights.npz). So a patch's mood logit (mood minus not-mood) is
exactly ``sum_i h_i * v_i + b``, where ``h = relu(e W1 + b1)`` and ``v = W2[:, mood] - W2[:, not]``.
The 100 per-unit terms ``c_i = h_i * v_i`` are the patch's "reasons" for the score. Nothing is
trained, averaged or thresholded: this reads the heads as they are.

Measured over every audible patch (silence_mask, as for sections) of every processed song's
stored musicnn stream, per head:
- sanity: recomputed head probabilities against the stored per-patch output streams (which class
  index is the mood, and that the stored stream really is these weights on this embedding);
- dead units (never active), each unit's activation rate and share of the logit's variance;
- principal components of the contribution vectors c: how many explain 90% / 95% of their variance.

No primary measure: this decides whether a contribution-subspace similarity is worth building.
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

MOODS = ("happy", "sad", "aggressive", "relaxed", "party", "danceable")
SANITY_SONGS = 200


def head_weights(path: Path) -> dict[str, dict[str, np.ndarray]]:
    with np.load(path) as data:
        return {
            m: {
                "W1": data[f"{m}:dense/kernel"].astype(np.float64),
                "b1": data[f"{m}:dense/bias"].astype(np.float64),
                "W2": data[f"{m}:dense_1/kernel"].astype(np.float64),
                "b2": data[f"{m}:dense_1/bias"].astype(np.float64),
            }
            for m in MOODS
        }


def softmax(z: np.ndarray) -> np.ndarray:
    z = z - z.max(axis=1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=1, keepdims=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--models", default="/app/models")
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()

    from nomarr.components.ml.inference.ml_embedding_stream_comp import stream_embeddings, stream_loudness_db
    from nomarr.components.ml.inference.ml_output_stream_store_comp import fetch_output_streams
    from nomarr.components.ml.segmentation.ml_section_index_comp import processed_songs
    from nomarr.components.ml.segmentation.ml_segmentation_comp import silence_mask
    from nomarr.persistence.db import Database

    db = Database(url=os.environ["PG_DATABASE_URL"])
    heads = head_weights(args.weights)
    songs = processed_songs(db)
    if args.limit:
        songs = songs[: args.limit]

    # The mood's class index is the one the mood index and share tags use (HEAD_SHARE_CLASSES).
    # Sanity: the recomputed probability of that class against the stored per-patch stream.
    from nomarr.components.ml.inference.ml_output_stream_store_comp import build_output_stream_lookup
    from nomarr.components.ml.onnx.ml_discovery_comp import discover_heads
    from nomarr.components.ml.segmentation.ml_mood_index_comp import _HEAD_OF

    lookup = build_output_stream_lookup(db, discover_heads(args.models, db))
    stream_of = {(head, label): oid for oid, (head, label) in lookup.items()}
    mood_index = {m: _HEAD_OF[m][1] for m in MOODS}
    diffs: dict[str, list[float]] = {m: [] for m in MOODS}
    for song in songs[:SANITY_SONGS]:
        stream = db.ml.get_embedding_stream(song, "musicnn")
        if stream is None:
            continue
        e = stream_embeddings(stream).astype(np.float64)
        stored = {(s.output_id, s.output_index): np.asarray(s.values) for s in fetch_output_streams(db, song)}
        for m, w in heads.items():
            head, j = _HEAD_OF[m]
            probs = softmax(np.maximum(e @ w["W1"] + w["b1"], 0) @ w["W2"] + w["b2"])
            for (oid, index), values in stored.items():
                if index == j and lookup.get(oid, ("", ""))[0] == head and values.size == probs.shape[0]:
                    diffs[m].append(float(np.max(np.abs(values - probs[:, j]))))
    report: dict[str, Any] = {"sanity": {}, "heads": {}}
    for m in MOODS:
        d = np.array(diffs[m])
        report["sanity"][m] = {
            "class_index": mood_index[m],
            "songs": int(d.size),
            "median_max_abs_diff": float(np.median(d)) if d.size else None,
            "worst": float(d.max()) if d.size else None,
        }
        print(f"sanity {m:10s} class {mood_index[m]}: {report['sanity'][m]}", flush=True)
    del stream_of

    stats = {
        m: {"n": 0, "active": np.zeros(100), "s": np.zeros(100), "ss": np.zeros((100, 100)), "abs": np.zeros(100)}
        for m in MOODS
    }
    started = time.perf_counter()
    for done, song in enumerate(songs, start=1):
        stream = db.ml.get_embedding_stream(song, "musicnn")
        if stream is None:
            continue
        audible = silence_mask(stream_loudness_db(stream))
        e = stream_embeddings(stream)[audible].astype(np.float64)
        if e.shape[0] == 0:
            continue
        for m, w in heads.items():
            h = np.maximum(e @ w["W1"] + w["b1"], 0)
            j = mood_index[m]
            c = h * (w["W2"][:, j] - w["W2"][:, 1 - j])
            st = stats[m]
            st["n"] += c.shape[0]
            st["active"] += (h > 0).sum(axis=0)
            st["s"] += c.sum(axis=0)
            st["ss"] += c.T @ c
            st["abs"] += np.abs(c).sum(axis=0)
        if done % 2000 == 0:
            print(f"  {done:,}/{len(songs):,} songs ({time.perf_counter() - started:.0f} s)", flush=True)

    for m in MOODS:
        st = stats[m]
        n = st["n"]
        mean = st["s"] / n
        cov = st["ss"] / n - np.outer(mean, mean)
        logit_var = float(cov.sum())
        share = cov.sum(axis=1) / logit_var  # each unit's share of the logit variance (sums to 1)
        eig = np.sort(np.linalg.eigvalsh(cov))[::-1]
        eig = np.clip(eig, 0, None)
        cum = np.cumsum(eig) / eig.sum()
        rate = st["active"] / n
        order = np.argsort(-np.abs(share))
        entry = {
            "mood_class_index": mood_index[m],
            "patches": int(n),
            "dead_units": int((rate == 0).sum()),
            "units_active_under_1pct": int((rate < 0.01).sum()),
            "logit_sd": float(np.sqrt(logit_var)),
            "components_90": int(np.searchsorted(cum, 0.90) + 1),
            "components_95": int(np.searchsorted(cum, 0.95) + 1),
            "components_99": int(np.searchsorted(cum, 0.99) + 1),
            "explained_first_10": cum[:10].tolist(),
            "units_for_90pct_of_abs_contribution": int(
                np.searchsorted(np.cumsum(np.sort(st["abs"])[::-1]) / st["abs"].sum(), 0.90) + 1
            ),
            "top_units": [
                {"unit": int(u), "variance_share": float(share[u]), "active_rate": float(rate[u])} for u in order[:15]
            ],
        }
        report["heads"][m] = entry
        print(
            f"{m:10s} patches {n:,}  dead {entry['dead_units']}  rare(<1%) {entry['units_active_under_1pct']}  "
            f"components for 90/95/99%: {entry['components_90']}/{entry['components_95']}/{entry['components_99']}  "
            f"first 5 explain " + " ".join(f"{x:.2f}" for x in cum[:5]),
            flush=True,
        )
    args.out.write_text(json.dumps(report, indent=1))
    print(f"\nwrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
