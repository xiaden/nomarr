"""Mood mixes: songs with the same KIND of a mood, from the musicnn mood heads' internal reasons.

Reference: ``scripts/segmentation_research/mood_subspace_eval.py`` (beat ranking by the mood score alone
4x on Deezer mood playlists).

Each musicnn mood head is ``200 -> dense 100 + ReLU -> dense 2 -> softmax``. For a patch embedding ``e``:
``h = relu(e W1 + b1)``, ``v = W2[:, mood] - W2[:, not_mood]`` and the contribution vector ``c = h * v``
(100 numbers that sum, plus a bias, to the patch's mood logit): the head's reasons for its score.

Per song and mood the index keeps one patch's contribution direction, the MEDOID of the song's audible
patches: unit-normalise every ``c`` (zero stays zero), take the patch with the largest summed cosine
similarity to all of them (``argmax U @ U.sum(axis=0)``) and store that unit vector. Embeddings and
contribution vectors are NEVER averaged. A mix ranks candidates by the cosine between the seed's and
each candidate's medoid for the chosen mood.

The head weights are read from ``mood_head_weights.npz`` beside the heads (written by
``scripts/tools/extract_mood_head_weights.py``): the runtime has onnxruntime but not ``onnx``.
Cached as one uncompressed ``.npz`` that loads memory-mapped (``npz_member``).
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np

from nomarr.components.ml.inference.ml_embedding_stream_comp import stream_embeddings, stream_loudness_db
from nomarr.components.ml.segmentation.ml_mood_index_comp import _HEAD_OF, PLAYLIST_MOODS
from nomarr.components.ml.segmentation.ml_section_index_comp import processed_songs
from nomarr.components.ml.segmentation.ml_segmentation_comp import silence_mask
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.exceptions import OutdatedCacheError
from nomarr.helpers.npz_mmap_helper import npz_member, read_npz_meta
from nomarr.helpers.time_helper import now_ms

if TYPE_CHECKING:
    from collections.abc import Callable

    from nomarr.persistence.db import Database

MOODS: tuple[str, ...] = PLAYLIST_MOODS
SUBSPACE_FORMAT = 2  # 2: song paths live in the JSON meta (no pickled array); a format-1 file is rebuilt
UNITS = 100
WEIGHTS_FILE = "mood_head_weights.npz"
BACKBONE = "musicnn"


def mood_subspace_file(cache_dir: Path) -> Path:
    """The cache file of the mood subspace index (it does not depend on a section threshold)."""
    return cache_dir / f"mood-subspace-{BACKBONE}.npz"


def weights_file(models_dir: str | Path) -> Path:
    """Where the extracted mood-head weights sit: beside the musicnn heads."""
    return Path(models_dir) / BACKBONE / "heads" / "softmax" / WEIGHTS_FILE


@dataclass(frozen=True)
class MoodHead:
    """One mood head's dense layers and which output is the mood."""

    w1: np.ndarray  # [200, 100]
    b1: np.ndarray  # [100]
    w2: np.ndarray  # [100, 2]
    b2: np.ndarray  # [2]
    mood_class: int

    def hidden(self, embeddings: np.ndarray) -> np.ndarray:
        """``relu(e W1 + b1)``, [patches, 100]."""
        hidden: np.ndarray = np.maximum(np.asarray(embeddings, dtype=np.float32) @ self.w1 + self.b1, 0.0)
        return hidden

    def contributions(self, embeddings: np.ndarray) -> np.ndarray:
        """Each patch's contribution vector ``c = h * v``, [patches, 100]."""
        j = self.mood_class
        contributions: np.ndarray = self.hidden(embeddings) * (self.w2[:, j] - self.w2[:, 1 - j])
        return contributions

    def probabilities(self, embeddings: np.ndarray) -> np.ndarray:
        """The head's softmax output [patches, 2] (for checking the weights against the ONNX file)."""
        logits = self.hidden(embeddings) @ self.w2 + self.b2
        logits = logits - logits.max(axis=1, keepdims=True)
        exp = np.exp(logits)
        probs: np.ndarray = exp / exp.sum(axis=1, keepdims=True)
        return probs


def load_mood_heads(path: Path) -> dict[str, MoodHead]:
    """The five mood heads from ``mood_head_weights.npz``. The mood's class is the one the share tags use."""
    with np.load(path) as data:
        return {
            mood: MoodHead(
                w1=data[f"{mood}:dense/kernel"].astype(np.float32),
                b1=data[f"{mood}:dense/bias"].astype(np.float32),
                w2=data[f"{mood}:dense_1/kernel"].astype(np.float32),
                b2=data[f"{mood}:dense_1/bias"].astype(np.float32),
                mood_class=_HEAD_OF[mood][1],
            )
            for mood in MOODS
        }


def medoid_unit(contributions: np.ndarray) -> np.ndarray:
    """The unit contribution vector most similar (summed cosine) to all the patches' own; never an average."""
    norm = np.linalg.norm(contributions, axis=1, keepdims=True)
    unit = np.divide(contributions, norm, out=np.zeros_like(contributions), where=norm > 0)
    medoid: np.ndarray = unit[int(np.argmax(unit @ unit.sum(axis=0)))]
    return medoid


