"""Where a song's database write goes: per step, per SQL statement kind, and cProfile.

Times ``_execute_deferred_writes``, the worker's write for one analysed song, against the research database,
where the write thread was measured at 350-870 ms per song.

It WRITES: each picked song is re-analysed and its results replaced (the same models give
the same results) and sent back to calibration. Run calibration apply afterwards.
Run in the app image with the GPU, on the research stack's network:
    docker run --rm --device nvidia.com/gpu=all --network nomarr-research_default \
        -e PG_DATABASE_URL=postgresql+psycopg2://nomarr:nomarr@pg:5432/nomarr \
        --entrypoint python3 -w /app -v $MUSIC:/music:ro -v $PWD/scripts:/s:ro nomarr-dev:local \
        /s/diagnostics/write_profile.py [songs]
"""

from __future__ import annotations

import cProfile
import logging
import os
import pstats
import random
import re
import sys
import time
from collections import defaultdict
from concurrent.futures import Future

from sqlalchemy import event

import nomarr.services.workers.discovery_worker as worker_module
from nomarr.components.ml.audio.ml_audio_comp import load_audio_mono
from nomarr.components.ml.onnx.ml_cache import ONNXModelCache
from nomarr.helpers.constants.file_states import STATE_PROCESSED
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity
from nomarr.persistence.db import Database
from nomarr.services.config_svc import ConfigService
from nomarr.workflows.processing.process_file_wf import process_file_workflow

logging.basicConfig(level=logging.ERROR)

_KIND = re.compile(
    r"^\s*(SELECT|INSERT INTO|UPDATE|DELETE FROM|SAVEPOINT|RELEASE SAVEPOINT|ROLLBACK|COMMIT)\s*(\w+)?", re.IGNORECASE
)


def _kind(statement: str) -> str:
    match = _KIND.match(statement)
    if not match:
        return statement.split(None, 1)[0][:20]
    verb = match.group(1).split()[0].upper()
    if verb in ("SAVEPOINT", "RELEASE", "ROLLBACK", "COMMIT"):
        return verb
    table = match.group(2) or ""
    if verb == "SELECT":
        found = re.search(r"\bFROM\s+(\w+)", statement, re.IGNORECASE)
        table = found.group(1) if found else "?"
    return f"{verb} {table}"


def main() -> int:
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    cfg = ConfigService().make_processor_config()
    db = Database(url=os.environ["PG_DATABASE_URL"])
    cache = ONNXModelCache.create(cfg.models_dir, "gpu", db=db)
    cache.warm = True
    library = db.library.list_libraries()[0]
    identity = LibraryIdentity(library_uuid=library.library_uuid, name=library.name, root_path=library.root_path)
    songs = [c.identity for c in db.library.list_songs_in_any_state([STATE_PROCESSED], library=identity)]
    picked = random.Random(23).sample(songs, n + 2)
    paths = [(song, f"{library.root_path.rstrip('/')}/{song.normalized_path}") for song in picked]

    results = []
    for song, path in paths:
        future: Future = Future()
        future.set_result(load_audio_mono(path))
        result = process_file_workflow(path, cfg, cache, db, song=song, audio=future)
        assert result is not None and result.deferred_writes is not None
        results.append(result.deferred_writes)
    engine = db._scoped.get_bind()
    statements: list[tuple[str, float]] = []
    started: dict[int, float] = {}

    @event.listens_for(engine, "before_cursor_execute")
    def _before(_conn, cursor, *_args) -> None:
        started[id(cursor)] = time.perf_counter()

    @event.listens_for(engine, "after_cursor_execute")
    def _after(_conn, cursor, statement, *_args) -> None:
        statements.append((_kind(statement), (time.perf_counter() - started.pop(id(cursor))) * 1000))

    # Time each named step the write calls (the worker imports them inside the function).
    steps: dict[str, list[float]] = defaultdict(list)
    targets = {
        "save_song_tags": ("nomarr.components.library.song_sync_comp", "save_song_tags"),
        "set_chromaprint": ("nomarr.components.library.library_song_mutation_comp", "set_chromaprint"),
        "transition_song_state": ("nomarr.components.library.library_song_state_comp", "transition_song_state"),
        "release_claim": ("nomarr.components.workers.worker_discovery_comp", "release_claim"),
    }
    import importlib

    for label, (module_name, attr) in targets.items():
        module = importlib.import_module(module_name)
        original = getattr(module, attr)

        def timed(*args, _original=original, _label=label, **kwargs):
            t = time.perf_counter()
            try:
                return _original(*args, **kwargs)
            finally:
                steps[_label].append((time.perf_counter() - t) * 1000)

        setattr(module, attr, timed)
    original_replace = db.ml.replace_song_analysis_results

    def timed_replace(*args, **kwargs):
        t = time.perf_counter()
        try:
            return original_replace(*args, **kwargs)
        finally:
            steps["replace_song_analysis_results"].append((time.perf_counter() - t) * 1000)

    db.ml.replace_song_analysis_results = timed_replace
    original_tagged = worker_module.update_last_tagged_at

    def timed_tagged(*args, **kwargs):
        t = time.perf_counter()
        try:
            return original_tagged(*args, **kwargs)
        finally:
            steps["update_last_tagged_at"].append((time.perf_counter() - t) * 1000)

    worker_module.update_last_tagged_at = timed_tagged

    for writes in results[:2]:  # warm-up: connection, statement caches
        worker_module._execute_deferred_writes(db, writes, "profile")
    statements.clear()
    steps.clear()

    profiler = cProfile.Profile()
    wall = []
    for writes in results[2:]:
        t = time.perf_counter()
        profiler.enable()
        worker_module._execute_deferred_writes(db, writes, "profile")
        profiler.disable()
        wall.append((time.perf_counter() - t) * 1000)

    wall.sort()
    print(f"{n} songs: write {sum(wall) / n:.0f} ms mean, p50 {wall[n // 2]:.0f}, max {wall[-1]:.0f} ms")
    print("\nsteps, mean ms per song (calls per song):")
    for label, values in sorted(steps.items(), key=lambda kv: -sum(kv[1])):
        print(f"  {label:34s} {sum(values) / n:8.1f}   ({len(values) / n:.0f})")
    by_kind: dict[str, list[float]] = defaultdict(list)
    for kind, ms in statements:
        by_kind[kind].append(ms)
    total_sql = sum(ms for _, ms in statements)
    print(
        f"\nSQL: {len(statements) / n:.0f} statements, {total_sql / n:.1f} ms per song; by kind (ms per song, count):"
    )
    for kind, values in sorted(by_kind.items(), key=lambda kv: -sum(kv[1]))[:25]:
        print(f"  {kind:42s} {sum(values) / n:8.1f}   ({len(values) / n:.1f})")
    print("\ncProfile, top by own time (ms per song):")
    stats = pstats.Stats(profiler)
    rows = [
        (tt, ct, f"{os.path.basename(file)}:{line} {func}")
        for (file, line, func), (_cc, _nc, tt, ct, _callers) in stats.stats.items()  # type: ignore[attr-defined]
    ]
    for tt, ct, name in sorted(rows, reverse=True)[:25]:
        print(f"  {tt / n * 1000:8.1f} own {ct / n * 1000:8.1f} cum  {name[:100]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
