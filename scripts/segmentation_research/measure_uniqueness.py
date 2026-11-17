"""Where does each measure of section uniqueness peak, as the segmentation threshold varies?

The section threshold was set to hit ~9 sections per song (a guess). Measure how distinct the sections are
instead, and report the threshold at which each measure peaks, within reason. Reads stored embedding streams
only; runs no models.

Per backbone, on a seeded random sample of processed songs, for each threshold:

1. silhouette - per usable patch, (b - a) / max(a, b): a = mean distance to its own
   section, b = mean distance to the nearest other section. High when sections are
   internally tight and different from each other.
2. explained  - share of the song's embedding variance explained by its sections
   (1 - within / total sum of squared distances to centroids). 0 at one section, 1 at
   one section per patch; the gap to random cuts peaks where cuts land on real changes.
3. contrast   - per boundary, distance between the two sections' medoids over their mean
   internal spread. Reported as the share of boundaries where the sections differ by
   more than they vary inside.
4. recurrence - share of sections whose closest other section (by medoid) is not a
   neighbour: the music comes back (a chorus) rather than drifting on. Steady drift
   always finds its nearest section next door, so random cuts are a fair baseline.

Every measure is also taken on random contiguous cuts with the same section count, and
peaks are found on (measured - random), inside the window where the median song has
4 to 20 sections ("within reason": silhouette and contrast otherwise keep rising toward
two sections, because a higher threshold keeps only the strongest boundaries). 1 and 4
pull in opposite directions by nature, so each peak is reported on its own. Distances
are unit-vector L2, as in the segmenter. Silent patches (30 dB under the song's median)
and absorbed strays are left out.

Run inside the app container:
    python3 scripts/segmentation_research/measure_uniqueness.py [--sample 500] [--json out.json]
"""

from __future__ import annotations

import argparse
import json
import os

import numpy as np

from nomarr.components.ml.inference.ml_embedding_stream_comp import stream_embeddings, stream_loudness_db
from nomarr.components.ml.segmentation.ml_segmentation_comp import segment_stream, silence_mask, unit_rows
from nomarr.helpers.constants.file_states import STATE_PROCESSED
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity
from nomarr.persistence.db import Database

THRESHOLDS = np.round(np.arange(0.30, 1.001, 0.05), 2)  # 1.05+ leaves one section per song
SECTION_WINDOW = (4, 20)  # median sections per song considered "within reason"
SAME_MATERIAL_PERCENTILE = 25
RANDOM_DRAWS = 5
RNG = np.random.default_rng(0)


def load(db: Database, sample: int) -> list[dict[str, tuple[np.ndarray, np.ndarray]]]:
    processed = []
    for library in db.library.list_libraries():
        identity = LibraryIdentity(library_uuid=library.library_uuid, name=library.name, root_path=library.root_path)
        processed += [c.identity for c in db.library.list_songs_in_any_state([STATE_PROCESSED], library=identity)]
    chosen = sorted(RNG.choice(len(processed), size=min(sample, len(processed)), replace=False).tolist())
    songs = []
    for i in chosen:
        per_backbone = {}
        for backbone in ("effnet", "musicnn"):
            stream = db.ml.get_embedding_stream(processed[i], backbone)
            if stream is not None:
                per_backbone[backbone] = (stream_embeddings(stream), silence_mask(stream_loudness_db(stream)))
        songs.append(per_backbone)
    return songs


def distances(unit: np.ndarray) -> np.ndarray:
    return np.sqrt(np.clip(2.0 - 2.0 * (unit @ unit.T), 0.0, None))


def silhouette(d: np.ndarray, labels: np.ndarray) -> float:
    kinds = np.unique(labels)
    scores = np.zeros(labels.size)
    for k in kinds:
        own = labels == k
        if own.sum() < 2:
            continue  # a one-patch section scores 0, as is conventional
        a = d[np.ix_(own, own)].sum(axis=1) / (own.sum() - 1)
        b = np.min([d[np.ix_(own, labels == o)].mean(axis=1) for o in kinds if o != k], axis=0)
        scores[own] = (b - a) / np.maximum(np.maximum(a, b), 1e-12)
    return float(scores.mean())


def medoids(d: np.ndarray, labels: np.ndarray) -> tuple[list[int], list[float]]:
    """Per section in order: the medoid's index and the members' mean distance to it."""
    meds, spread = [], []
    for k in sorted(np.unique(labels), key=lambda k: np.flatnonzero(labels == k)[0]):
        members = np.flatnonzero(labels == k)
        m = int(members[np.argmin(d[np.ix_(members, members)].mean(axis=1))])
        meds.append(m)
        spread.append(float(d[m, members].mean()))
    return meds, spread


def contrast(d: np.ndarray, labels: np.ndarray) -> list[float]:
    meds, spread = medoids(d, labels)
    return [float(d[meds[k], meds[k + 1]] / max((spread[k] + spread[k + 1]) / 2, 1e-6)) for k in range(len(meds) - 1)]


