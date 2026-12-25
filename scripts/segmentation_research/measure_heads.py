"""Measure how each classifier head behaves against embedding sections.

Answers, per head, from data Nomarr already stores (no models are run):

1. movement    - how much the head's calibrated score moves within a song (median per-song std).
2. emb_fit     - share of that movement explained by the embedding sections (eta squared),
                 minus what random cuts with the same section sizes explain. Near 0: the
                 embedding sections don't capture this head. Near 1: they capture it fully.
3. own_vs_emb  - the head's own sections (same cut rule on its score stream, tuned to the same
                 section count) against the embedding boundaries: F1 with +-1 patch tolerance,
                 and the same F1 for random boundaries. Similar to random: the head cuts elsewhere.
4. reliability - correlation across songs between the song-level value from the first half and
                 from the second half of each song. For gender, also pooled over vocal patches only.

Run inside the app container (it reads the same database as Nomarr):
    python3 scripts/segmentation_research/measure_heads.py [--sample 4000] [--json out.json]

``--sample`` measures a seeded random sample of processed songs (all of them hold
~0.8 MB of decoded embeddings each, too much for a full library). Thresholds are
tuned on the first TUNE_SONGS of the sample and then applied to all of it.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import defaultdict

import numpy as np

from nomarr.components.ml.inference.ml_embedding_stream_comp import stream_embeddings, stream_loudness_db
from nomarr.components.ml.segmentation.ml_segmentation_comp import (
    Section,
    segment_scores,
    segment_stream,
    silence_mask,
)
from nomarr.components.ml.onnx.ml_known_models_comp import KNOWN_MODELS
from nomarr.helpers.constants.calibration import SHIPPED_PERCENTILES
from nomarr.helpers.constants.file_states import STATE_PROCESSED
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity
from nomarr.persistence.db import Database

TARGET_SECTIONS = 9  # roughly verse/chorus scale; see the sweep printed for each backbone
TUNE_SONGS = 500  # thresholds are tuned on this many sampled songs, then applied to all
RNG = np.random.default_rng(0)


def trimmed_mean(values: np.ndarray, trim: float = 0.1) -> float:
    ordered = np.sort(values)
    k = int(len(ordered) * trim)
    kept = ordered[k : len(ordered) - k] if len(ordered) - 2 * k > 0 else ordered
    return float(kept.mean())


def eta_squared(scores: np.ndarray, labels: np.ndarray) -> float | None:
    total = float(((scores - scores.mean()) ** 2).sum())
    if total <= 1e-12:
        return None
    between = sum(
        float((labels == k).sum()) * (float(scores[labels == k].mean()) - float(scores.mean())) ** 2
        for k in np.unique(labels)
    )
    return between / total


def random_labels(sizes: list[int]) -> np.ndarray:
    order = RNG.permutation(len(sizes))
    return np.concatenate([np.full(sizes[i], k) for k, i in enumerate(order)])


def boundaries(sections: list[Section]) -> set[int]:
    return {s.start for s in sections[1:]}


def boundary_f1(found: set[int], reference: set[int], tolerance: int = 1) -> float | None:
    if not found and not reference:
        return None
    hits_found = sum(any(abs(b - r) <= tolerance for r in reference) for b in found)
    hits_ref = sum(any(abs(r - b) <= tolerance for b in found) for r in reference)
    precision = hits_found / len(found) if found else 0.0
    recall = hits_ref / len(reference) if reference else 0.0
    return 0.0 if precision + recall == 0 else 2 * precision * recall / (precision + recall)


def load(db: Database, sample: int | None):
    """Per song: per backbone (embeddings, usable mask); per head: (backbone, label0 scores)."""
    models = {m.id: m for m in db.ml.list_models()}
    output_head: dict[str, tuple[str, str, str, int]] = {}
    for model in models.values():
        for output in db.ml.list_model_outputs(model.id):
            output_head[output.output_id] = (
                model.model_stem,
                model.backbone,
                output.label or "",
                output.output_index or 0,
            )
    calibration = {
        (head, label): SHIPPED_PERCENTILES[head][index]
        for head in SHIPPED_PERCENTILES
        for index, label in KNOWN_MODELS[head]
    }
    processed = []
    for library in db.library.list_libraries():
        identity = LibraryIdentity(library_uuid=library.library_uuid, name=library.name, root_path=library.root_path)
        processed += [c.identity for c in db.library.list_songs_in_any_state([STATE_PROCESSED], library=identity)]
    if sample is not None and sample < len(processed):
        chosen = sorted(RNG.choice(len(processed), size=sample, replace=False).tolist())
        processed = [processed[i] for i in chosen]
        RNG.shuffle(processed)  # the first TUNE_SONGS are a random subset too
    print(f"loading {len(processed)} songs", flush=True)
    songs = []
    for song in processed:
        backbones = {}
        for backbone in ("effnet", "musicnn"):
            stream = db.ml.get_embedding_stream(song, backbone)
            if stream is not None:
                backbones[backbone] = (stream_embeddings(stream), silence_mask(stream_loudness_db(stream)))
        heads: dict[str, dict[int, tuple[str, str, np.ndarray]]] = defaultdict(dict)
        for out in db.ml.list_output_streams_for_song(song):
            if out.output_id in output_head:
                head, backbone, label, index = output_head[out.output_id]
                heads[head][index] = (backbone, label, np.asarray(out.values, dtype=np.float64))
        songs.append((backbones, heads))
    return songs, calibration


def calibrated(values: np.ndarray, head: str, label: str, calibration) -> np.ndarray:
    p5, p95 = calibration.get((head, label), (0.0, 1.0))
    return (values - p5) / (p95 - p5) if p95 and p5 is not None and p95 > p5 else values


def pick_threshold(streams: list[tuple[np.ndarray, np.ndarray]]) -> tuple[float, list[tuple[float, float]]]:
    sweep = []
    for threshold in np.arange(0.30, 1.51, 0.05):
        counts = [sum(1 for s in segment_stream(e, threshold) if s.members(u).size) for e, u in streams]
        sweep.append((round(float(threshold), 2), float(np.median(counts))))
    best = min(sweep, key=lambda item: abs(item[1] - TARGET_SECTIONS))
    return best[0], sweep


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json")
    parser.add_argument("--sample", type=int, default=None, help="seeded random sample of processed songs")
    args = parser.parse_args()
    db = Database(url=os.environ["PG_DATABASE_URL"])
    songs, calibration = load(db, args.sample)
    print(f"songs: {len(songs)}")
    report: dict[str, object] = {"songs": len(songs), "backbones": {}, "heads": {}}

    emb_sections: dict[str, list[list[Section]]] = {}
    for backbone in ("effnet", "musicnn"):
        streams = [b[backbone] for b, _ in songs if backbone in b]
        threshold, sweep = pick_threshold(streams[:TUNE_SONGS])
        emb_sections[backbone] = [segment_stream(e, threshold) for e, _ in streams]
        report["backbones"][backbone] = {"threshold": threshold, "sweep": sweep}
        print(
            f"{backbone}: threshold {threshold} (median sections per song by threshold: "
            + ", ".join(f"{t}->{c:g}" for t, c in sweep[::3])
            + ")"
        )

    vocal = {}
    for i, (_backbones, heads) in enumerate(songs):
        vi = heads.get("voice_instrumental-msd-musicnn-1", {})
        has_vocals = next((v for v in vi.values() if v[1].lower().startswith("has vocals")), None)
        if has_vocals is not None:
            vocal[i] = calibrated(has_vocals[2], "voice_instrumental-msd-musicnn-1", has_vocals[1], calibration) >= 0.5

    rows = []
    head_names = sorted({h for _, heads in songs for h in heads})
    for head in head_names:
        movement, fit, fit_random, f1_own, f1_random, own_counts = [], [], [], [], [], []
        halves, vocal_halves = [], []
        backbone_of = None
        song_index = dict.fromkeys(emb_sections, 0)
        per_song: dict[tuple[int, str], int] = {}
        for i, (backbones, heads) in enumerate(songs):
            channels = heads.get(head)
            for bb in emb_sections:
                if bb in backbones:
                    per_song[(i, bb)] = song_index[bb]
                    song_index[bb] += 1
            if not channels:
                continue
            backbone, label, raw = channels[min(channels)]
            backbone_of = backbone
            if backbone not in backbones:
                continue
            _, usable = backbones[backbone]
            if raw.shape[0] != usable.shape[0]:
                continue
            index = per_song[(i, backbone)]
            sections = [s for s in emb_sections[backbone][index] if s.members(usable).size]
            score = calibrated(raw, head, label, calibration)
            members = [s.members(usable) for s in sections]
            kept = np.concatenate(members) if members else np.array([], dtype=np.int64)
            if kept.size < 8:
                continue
            values = score[kept]
            movement.append(float(values.std()))
            labels = np.concatenate([np.full(m.size, k) for k, m in enumerate(members)])
            eta = eta_squared(values, labels)
            if eta is not None and len(members) > 1:
                fit.append(eta)
                fit_random.append(
                    float(
                        np.mean([eta_squared(values, random_labels([m.size for m in members])) or 0 for _ in range(20)])
                    )
                )
            emb_bounds = boundaries(sections)
            own_counts.append(len(emb_bounds) + 1)
            _first, _second = values[: values.size // 2], values[values.size // 2 :]
            halves.append((trimmed_mean(raw[kept][: values.size // 2]), trimmed_mean(raw[kept][values.size // 2 :])))
            if head.startswith("gender") and i in vocal and vocal[i].shape[0] == raw.shape[0]:
                v = kept[vocal[i][kept]]
                if v.size >= 20:
                    vocal_halves.append((trimmed_mean(raw[v][: v.size // 2]), trimmed_mean(raw[v][v.size // 2 :])))
        # own sections: tune the score threshold so the median section count matches the embedding's
        own_threshold = None
        if own_counts:
            target = float(np.median(own_counts))
            best = None
            for threshold in np.concatenate([np.arange(0.002, 0.05, 0.002), np.arange(0.05, 1.0, 0.02)]):
                counts = []
                for _i, (backbones, heads) in enumerate(songs[:TUNE_SONGS]):
                    channels = heads.get(head)
                    if not channels or backbone_of not in backbones:
                        continue
                    backbone, label, raw = channels[min(channels)]
                    _, usable = backbones[backbone]
                    if raw.shape[0] != usable.shape[0]:
                        continue
                    counts.append(len(segment_scores(calibrated(raw, head, label, calibration), threshold)))
                gap = abs(float(np.median(counts)) - target) if counts else 99
                if best is None or gap < best[0]:
                    best = (gap, float(threshold))
            own_threshold = best[1] if best else None
            for i, (backbones, heads) in enumerate(songs):
                channels = heads.get(head)
                if not channels or backbone_of not in backbones:
                    continue
                backbone, label, raw = channels[min(channels)]
                _embeddings, usable = backbones[backbone]
                if raw.shape[0] != usable.shape[0]:
                    continue
                index = per_song[(i, backbone)]
                emb_bounds = boundaries(emb_sections[backbone][index])
                own = boundaries(segment_scores(calibrated(raw, head, label, calibration), own_threshold))
                f = boundary_f1(own, emb_bounds)
                if f is not None:
                    f1_own.append(f)
                    fake = set(
                        RNG.choice(
                            np.arange(1, raw.shape[0]), size=min(len(own), raw.shape[0] - 1), replace=False
                        ).tolist()
                    )
                    f1_random.append(boundary_f1(fake, emb_bounds) or 0.0)

        def corr(pairs):
            if len(pairs) < 8:
                return None
            a, b = np.array(pairs).T
            return float(np.corrcoef(a, b)[0, 1])

        row = {
            "head": head,
            "backbone": backbone_of,
            "songs": len(movement),
            "movement": float(np.median(movement)) if movement else None,
            "emb_fit": float(np.median(fit)) if fit else None,
            "emb_fit_random": float(np.median(fit_random)) if fit_random else None,
            "own_vs_emb_f1": float(np.mean(f1_own)) if f1_own else None,
            "random_vs_emb_f1": float(np.mean(f1_random)) if f1_random else None,
            "own_threshold": own_threshold,
            "reliability": corr(halves),
            "reliability_vocal_only": corr(vocal_halves) if vocal_halves else None,
        }
        rows.append(row)
    report["heads"] = rows

    def f(value, digits=2):
        return "-" if value is None else f"{value:.{digits}f}"

    print()
    print("| head | bb | songs | movement | emb fit (random) | own vs emb F1 (random) | reliability (vocal only) |")
    print("|---|---|---|---|---|---|---|")
    for r in rows:
        print(
            f"| {r['head']} | {r['backbone']} | {r['songs']} | {f(r['movement'])} | {f(r['emb_fit'])} ({f(r['emb_fit_random'])})"
            f" | {f(r['own_vs_emb_f1'])} ({f(r['random_vs_emb_f1'])}) | {f(r['reliability'])}"
            + (f" ({f(r['reliability_vocal_only'])})" if r["reliability_vocal_only"] is not None else "")
            + " |"
        )
    if args.json:
        with open(args.json, "w") as handle:
            json.dump(report, handle, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