def song_medoids(embeddings: np.ndarray, heads: dict[str, MoodHead]) -> np.ndarray:
    """``[5, 100]`` medoid unit vectors (in ``MOODS`` order) of a song's audible patch embeddings."""
    return np.stack([medoid_unit(heads[mood].contributions(embeddings)) for mood in MOODS])


@dataclass(frozen=True)
class MoodSubspaceIndex:
    """Every indexed song's medoid unit vector per mood, in ``keys`` order."""

    keys: list[SongIdentity]
    medoids: np.ndarray  # [songs, 5, 100] float16 (memory-mapped when loaded)
    built_at_ms: int
    # (stream count, newest stream write time) of the musicnn streams it was built from; None if the file records none.
    signature: tuple[int, int] | None = None
    position: dict[SongIdentity, int] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.position:
            self.position.update({key: i for i, key in enumerate(self.keys)})

    def scores(self, seed: int, mood: str) -> np.ndarray:
        """Cosine of the seed's medoid for *mood* with every song's, [songs] float32."""
        column = MOODS.index(mood)
        seed_vector = np.asarray(self.medoids[seed, column], dtype=np.float32)
        return np.asarray(self.medoids[:, column], dtype=np.float32) @ seed_vector


def build_mood_subspace_index(
    db: Database,
    models_dir: str,
    *,
    progress: Callable[[int, int], None] | None = None,
    should_stop: Callable[[], bool] | None = None,
) -> tuple[list[SongIdentity], np.ndarray]:
    """Medoids of every processed song's audible musicnn patches, one song's stream at a time.

    Songs without a musicnn stream or with nothing audible are left out. Returns ``(keys, medoids)``.
    """
    heads = load_mood_heads(weights_file(models_dir))
    songs = processed_songs(db)
    keys: list[SongIdentity] = []
    chunks: list[np.ndarray] = []
    batch: list[np.ndarray] = []
    for done, song in enumerate(songs, start=1):
        if should_stop is not None and should_stop():
            raise InterruptedError("Mood subspace index build cancelled")
        stream = db.ml.get_embedding_stream(song, BACKBONE)
        if stream is not None:
            audible = stream_embeddings(stream)[silence_mask(stream_loudness_db(stream))]
            if audible.shape[0]:
                keys.append(song)
                batch.append(song_medoids(audible, heads).astype(np.float16))
        if len(batch) >= 512:
            chunks.append(np.stack(batch))
            batch = []
        if progress is not None and (done % 250 == 0 or done == len(songs)):
            progress(done, len(songs))
    if batch:
        chunks.append(np.stack(batch))
    medoids = np.concatenate(chunks) if chunks else np.zeros((0, len(MOODS), UNITS), dtype=np.float16)
    return keys, medoids


def save_mood_subspace_index(
    path: Path, keys: list[SongIdentity], medoids: np.ndarray, signature: tuple[int, int] | None = None
) -> None:
    """Write the index atomically, uncompressed so the medoids can be memory-mapped on load."""
    path.parent.mkdir(parents=True, exist_ok=True)
    libraries = sorted({k.library.library_uuid for k in keys})
    library_ids = {uuid: i for i, uuid in enumerate(libraries)}
    meta = {
        "format": SUBSPACE_FORMAT,
        "moods": list(MOODS),
        "built_at_ms": now_ms().value,
        "libraries": libraries,
        "song_paths": [k.normalized_path for k in keys],
        "signature": list(signature) if signature is not None else None,
    }
    tmp = path.with_name(path.name + ".tmp.npz")
    np.savez(
        tmp,
        medoids=medoids.astype(np.float16),
        song_library=np.array([library_ids[k.library.library_uuid] for k in keys], dtype=np.int32),
        meta=np.array(json.dumps(meta)),
    )
    os.replace(tmp, path)


def is_current_mood_subspace_index(path: Path) -> bool:
    """Whether *path* is an index file :func:`load_mood_subspace_index` would accept (reads only its meta)."""
    meta = read_npz_meta(path)
    return meta is not None and meta.get("format") == SUBSPACE_FORMAT and tuple(meta.get("moods", ())) == MOODS


def load_mood_subspace_index(path: Path) -> MoodSubspaceIndex:
    """Read an index written by :func:`save_mood_subspace_index`; the medoids are memory-mapped.

    Raises:
        FileNotFoundError: no index at *path*.
        OutdatedCacheError: another format version or other moods (rebuild it).

    """
    with np.load(path, allow_pickle=False) as data:
        meta = json.loads(str(data["meta"]))
        if meta.get("format") != SUBSPACE_FORMAT or tuple(meta.get("moods", ())) != MOODS:
            msg = f"Mood subspace index {path.name} is from another version; rebuild it"
            raise OutdatedCacheError(msg)
        libraries = [LibraryIdentity(library_uuid=uuid) for uuid in meta["libraries"]]
        keys = [
            SongIdentity(library=libraries[int(lib)], normalized_path=str(p))
            for lib, p in zip(data["song_library"], meta["song_paths"], strict=True)
        ]
    recorded = meta.get("signature")
    return MoodSubspaceIndex(
        keys=keys,
        medoids=npz_member(path, "medoids"),
        built_at_ms=int(meta["built_at_ms"]),
        signature=(int(recorded[0]), int(recorded[1])) if recorded else None,
    )
