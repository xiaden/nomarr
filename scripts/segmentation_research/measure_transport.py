"""Can transport similarity rerank the cheap matcher's candidates, or must it score everything?

Optimal-transport song similarity, stored per backbone once the parameters are right. Scoring every
song by transport is costly, so the plan is to rerank the cheap two-way best match's top candidates.
This measures, on random seeds from the cached section index:

- recall: share of full transport's top 100 that the cheap top N contains (N = 1000/2000/4000)
- difference: overlap of transport's top 100 with the cheap matcher's top 100
- time per seed: full transport over the library vs reranking the top 2000

Run inside the app container (reads /app/config/cache/sections-*.npz, no database):
    python3 scripts/segmentation_research/measure_transport.py [--seeds 20] [--json out.json]
"""

from __future__ import annotations

import argparse
import glob
import json
import time

import numpy as np

from nomarr.components.ml.segmentation.ml_section_index_comp import load_section_index
from nomarr.components.ml.segmentation.ml_section_similarity_comp import SongSections
from nomarr.components.ml.segmentation.ml_section_transport_comp import transport_scores

TOP = 100
PREFILTERS = (1000, 2000, 4000)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seeds", type=int, default=20)
    parser.add_argument("--json")
    args = parser.parse_args()
    rng = np.random.default_rng(0)
    report: dict[str, object] = {}
    for path in sorted(glob.glob("/app/config/cache/sections-*.npz")):
        info, keys, index = load_section_index(__import__("pathlib").Path(path))
        everyone = np.arange(len(keys))
        rows = []
        for seed_pos in rng.choice(len(keys), size=args.seeds, replace=False):
            lo, hi = int(index.offsets[seed_pos]), int(index.offsets[seed_pos + 1])
            seed = SongSections(index.vectors[lo:hi].astype(np.float32), index.weights[lo:hi].astype(np.float32))
            cheap = index.scores(seed)
            cheap[seed_pos] = -np.inf
            cheap_order = np.argsort(-cheap)

            t = time.perf_counter()
            full = transport_scores(seed, index, everyone)
            full_seconds = time.perf_counter() - t
            full[seed_pos] = -np.inf
            full_top = set(np.argsort(-full)[:TOP].tolist())

            t = time.perf_counter()
            transport_scores(seed, index, cheap_order[:2000])
            rerank_seconds = time.perf_counter() - t

            rows.append(
                {
                    "sections": hi - lo,
                    "recall": {n: len(full_top & set(cheap_order[:n].tolist())) / TOP for n in PREFILTERS},
                    "overlap_with_cheap_top": len(full_top & set(cheap_order[:TOP].tolist())) / TOP,
                    "full_seconds": full_seconds,
                    "rerank_seconds": rerank_seconds,
                }
            )
            print(f"  {info.backbone} seed {len(rows)}/{args.seeds} done", flush=True)

        def med(values):
            return float(np.median(values))

        summary = {
            "seeds": len(rows),
            "recall": {
                n: {"median": med([r["recall"][n] for r in rows]), "min": min(r["recall"][n] for r in rows)}
                for n in PREFILTERS
            },
            "overlap_with_cheap_top": med([r["overlap_with_cheap_top"] for r in rows]),
            "full_seconds": med([r["full_seconds"] for r in rows]),
            "rerank_seconds": med([r["rerank_seconds"] for r in rows]),
        }
        report[info.backbone] = {"summary": summary, "rows": rows}
        print(f"\n{info.backbone} (threshold {info.threshold}, {info.songs} songs, {args.seeds} seeds)")
        for n in PREFILTERS:
            print(
                f"  recall of transport top {TOP} in cheap top {n}: median {summary['recall'][n]['median']:.2f}, worst {summary['recall'][n]['min']:.2f}"
            )
        print(f"  transport top {TOP} shared with cheap top {TOP}: median {summary['overlap_with_cheap_top']:.2f}")
        print(f"  seconds per seed: full {summary['full_seconds']:.1f}, rerank 2000 {summary['rerank_seconds']:.2f}")
    if args.json:
        with open(args.json, "w") as out:
            json.dump(report, out, indent=1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
