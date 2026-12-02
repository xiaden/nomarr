"""Whole-song vs section rankings against ListenBrainz co-listening, for every usable library seed.

Follows the 1,000-seed run (listenbrainz_similarity_eval.py): lists of 100 are compared with lists of 100,
over every song ListenBrainz knows. ListenBrainz's similar lists hold the seed's artist in 1% of lists, 0.5%
of entries, so the seed's artist is left out of both methods' rankings as well.

Ground truth: the harvested store (listenbrainz_harvest.py): for each library recording, the
recordings ListenBrainz listeners play with it (session-based, up to 100), matched back to the
library by normalised artist and title. Seeds: every library recording in both section indexes
with at least ``MIN_TRUTH`` such recordings by other artists, chosen from the ground truth alone.

PRIMARY measure, fixed 2026-12-01 before any seed of this run was scored: hit@100 with the
seed's artist left out of the method's ranking and of the ground truth (``hit_other_artists@100``:
the share of a method's top 100 that listeners play with the seed), per backbone, compared
paired per seed (sections minus whole-song) with a two-sided Wilcoxon signed-rank test. Two
backbones are tested, so each is read at alpha = 0.025. Everything else (recall, k = 25 and 50,
the seed's artist kept) is descriptive.

Run in the app image on the research stack's network (CPU only; nothing is fetched):
    docker run -d --network nomarr-research_default --entrypoint nice -w /app \\
        -e PG_DATABASE_URL=... -v <data>/nomarr-research/cache:/app/config/cache:ro \\
        -v <data>/nomarr-research/datasets/listenbrainz:/lb:ro -v $PWD/scripts:/s:ro -v $OUT:/out \\
        nomarr-dev:local -n 19 python3 /s/segmentation_research/listenbrainz_full_eval.py \\
        --store /lb/listenbrainz.sqlite --out /out/listenbrainz_full_eval.json
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from listenbrainz_harvest import ALGORITHM
from listenbrainz_similarity_eval import DEPTH, MIN_TRUTH, score
from playlist_cooccurrence_eval import recording_key

KS = (25, 50, 100)
PRIMARY = "hit_other_artists@100"
ALPHA = 0.05 / 2  # two backbones
BATCH = 64  # seeds whose section scores are computed in one pass over the index


def ground_truth(store: Path, keys: dict[tuple[str, str], int], rid_artist: dict[int, str]) -> dict[int, set[int]]:
    """Per library recording: the library recordings listeners play with it, by other artists."""
    db = sqlite3.connect(f"file:{store}?mode=ro", uri=True)
    rows = db.execute(
        """SELECT l.key_artist, l.key_title, s.response FROM lookups l
           JOIN similar s ON s.mbid = l.mbid AND s.algorithm = ?
           WHERE l.status = 'ok' AND s.status = 'ok'""",
        (ALGORITHM,),
    )
    truth: dict[int, set[int]] = {}
    for key_artist, key_title, response in rows:
        rid = keys.get((key_artist, key_title))
        if rid is None:
            continue
        found = set()
        for item in json.loads(response) or []:
            key = recording_key(item.get("artist_credit_name") or "", item.get("recording_name") or "")
            other = keys.get(key) if key else None
            if other is not None and other != rid and rid_artist[other] != rid_artist[rid]:
                found.add(other)
        if found:
            truth[rid] = found
    return truth


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--store", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--limit", type=int, default=0, help="score only the first N seeds (smoke test)")
    args = parser.parse_args()

    from scipy.stats import wilcoxon

    from nomarr.components.ml.segmentation.ml_section_index_comp import index_file, load_section_index
    from nomarr.components.ml.segmentation.ml_section_settings_comp import load_section_thresholds
    from nomarr.facades.research_rankings import (
        section_ranking,
        section_scores_many,
        song_metadata,
        whole_song_ranking,
    )
    from nomarr.helpers.constants.file_states import STATE_PROCESSED
    from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity
    from nomarr.helpers.exceptions import DatabaseStateError
    from nomarr.persistence.db import Database
    from nomarr.services.section_index_svc import LoadedIndex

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
        if key is None:
            continue
        rid = keys.setdefault(key, len(keys))
        song_rid[song] = rid
        rid_artist[rid] = key[0]
    truth = ground_truth(args.store, keys, rid_artist)

    thresholds = load_section_thresholds(db)
    cache_dir = Path(os.environ.get("NOMARR_CONFIG", "/app/config/config.yaml")).parent / "cache"
    indexes = {}
    for backbone, threshold in thresholds.items():
        path = index_file(cache_dir, backbone, threshold)
        if path.exists():
            info, index_keys, index = load_section_index(path)
            indexes[backbone] = LoadedIndex(info, index_keys, index, {s: i for i, s in enumerate(index_keys)})

    seeds: list[Any] = []
    taken: set[int] = set()
    for song in songs:  # one song per recording, in library order
        rid = song_rid.get(song)
        if rid is None or rid in taken or len(truth.get(rid, ())) < MIN_TRUTH:
            continue
        if all(song in ix.position for ix in indexes.values()):
            taken.add(rid)
            seeds.append(song)
    if args.limit:
        seeds = seeds[: args.limit]
    print(
        f"library: {len(songs):,} songs, {len(keys):,} recordings; "
        f"seeds with >= {MIN_TRUTH} co-listened library recordings by other artists: {len(seeds):,}",
        flush=True,
    )

    report: dict[str, Any] = {"algorithm": ALGORITHM, "primary": PRIMARY, "alpha": ALPHA, "backbones": {}}
    progress_path = args.out.with_suffix(".rows.jsonl")  # one line per scored seed: a rerun resumes
    done: dict[tuple[str, str], dict[str, Any]] = {}
    if progress_path.exists():
        for line in progress_path.read_text().splitlines():
            entry = json.loads(line)
            done[(entry["backbone"], entry["seed"])] = entry["row"]
    progress = progress_path.open("a")
    for backbone, loaded in indexes.items():
        rows: list[dict[str, Any]] = []
        failed = 0
        started = time.perf_counter()
        batch_scores: dict[Any, np.ndarray] = {}
        for n, song in enumerate(seeds, start=1):
            seed_id = f"{song.library.library_uuid}/{song.normalized_path}"
            if (backbone, seed_id) in done:
                rows.append(done[(backbone, seed_id)])
                continue
            if song not in batch_scores:  # section scores for the next BATCH seeds in one pass
                batch = seeds[n - 1 : n - 1 + BATCH]
                batch_scores = dict(zip(batch, section_scores_many(loaded, batch), strict=True))
            vector = db.ml.get_song_vector(backbone, song)
            if vector is None:
                continue
            rid = song_rid[song]
            whole = None
            for attempt in range(2):  # one search hit the 30 s statement timeout (2026-12-01): retry once
                try:
                    whole = whole_song_ranking(db, backbone, vector, DEPTH)
                    break
                except DatabaseStateError:
                    time.sleep(5 * (attempt + 1))
            if whole is None:
                failed += 1
                continue
            ranked = {"whole": whole, "sections": section_ranking(loaded, batch_scores[song], DEPTH)}
            row: dict[str, Any] = {}
            for method, ranking in ranked.items():
                for exclude_artist in (False, True):
                    rids: list[int] = []
                    for candidate in ranking:
                        r = song_rid.get(candidate)
                        if r is None or r == rid or r in rids:
                            continue
                        if exclude_artist and rid_artist[r] == rid_artist[rid]:
                            continue
                        rids.append(r)
                    tag = method + ("_other_artists" if exclude_artist else "")
                    for k in KS:
                        row[f"{tag}@{k}"] = score(rids, truth[rid], k)
            rows.append(row)
            progress.write(json.dumps({"backbone": backbone, "seed": seed_id, "row": row}) + "\n")
            progress.flush()
            if n % 500 == 0:
                print(f"  {backbone}: {n:,}/{len(seeds):,} seeds, {time.perf_counter() - started:.0f} s", flush=True)

        summary: dict[str, Any] = {"seeds": len(rows), "seeds_failed": failed}
        for tag in ("", "_other_artists"):
            for k in KS:
                for metric in ("hit", "recall"):
                    whole = np.array([r[f"whole{tag}@{k}"][metric] for r in rows])
                    sect = np.array([r[f"sections{tag}@{k}"][metric] for r in rows])
                    diff = sect - whole
                    nonzero = diff[diff != 0]
                    summary[f"{metric}{tag}@{k}"] = {
                        "whole_song": float(np.nanmean(whole)),
                        "sections": float(np.nanmean(sect)),
                        "sections_minus_whole": float(np.nanmean(diff)),
                        "seeds_sections_better": int((diff > 0).sum()),
                        "seeds_whole_better": int((diff < 0).sum()),
                        "seeds_tied": int((diff == 0).sum()),
                        "wilcoxon_p": float(wilcoxon(nonzero).pvalue) if nonzero.size >= 10 else None,
                    }
        report["backbones"][backbone] = summary
        print(f"\n{backbone} ({len(rows):,} seeds, {failed} failed): mean per seed, sections vs whole-song")
        for name, s in summary.items():
            if name in ("seeds", "seeds_failed"):
                continue
            mark = "*" if name == PRIMARY else " "
            p = s["wilcoxon_p"]
            print(
                f" {mark}{name:26s} sections {s['sections']:.4f}  whole {s['whole_song']:.4f}"
                f"  | seeds better: sections {s['seeds_sections_better']:,} / whole {s['seeds_whole_better']:,}"
                f"  p={'n/a' if p is None else f'{p:.2g}'}",
                flush=True,
            )
    args.out.write_text(json.dumps(report, indent=1))
    print(f"\nwrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
