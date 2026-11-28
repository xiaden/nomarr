"""Where a song's analysis time goes: the workflow's own stage timings plus cProfile.

The backbones take ~73 ms of a song's 220-350 ms "analysis" (scripts/diagnostics/backbone_batch_bench.py);
this splits the rest. Audio is decoded first and handed in, as the workers' decode slots do.

Writes nothing: the workflow returns its database writes to the caller, which drops them.
Run in the app image with the GPU, on the research stack's network:
    docker run --rm --device nvidia.com/gpu=all --network nomarr-research_default \
        -e PG_DATABASE_URL=postgresql+psycopg2://nomarr:nomarr@pg:5432/nomarr \
        --entrypoint python3 -w /app -v $MUSIC:/music:ro -v $PWD/scripts:/s:ro nomarr-dev:local \
        /s/diagnostics/analysis_profile.py [songs]
"""

from __future__ import annotations

import cProfile
import logging
import os
import pstats
import random
import sys
import time
from collections import defaultdict
from concurrent.futures import Future

from nomarr.components.ml.audio.ml_audio_comp import load_audio_mono
from nomarr.components.ml.onnx.ml_cache import ONNXModelCache
from nomarr.helpers.constants.file_states import STATE_PROCESSED
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity
from nomarr.persistence.db import Database
from nomarr.services.config_svc import ConfigService
import nomarr.workflows.processing.process_file_wf as process_file_module
from nomarr.workflows.processing.process_file_wf import process_file_workflow

logging.basicConfig(level=logging.ERROR)


def main() -> int:
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    if os.environ.get("SEQUENTIAL") == "1":  # run the backbones one after the other
        import nomarr.components.ml.inference.ml_backbone_embed_comp as embed_module

        embed_module._PARALLEL_THRESHOLD = 99
    cfg = ConfigService().make_processor_config()
    db = Database(url=os.environ["PG_DATABASE_URL"])
    cache = ONNXModelCache.create(cfg.models_dir, "gpu", db=db)
    cache.warm = True
    library = db.library.list_libraries()[0]
    identity = LibraryIdentity(library_uuid=library.library_uuid, name=library.name, root_path=library.root_path)
    songs = [c.identity for c in db.library.list_songs_in_any_state([STATE_PROCESSED], library=identity)]
    picked = random.Random(11).sample(songs, n + 2)
    paths = [(song, f"{library.root_path.rstrip('/')}/{song.normalized_path}") for song in picked]
    audio = {path: load_audio_mono(path) for _, path in paths}

    def run(song, path):
        future: Future = Future()
        future.set_result(audio[path])
        return process_file_workflow(path, cfg, cache, db, song=song, audio=future)

    for song, path in paths[:2]:  # warm-up: model loads, kernel selection
        run(song, path)

    stage_ms: dict[str, list[float]] = defaultdict(list)
    captured: list[dict[str, float]] = []
    original_summary = process_file_module.build_timing_summary

    def capture(timings, elapsed_ms, heads_by_backbone):  # the workflow's own per-stage timings
        captured.append(dict(timings, total=elapsed_ms))
        return original_summary(timings, elapsed_ms, heads_by_backbone)

    process_file_module.build_timing_summary = capture
    profiler = cProfile.Profile()
    wall = []
    for song, path in paths[2:]:
        start = time.perf_counter()
        profiler.enable()
        result = run(song, path)
        profiler.disable()
        wall.append((time.perf_counter() - start) * 1000)
        assert result is not None
        for key, value in captured.pop().items():
            if not key.startswith("head_"):
                stage_ms[key].append(float(value))

    mean_wall = sum(wall) / len(wall)
    print(f"{n} songs: analysis {mean_wall:.0f} ms per song (wall, decode excluded)")
    print("\nworkflow stage timings, mean ms per song:")
    for key, values in sorted(stage_ms.items(), key=lambda kv: -sum(kv[1])):
        print(f"  {key:40s} {sum(values) / len(values):8.1f}")
    print("\ncProfile, top by cumulative time (ms per song):")
    stats = pstats.Stats(profiler)
    rows = []
    for (file, line, func), (_cc, _nc, tt, ct, _callers) in stats.stats.items():  # type: ignore[attr-defined]
        rows.append((ct, tt, f"{os.path.basename(file)}:{line} {func}"))
    for ct, tt, name in sorted(rows, reverse=True)[:40]:
        print(f"  {ct / n * 1000:8.1f} cum {tt / n * 1000:8.1f} own  {name[:110]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