def explained(unit: np.ndarray, labels: np.ndarray) -> float:
    total = float(((unit - unit.mean(axis=0)) ** 2).sum())
    if total <= 1e-12:
        return 0.0
    within = sum(float(((unit[labels == k] - unit[labels == k].mean(axis=0)) ** 2).sum()) for k in np.unique(labels))
    return 1.0 - within / total


def recurrence(d: np.ndarray, labels: np.ndarray, _same_material: float) -> float:
    """Share of sections whose closest other section (by medoid) is not a neighbour."""
    meds, _ = medoids(d, labels)
    if len(meds) < 3:
        return 0.0
    returns = []
    for k in range(len(meds)):
        others = [j for j in range(len(meds)) if j != k]
        nearest = min(others, key=lambda j: d[meds[k], meds[j]])
        returns.append(abs(nearest - k) > 1)
    return float(np.mean(returns))


def random_labels(n: int, sections: int) -> np.ndarray:
    cuts = np.sort(RNG.choice(np.arange(1, n), size=sections - 1, replace=False))
    return np.searchsorted(cuts, np.arange(n), side="right")


def measure(d: np.ndarray, unit: np.ndarray, labels: np.ndarray, same_material: float) -> tuple[float, ...]:
    c = contrast(d, labels)
    return (
        silhouette(d, labels),
        explained(unit, labels),
        float(np.mean(np.array(c) > 1.0)),
        recurrence(d, labels, same_material),
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sample", type=int, default=500)
    parser.add_argument("--json")
    args = parser.parse_args()
    db = Database(url=os.environ["PG_DATABASE_URL"])
    songs = load(db, args.sample)
    print(f"songs: {len(songs)}", flush=True)
    names = ("silhouette", "explained", "contrast_share", "recurrence")
    report: dict[str, object] = {"songs": len(songs), "backbones": {}}
    for backbone in ("effnet", "musicnn"):
        prepared = []
        for per_backbone in songs:
            if backbone not in per_backbone:
                continue
            embeddings, usable = per_backbone[backbone]
            prepared.append((embeddings, usable, unit_rows(embeddings)))
        rows = []
        for threshold in THRESHOLDS:
            measured = {n: [] for n in names}
            random = {n: [] for n in names}
            section_counts = []
            for embeddings, usable, unit in prepared:
                members = [s.members(usable) for s in segment_stream(embeddings, float(threshold))]
                members = [m for m in members if m.size]
                section_counts.append(len(members))
                if len(members) < 2:
                    continue
                kept = np.concatenate(members)
                d = distances(unit[kept])
                same_material = float(np.percentile(d[np.triu_indices(kept.size, 1)], SAME_MATERIAL_PERCENTILE))
                labels = np.concatenate([np.full(m.size, k) for k, m in enumerate(members)])
                for n, v in zip(names, measure(d, unit[kept], labels, same_material), strict=True):
                    measured[n].append(v)
                draws = [
                    measure(d, unit[kept], random_labels(kept.size, len(members)), same_material)
                    for _ in range(RANDOM_DRAWS)
                ]
                for n, v in zip(names, np.mean(draws, axis=0), strict=True):
                    random[n].append(float(v))
            row = {
                "threshold": float(threshold),
                "median_sections": float(np.median(section_counts)),
                "songs_with_2plus": len(measured["silhouette"]),
            }
            for n in names:
                row[n] = float(np.median(measured[n])) if measured[n] else None
                row[f"{n}_random"] = float(np.median(random[n])) if random[n] else None
            rows.append(row)
            print(f"  {backbone} T={threshold:.2f} done", flush=True)

        low, high = SECTION_WINDOW
        sensible = [r for r in rows if low <= r["median_sections"] <= high and r["silhouette"] is not None]
        peaks = {
            n: max(sensible, key=lambda r, n=n: r[n] - r[f"{n}_random"])["threshold"] if sensible else None
            for n in names
        }
        report["backbones"][backbone] = {"rows": rows, "peaks": peaks}

        def f(v):
            return "-" if v is None else f"{v:.2f}"

        print(f"\n{backbone}  (gap = measured - random cuts with the same section count)")
        print("| T | sections | silhouette (gap) | explained (gap) | contrast > 1 share (gap) | recurrence (gap) |")
        print("|---|---|---|---|---|---|")
        for r in rows:
            cells = [f"{f(r[n])} ({f(None if r[n] is None else r[n] - r[f'{n}_random'])})" for n in names]
            print(f"| {r['threshold']:.2f} | {r['median_sections']:g} | " + " | ".join(cells) + " |")
        print(f"peaks (max gap, median sections {low}-{high}):", {n: peaks[n] for n in names})
    if args.json:
        with open(args.json, "w") as out:
            json.dump(report, out, indent=1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
