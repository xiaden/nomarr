"""A medoid whole-song arm against ListenBrainz co-listening, beside the earlier mean and section arms.

Every earlier "whole-song" arm was the stored whole-song vector, a trimmed MEAN of patch embeddings
(ml_vector_pool_comp.py), while sections are medoids. This adds a medoid whole-song arm and reruns
ListenBrainz.

Whole-song medoid: the song's audible patch (silence_mask, as for sections) with the highest mean
cosine to all its audible patches, as a unit vector; ranking is cosine to the seed's medoid over
every processed song. Seeds, ground truth, depth and scoring are exactly those of
listenbrainz_full_eval.py (its per-seed rows are reused for the mean and section arms, so all three
arms are scored on the same seeds).

PRIMARY measure, fixed 2026-12-17 before any medoid ranking was scored: hit@100 with the seed's
artist left out (``hit_other_artists@100``), per backbone, medoid whole-song minus sections, paired
per seed, two-sided Wilcoxon signed-rank, alpha 0.025 per backbone (two backbones). SECONDARY,
fixed at the same time: medoid minus mean whole-song, same test. Everything else is descriptive.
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
from listenbrainz_full_eval import KS, ground_truth
from listenbrainz_similarity_eval import DEPTH, score
from playlist_cooccurrence_eval import recording_key

PRIMARY = "hit_other_artists@100"
ALPHA = 0.05 / 2
BATCH = 256


def song_medoid(unit: np.ndarray, audible: np.ndarray) -> np.ndarray | None:
    """The audible patch with the highest mean cosine to all audible patches (ties: earliest)."""
    rows = unit[audible]
    if rows.shape[0] == 0:
        return None
    return rows[int(np.argmax(rows @ rows.sum(axis=0)))]


def build_medoids(db: Any, songs: list[Any], backbone: str) -> tuple[list[Any], np.ndarray]:
    from nomarr.components.ml.inference.ml_embedding_stream_comp import stream_embeddings, stream_loudness_db
    from nomarr.components.ml.segmentation.ml_segmentation_comp import silence_mask, unit_rows

    keys, vectors = [], []
    started = time.perf_counter()
    for done, song in enumerate(songs, start=1):
        stream = db.ml.get_embedding_stream(song, backbone)
        if stream is not None:
            m = song_medoid(unit_rows(stream_embeddings(stream)), silence_mask(stream_loudness_db(stream)))
            if m is not None:
                keys.append(song)
                vectors.append(m.astype(np.float16))
        if done % 5000 == 0:
            print(f"  {backbone} medoids: {done:,}/{len(songs):,} ({time.perf_counter() - started:.0f} s)", flush=True)
    return keys, np.stack(vectors)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--store", type=Path, required=True, help="listenbrainz.sqlite")
    parser.add_argument("--earlier-rows", type=Path, required=True, help="listenbrainz_full_eval.rows.jsonl")
    parser.add_argument("--cache", type=Path, required=True, help="where medoid indexes are kept")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    from scipy.stats import wilcoxon

    from nomarr.components.ml.segmentation.ml_section_index_comp import processed_songs
    from nomarr.facades.research_rankings import song_metadata
    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.persistence.db import Database

    db = Database(url=os.environ["PG_DATABASE_URL"])
    songs = processed_songs(db)
    meta: dict[Any, dict[str, Any]] = {}
    for i in range(0, len(songs), 2000):
        meta.update(song_metadata(db, songs[i : i + 2000]))
    keys: dict[tuple[str, str], int] = {}
    song_rid: dict[Any, int] = {}
    rid_artist: dict[int, str] = {}
    for song in songs:
        m = meta.get(song, {})
        key = recording_key(str(m.get("artist", "")), str(m.get("title", "")))
        if key is None:
            continue
        rid = keys.setdefault(key, len(keys))
        song_rid[song] = rid
        rid_artist[rid] = key[0]
    truth = ground_truth(args.store, keys, rid_artist)
    by_id = {f"{s.library.library_uuid}/{s.normalized_path}": s for s in songs}

    earlier: dict[str, dict[str, dict[str, Any]]] = {}
    for line in args.earlier_rows.read_text().splitlines():
        entry = json.loads(line)
        earlier.setdefault(entry["backbone"], {})[entry["seed"]] = entry["row"]

    report: dict[str, Any] = {"primary": PRIMARY, "alpha": ALPHA, "backbones": {}}
    for backbone, rows_before in earlier.items():
        path = args.cache / f"whole-medoid-{backbone}.npz"
        if path.exists():
            with np.load(path, allow_pickle=True) as data:
                lib_of = {s.library.library_uuid: s.library for s in songs}
                index_keys = [
                    SongIdentity(library=lib_of[str(lib)], normalized_path=str(p))
                    for lib, p in zip(data["library"], data["path"], strict=True)
                ]
                matrix = data["vectors"]
        else:
            index_keys, matrix = build_medoids(db, songs, backbone)
            tmp = path.with_name(path.name + ".tmp.npz")
            np.savez(
                tmp,
                vectors=matrix,
                library=np.array([k.library.library_uuid for k in index_keys], dtype=object),
                path=np.array([k.normalized_path for k in index_keys], dtype=object),
            )
            os.replace(tmp, path)
        position = {k: i for i, k in enumerate(index_keys)}
        mat32 = matrix.astype(np.float32)

        seeds = [(sid, by_id[sid]) for sid in rows_before if sid in by_id and by_id[sid] in position]
        rows: list[dict[str, Any]] = []
        started = time.perf_counter()
        for start in range(0, len(seeds), BATCH):
            batch = seeds[start : start + BATCH]
            sims = mat32[[position[s] for _, s in batch]] @ mat32.T
            for (sid, song), row_sims in zip(batch, sims, strict=True):
                top = np.argpartition(-row_sims, DEPTH)[:DEPTH]
                ranking = [index_keys[i] for i in top[np.argsort(-row_sims[top], kind="stable")]]
                rid = song_rid[song]
                row = dict(rows_before[sid])
                for exclude_artist in (False, True):
                    rids: list[int] = []
                    for candidate in ranking:
                        r = song_rid.get(candidate)
                        if r is None or r == rid or r in rids:
                            continue
                        if exclude_artist and rid_artist[r] == rid_artist[rid]:
                            continue
                        rids.append(r)
                    tag = "medoid" + ("_other_artists" if exclude_artist else "")
                    for k in KS:
                        row[f"{tag}@{k}"] = score(rids, truth[rid], k)
                rows.append(row)
        print(f"\n{backbone}: {len(rows):,} seeds scored ({time.perf_counter() - started:.0f} s)", flush=True)

        summary: dict[str, Any] = {"seeds": len(rows)}
        for tag in ("", "_other_artists"):
            for k in KS:
                for metric in ("hit", "recall"):
                    name = f"{metric}{tag}@{k}"
                    arms = {
                        a: np.array([r[f"{a}{tag}@{k}"][metric] for r in rows]) for a in ("medoid", "whole", "sections")
                    }
                    entry: dict[str, Any] = {f"{a}_mean": float(np.nanmean(v)) for a, v in arms.items()}
                    for other in ("sections", "whole"):
                        diff = arms["medoid"] - arms[other]
                        nonzero = diff[np.isfinite(diff) & (diff != 0)]
                        entry[f"medoid_minus_{other}"] = {
                            "mean": float(np.nanmean(diff)),
                            "seeds_medoid_better": int((diff > 0).sum()),
                            "seeds_other_better": int((diff < 0).sum()),
                            "wilcoxon_p": float(wilcoxon(nonzero).pvalue) if nonzero.size >= 10 else None,
                        }
                    summary[name] = entry
        report["backbones"][backbone] = summary
        for name, e in summary.items():
            if name == "seeds" or "other_artists" not in name:
                continue
            mark = "*" if name == PRIMARY else " "
            s, w = e["medoid_minus_sections"], e["medoid_minus_whole"]
            print(
                f" {mark}{name:24s} medoid {e['medoid_mean']:.4f}  sections {e['sections_mean']:.4f}  "
                f"mean-whole {e['whole_mean']:.4f} | vs sections p={s['wilcoxon_p']:.2g} "
                f"({s['seeds_medoid_better']:,}/{s['seeds_other_better']:,}) | vs mean p={w['wilcoxon_p']:.2g} "
                f"({w['seeds_medoid_better']:,}/{w['seeds_other_better']:,})",
                flush=True,
            )
        args.out.write_text(json.dumps(report, indent=1))
    print(f"\nwrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
