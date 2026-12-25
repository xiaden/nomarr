"""What does "this song is x% happy" add over today's one value per song?

Per-song label coverage from section-cut head scores
(nomarr/components/ml/segmentation/ml_head_share_comp.py), read from stored streams.

For each head label, on a seeded random sample of processed songs:
- the spread of coverage across songs (median, 10th and 90th percentile, share at 0% and 100%)
- against today's song-level read (the trimmed mean of all audible patches, calibrated, at or
  above the head's "regular" cut-off): how many songs today's read calls "no" are covered for
  at least 30% of their length, and how many it calls "yes" are covered for at most half.

Run inside the app container:
    python3 scripts/segmentation_research/measure_head_shares.py [--sample 1500] [--json out.json]
"""

from __future__ import annotations

import argparse
import json
import os
from collections import defaultdict

import numpy as np

from nomarr.components.ml.calibration.ml_calibration_state_comp import load_cutoffs
from nomarr.components.ml.inference.ml_embedding_stream_comp import stream_embeddings, stream_loudness_db
from nomarr.components.ml.segmentation.ml_head_share_comp import head_mode, label_share, trimmed_mean
from nomarr.components.ml.segmentation.ml_segmentation_comp import segment_stream, silence_mask
from nomarr.components.ml.onnx.ml_known_models_comp import KNOWN_MODELS
from nomarr.helpers.constants.calibration import SHIPPED_PERCENTILES
from nomarr.helpers.constants.file_states import STATE_PROCESSED
from nomarr.helpers.constants.section_thresholds import SECTION_THRESHOLDS
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity
from nomarr.persistence.db import Database

VOICE_HEAD = "voice_instrumental-msd-musicnn-1"
RNG = np.random.default_rng(0)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sample", type=int, default=1500)
    parser.add_argument("--json")
    args = parser.parse_args()
    db = Database(url=os.environ["PG_DATABASE_URL"])

    output_head = {}
    for model in db.ml.list_models():
        for output in db.ml.list_model_outputs(model.id):
            output_head[output.output_id] = (model.model_stem, model.backbone, output.label or str(output.output_index))
    calibration = {
        (head, label): SHIPPED_PERCENTILES[head][index]
        for head in SHIPPED_PERCENTILES
        for index, label in KNOWN_MODELS[head]
    }
    label_cutoffs = load_cutoffs(db)
    regular_cutoff = {
        (head, label): label_cutoffs[(head, index)].regular
        for head in SHIPPED_PERCENTILES
        for index, label in KNOWN_MODELS[head]
    }
    section_thresholds = dict(SECTION_THRESHOLDS)

    songs = []
    for library in db.library.list_libraries():
        identity = LibraryIdentity(library_uuid=library.library_uuid, name=library.name, root_path=library.root_path)
        songs += [c.identity for c in db.library.list_songs_in_any_state([STATE_PROCESSED], library=identity)]
    picked = [songs[i] for i in sorted(RNG.choice(len(songs), size=min(args.sample, len(songs)), replace=False))]
    print(f"songs: {len(picked)}", flush=True)

    def calibrated(values: np.ndarray, head: str, label: str) -> np.ndarray:
        p5, p95 = calibration.get((head, label), (0.0, 1.0))
        return (
            np.clip((values - p5) / (p95 - p5), 0.0, 1.0) if p95 is not None and p5 is not None and p95 > p5 else values
        )

    rows: dict[tuple[str, str], list[tuple[float, float]]] = defaultdict(list)  # (share, whole) per song
    for n, song in enumerate(picked, start=1):
        per_backbone = {}
        for backbone, threshold in section_thresholds.items():
            stream = db.ml.get_embedding_stream(song, backbone)
            if stream is not None:
                embeddings = stream_embeddings(stream)
                per_backbone[backbone] = (
                    silence_mask(stream_loudness_db(stream)),
                    segment_stream(embeddings, threshold),
                )
        streams = defaultdict(dict)
        for out in db.ml.list_output_streams_for_song(song):
            if out.output_id in output_head:
                head, backbone, label = output_head[out.output_id]
                streams[head][label] = (backbone, np.asarray(out.values, dtype=np.float64))
        vocal = None
        voice = streams.get(VOICE_HEAD, {})
        sung = next((label for label in voice if label.lower().startswith("has vocals")), None)
        if sung is not None:
            vocal = calibrated(voice[sung][1], VOICE_HEAD, sung) >= 0.5
        for head, labels in streams.items():
            mode, own = head_mode(head)
            for label, (backbone, raw) in labels.items():
                cutoff = regular_cutoff[(head, label)]
                if backbone not in per_backbone:
                    continue
                usable, sections = per_backbone[backbone]
                if raw.shape[0] != usable.shape[0] or (
                    mode == "vocal" and (vocal is None or vocal.shape != usable.shape)
                ):
                    continue
                scores = calibrated(raw, head, label)
                result = label_share(
                    scores, usable, cutoff, mode=mode, embedding_sections=sections, own_threshold=own, vocal=vocal
                )
                if result is not None and usable.any():
                    rows[(head, label)].append((result.share, trimmed_mean(scores[usable])))
        if n % 250 == 0:
            print(f"  {n}/{len(picked)}", flush=True)

    report = []
    print(
        "\n| head | label | mode | songs | share median (p10-p90) | at 0% | at 100% | today 'no' but >=30% | today 'yes' but <=50% |"
    )
    print("|---|---|---|---|---|---|---|---|---|")
    for (head, label), values in sorted(rows.items()):
        share = np.array([v[0] for v in values])
        whole = np.array([v[1] for v in values])
        cutoff = regular_cutoff[(head, label)]
        no, yes = whole < cutoff, whole >= cutoff
        row = {
            "head": head,
            "label": label,
            "mode": head_mode(head)[0],
            "songs": int(share.size),
            "median": float(np.median(share)),
            "p10": float(np.percentile(share, 10)),
            "p90": float(np.percentile(share, 90)),
            "at_zero": float(np.mean(share == 0)),
            "at_one": float(np.mean(share == 1)),
            "no_but_partly": float(np.mean(share[no] >= 0.3)) if no.any() else None,
            "yes_but_mostly_not": float(np.mean(share[yes] <= 0.5)) if yes.any() else None,
            "today_yes": float(np.mean(yes)),
        }
        report.append(row)

        def pct(v):
            return "-" if v is None else f"{100 * v:.0f}%"

        print(
            f"| {head} | {label} | {row['mode']} | {row['songs']} | {pct(row['median'])} ({pct(row['p10'])}-{pct(row['p90'])})"
            f" | {pct(row['at_zero'])} | {pct(row['at_one'])} | {pct(row['no_but_partly'])} | {pct(row['yes_but_mostly_not'])} |"
        )
    if args.json:
        with open(args.json, "w") as out:
            json.dump(report, out, indent=1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
