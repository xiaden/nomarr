"""Both similarity rankings for one seed song, shared by Research -> Compare and Duels.

"Whole-song" is today's vector search over each song's single embedding (the cold-tier
index Nomarr uses for similar tracks). "Sections" is the two-way weighted best match of
the seed's sections against every song's sections (the library-wide section index).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import numpy as np

from nomarr.components.library.tag_hydration_comp import hydrate_songs_with_metadata
from nomarr.components.ml.segmentation.ml_section_similarity_comp import SongSections
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity

if TYPE_CHECKING:
    import random

    from nomarr.persistence.db import Database
    from nomarr.services.section_index_svc import LoadedIndex, SectionIndexService

SEED_ATTEMPTS = 25


class ResearchUnavailableError(RuntimeError):
    """No backbone has both a built section index and a searchable vector index."""


def song_key(song: SongIdentity) -> list[str]:
    """A song as stored in an experiment document."""
    return [song.library.library_uuid, song.normalized_path]


def key_song(key: list[str]) -> SongIdentity:
    """The song a stored key names."""
    return SongIdentity(library=LibraryIdentity(library_uuid=key[0]), normalized_path=key[1])


def usable_backbones(db: Database, sections: SectionIndexService) -> list[tuple[str, LoadedIndex]]:
    """Backbones with a loaded section index and a whole-song vector index."""
    usable = []
    for row in sections.status()["backbones"]:
        loaded = sections.get(row["backbone"]) if row["ready"] else None
        if loaded is not None and db.ml.has_vector_index(row["backbone"]):
            usable.append((row["backbone"], loaded))
    return usable


def pick_seed(
    db: Database, sections: SectionIndexService, rng: random.Random
) -> tuple[str, LoadedIndex, SongIdentity, Any]:
    """A random backbone and a seed song in both of its indexes: ``(backbone, index, seed, vector)``.

    Raises:
        ResearchUnavailableError: no backbone is usable, or no seed with a vector was found.

    """
    usable = usable_backbones(db, sections)
    if not usable:
        msg = "Build the section index first (and promote vectors so whole-song search has an index)"
        raise ResearchUnavailableError(msg)
    backbone, loaded = rng.choice(usable)
    for _ in range(SEED_ATTEMPTS):
        seed = rng.choice(loaded.keys)
        vector = db.ml.get_song_vector(backbone, seed)
        if vector is not None:
            return backbone, loaded, seed, vector
    msg = f"No song with both sections and a searchable {backbone} vector was found"
    raise ResearchUnavailableError(msg)


def whole_song_ranking(db: Database, backbone: str, vector: Any, limit: int) -> list[SongIdentity]:
    """The *limit* songs closest to the seed's whole-song vector, best first."""
    return [m.song for m in db.ml.search_similar_vectors(backbone, vector.vector, limit=limit)]


def section_scores(loaded: LoadedIndex, seed: SongIdentity) -> np.ndarray:
    """Section similarity of the seed to every song, in ``loaded.keys`` order."""
    i = loaded.position[seed]
    lo, hi = int(loaded.index.offsets[i]), int(loaded.index.offsets[i + 1])
    seed_sections = SongSections(
        loaded.index.vectors[lo:hi].astype(np.float32), loaded.index.weights[lo:hi].astype(np.float32)
    )
    return loaded.index.scores(seed_sections)


def section_scores_many(loaded: LoadedIndex, seeds: list[SongIdentity]) -> np.ndarray:
    """:func:`section_scores` for several seeds at once (``[len(seeds), songs]``), for evaluations."""
    rows = []
    for seed in seeds:
        i = loaded.position[seed]
        lo, hi = int(loaded.index.offsets[i]), int(loaded.index.offsets[i + 1])
        rows.append(
            SongSections(loaded.index.vectors[lo:hi].astype(np.float32), loaded.index.weights[lo:hi].astype(np.float32))
        )
    return loaded.index.scores_many(rows)


def section_ranking(loaded: LoadedIndex, scores: np.ndarray, limit: int) -> list[SongIdentity]:
    """The *limit* songs with the highest section scores, best first."""
    limit = min(limit, scores.size)
    top = np.argpartition(-scores, limit - 1)[:limit] if limit < scores.size else np.arange(scores.size)
    return [loaded.keys[j] for j in top[np.argsort(-scores[top])]]


def song_metadata(db: Database, songs: list[SongIdentity]) -> dict[SongIdentity, dict[str, Any]]:
    """Artist, title, album and other tags of each song that still exists."""
    unique = list(dict.fromkeys(songs))
    found = db.library.list_songs_by_identity(unique)
    if len(found) != len(unique):  # some did not resolve: pair them one by one instead
        pairs = [(s, db.library.get_song(s)) for s in unique]
        unique = [s for s, row in pairs if row is not None]
        found = [row for _, row in pairs if row is not None]
    hydrated = hydrate_songs_with_metadata(db, found, unique)
    return {song: dict(h.metadata) for song, h in zip(unique, hydrated, strict=True)}


def songs_exist(db: Database, songs: list[SongIdentity]) -> bool:
    """Whether every one of *songs* is still in a library."""
    unique = list(dict.fromkeys(songs))
    return len(db.library.list_songs_by_identity(unique)) == len(unique)
