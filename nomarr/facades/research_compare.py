"""Blind comparison: the same playlist with section similarity and without.

No human playlists or useful scrobbles exist to judge by, so the listener is the judge: a playlist made with
section embeddings against the same playlist without them.

Each trial picks a random seed song and backbone. One playlist ranks songs by today's
whole-song vector search (the cold-tier index Nomarr uses for similar tracks); the other
by section similarity (two-way weighted best match over the library's section index).
Both obey the same rules (see ``compare_comp``) and are shown as A and B in random order.
The mapping is kept server-side; the result stays hidden until the number of votes fixed
when the experiment started has been cast, or the experiment is revealed early (ends it).
"""

from __future__ import annotations

import logging
import random
import threading
import uuid
from typing import TYPE_CHECKING, Any

import numpy as np

from nomarr.components.library.tag_hydration_comp import hydrate_songs_with_metadata
from nomarr.components.ml.segmentation.ml_section_similarity_comp import SongSections
from nomarr.components.research.compare_comp import CHOICES, SIDES, capped_playlist, tally
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.time_helper import now_ms

if TYPE_CHECKING:
    from nomarr.persistence.db import Database
    from nomarr.services.section_index_svc import LoadedIndex, SectionIndexService

logger = logging.getLogger(__name__)

CANDIDATE_FACTOR = 8  # ranked songs considered per playlist slot, before the artist cap and repeats
CANDIDATE_RANGE = (150, 1000)  # whole-song search returns the full limit (pgvector iterative scan, ~0.2 s at 1000)
SEED_ATTEMPTS = 25
DEFAULTS = {"target_votes": 30, "length": 100, "artist_cap": 2}
LIMITS = {"target_votes": (10, 200), "length": (5, 100), "artist_cap": (1, 5)}
HISTORY_KEEP = 20


class CompareUnavailableError(RuntimeError):
    """No backbone has both a built section index and a searchable vector index."""


def _key(song: SongIdentity) -> list[str]:
    return [song.library.library_uuid, song.normalized_path]


def _song(key: list[str]) -> SongIdentity:
    return SongIdentity(library=LibraryIdentity(library_uuid=key[0]), normalized_path=key[1])


class CompareFacade:
    """Runs the blind playlist comparison experiment."""

    def __init__(self, db: Database, sections: SectionIndexService) -> None:
        self._db = db
        self._sections = sections
        self._lock = threading.Lock()
        self._random = random.Random()

    # ── index ────────────────────────────────────────────────────────

    def index_status(self) -> dict[str, Any]:
        return self._sections.status()

    def start_index_build(self) -> bool:
        return self._sections.start_build()

    # ── experiment state ─────────────────────────────────────────────

    def state(self) -> dict[str, Any]:
        """Settings, progress, the open trial (if any), and the result once it may be shown."""
        with self._lock:
            doc = self._doc()
            return self._view_state(doc)

    def new_experiment(self, settings: dict[str, int] | None = None) -> dict[str, Any]:
        """Close the current experiment (its result goes to history) and start another.

        Raises:
            ValueError: a setting is outside ``LIMITS``.

        """
        values = {**DEFAULTS, **(settings or {})}
        for name, (low, high) in LIMITS.items():
            if not isinstance(values[name], int) or not low <= values[name] <= high:
                msg = f"{name} must be a whole number from {low} to {high}"
                raise ValueError(msg)
        with self._lock:
            doc = self._doc()
            self._archive(doc)
            doc["experiment"] = {
                "id": uuid.uuid4().hex[:12],
                **{name: values[name] for name in DEFAULTS},
                "started_at_ms": now_ms().value,
                "revealed": False,
            }
            doc["trials"] = []
            self._db.app.set_compare_state(doc)
            return self._view_state(doc)

    def reveal(self) -> dict[str, Any]:
        """Show the result now. This ends the experiment: no more votes are taken."""
        with self._lock:
            doc = self._doc()
            doc["experiment"]["revealed"] = True
            self._db.app.set_compare_state(doc)
            return self._view_state(doc)

    # ── trials ───────────────────────────────────────────────────────

    def next_trial(self) -> dict[str, Any]:
        """The open trial, or a new one.

        Raises:
            CompareUnavailableError: nothing to compare with yet.
            RuntimeError: the experiment is finished; start a new one.

        """
        with self._lock:
            doc = self._doc()
            if self._finished(doc):
                msg = "This experiment is finished; start a new one"
                raise RuntimeError(msg)
            open_trial = next((t for t in doc["trials"] if t["vote"] is None), None)
            if open_trial is None:
                open_trial = self._make_trial(doc["experiment"])
                doc["trials"].append(open_trial)
                self._db.app.set_compare_state(doc)
            return self._view_trial(open_trial)

    def vote(self, trial_id: str, choice: str) -> dict[str, Any]:
        """Record which playlist fit the seed better.

        Raises:
            ValueError: ``choice`` is not one of a, b, same, skip.
            LookupError: no open trial with that id.
            RuntimeError: the experiment is finished.

        """
        if choice not in CHOICES:
            msg = f"Vote must be one of {', '.join(CHOICES)}"
            raise ValueError(msg)
        with self._lock:
            doc = self._doc()
            if self._finished(doc):
                msg = "This experiment is finished; start a new one"
                raise RuntimeError(msg)
            trial = next((t for t in doc["trials"] if t["id"] == trial_id and t["vote"] is None), None)
            if trial is None:
                msg = f"No open trial {trial_id}"
                raise LookupError(msg)
            trial["vote"] = choice
            trial["voted_at_ms"] = now_ms().value
            self._db.app.set_compare_state(doc)
            return self._view_state(doc)

    # ── internals ────────────────────────────────────────────────────

    def _doc(self) -> dict[str, Any]:
        doc = self._db.app.get_compare_state()
        if "experiment" not in doc:
            doc = {
                "experiment": {
                    "id": uuid.uuid4().hex[:12],
                    **DEFAULTS,
                    "started_at_ms": now_ms().value,
                    "revealed": False,
                },
                "trials": [],
                "history": [],
            }
        doc.setdefault("history", [])
        return doc

    @staticmethod
    def _votes(doc: dict[str, Any]) -> list[dict[str, Any]]:
        return [t for t in doc["trials"] if t["vote"] is not None]

    def _finished(self, doc: dict[str, Any]) -> bool:
        decided = [t for t in self._votes(doc) if t["vote"] != "skip"]
        return bool(doc["experiment"]["revealed"]) or len(decided) >= doc["experiment"]["target_votes"]

    def _result(self, doc: dict[str, Any]) -> dict[str, Any]:
        votes = self._votes(doc)

        def counted(rows: list[dict[str, Any]]) -> dict[str, Any]:
            t = tally([(r["vote"], r["sections_side"]) for r in rows])
            return {
                "sections": t.sections,
                "whole_song": t.whole_song,
                "same": t.same,
                "skipped": t.skipped,
                "p_value": t.p_value,
            }

        backbones = sorted({t["backbone"] for t in votes})
        return {
            "overall": counted(votes),
            "per_backbone": {b: counted([t for t in votes if t["backbone"] == b]) for b in backbones},
        }

    def _archive(self, doc: dict[str, Any]) -> None:
        # Only experiments with decided votes say anything; skips alone are not kept.
        if any(t["vote"] != "skip" for t in self._votes(doc)):
            doc["history"].insert(
                0,
                {
                    **{
                        k: doc["experiment"][k] for k in ("id", "target_votes", "length", "artist_cap", "started_at_ms")
                    },
                    "ended_at_ms": now_ms().value,
                    "revealed_early": bool(doc["experiment"]["revealed"])
                    and len([t for t in self._votes(doc) if t["vote"] != "skip"]) < doc["experiment"]["target_votes"],
                    "result": self._result(doc),
                },
            )
            del doc["history"][HISTORY_KEEP:]

    def _view_state(self, doc: dict[str, Any]) -> dict[str, Any]:
        experiment = doc["experiment"]
        votes = self._votes(doc)
        decided = [t for t in votes if t["vote"] != "skip"]
        finished = self._finished(doc)
        open_trial = next((t for t in doc["trials"] if t["vote"] is None), None)
        return {
            "experiment": {
                **{
                    k: experiment[k]
                    for k in ("id", "target_votes", "length", "artist_cap", "started_at_ms", "revealed")
                },
                "votes": len(decided),
                "skipped": len(votes) - len(decided),
                "finished": finished,
            },
            "open_trial_id": open_trial["id"] if open_trial and not finished else None,
            "result": self._result(doc) if finished else None,
            "history": doc["history"],
        }

    def _usable(self) -> list[tuple[str, LoadedIndex]]:
        usable = []
        for row in self._sections.status()["backbones"]:
            loaded = self._sections.get(row["backbone"]) if row["ready"] else None
            if loaded is not None and self._db.ml.has_vector_index(row["backbone"]):
                usable.append((row["backbone"], loaded))
        return usable

    def _make_trial(self, experiment: dict[str, Any]) -> dict[str, Any]:
        usable = self._usable()
        if not usable:
            msg = "Build the section index first (and promote vectors so whole-song search has an index)"
            raise CompareUnavailableError(msg)
        backbone, loaded = self._random.choice(usable)
        for _ in range(SEED_ATTEMPTS):
            seed = self._random.choice(loaded.keys)
            seed_vector = self._db.ml.get_song_vector(backbone, seed)
            if seed_vector is not None:
                break
        else:
            msg = f"No song with both sections and a searchable {backbone} vector was found"
            raise CompareUnavailableError(msg)

        candidates = min(max(experiment["length"] * CANDIDATE_FACTOR, CANDIDATE_RANGE[0]), CANDIDATE_RANGE[1])
        # without sections: today's whole-song vector search
        whole = [m.song for m in self._db.ml.search_similar_vectors(backbone, seed_vector.vector, limit=candidates)]
        # with sections: two-way weighted best match against every song's sections
        i = loaded.position[seed]
        lo, hi = int(loaded.index.offsets[i]), int(loaded.index.offsets[i + 1])
        seed_sections = SongSections(
            loaded.index.vectors[lo:hi].astype(np.float32), loaded.index.weights[lo:hi].astype(np.float32)
        )
        scores = loaded.index.scores(seed_sections)
        top = np.argpartition(-scores, min(candidates, scores.size - 1))[:candidates]
        sectioned = [loaded.keys[j] for j in top[np.argsort(-scores[top])]]

        meta = self._metadata([seed, *whole, *sectioned])

        def named(songs: list[SongIdentity]) -> list[tuple[SongIdentity, str, str]]:
            return [(s, str(meta.get(s, {}).get("artist", "")), str(meta.get(s, {}).get("title", ""))) for s in songs]

        seed_meta = meta.get(seed, {})
        recording = (str(seed_meta.get("artist", "")), str(seed_meta.get("title", "")))
        length, cap = experiment["length"], experiment["artist_cap"]
        lists = {
            name: capped_playlist(
                named(ranked), length=length, artist_cap=cap, exclude=seed, exclude_recording=recording
            )
            for name, ranked in (("whole", whole), ("sections", sectioned))
        }
        shared = min(len(lists["whole"]), len(lists["sections"]))  # both sides always the same length
        sections_side = self._random.choice(SIDES)
        other = "b" if sections_side == "a" else "a"
        return {
            "id": uuid.uuid4().hex[:12],
            "backbone": backbone,
            "seed": _key(seed),
            sections_side: [_key(s) for s in lists["sections"][:shared]],
            other: [_key(s) for s in lists["whole"][:shared]],
            "sections_side": sections_side,
            "vote": None,
            "created_at_ms": now_ms().value,
            "voted_at_ms": None,
        }

    def _metadata(self, songs: list[SongIdentity]) -> dict[SongIdentity, dict[str, Any]]:
        unique = list(dict.fromkeys(songs))
        found = self._db.library.list_songs_by_identity(unique)
        if len(found) != len(unique):  # some did not resolve: pair them one by one instead
            pairs = [(s, self._db.library.get_song(s)) for s in unique]
            unique = [s for s, row in pairs if row is not None]
            found = [row for _, row in pairs if row is not None]
        hydrated = hydrate_songs_with_metadata(self._db, found, unique)
        return {song: dict(h.metadata) for song, h in zip(unique, hydrated, strict=True)}

    def _view_trial(self, trial: dict[str, Any]) -> dict[str, Any]:
        """The trial as the listener sees it: seed and lists A and B, with no hint of method."""
        everything = [_song(trial["seed"]), *(_song(k) for k in trial["a"]), *(_song(k) for k in trial["b"])]
        meta = self._metadata(everything)

        def card(key: list[str]) -> dict[str, Any]:
            song = _song(key)
            m = meta.get(song, {})
            return {
                "song": song,
                "title": str(m.get("title", "")) or song.normalized_path.rsplit("/", 1)[-1],
                "artist": str(m.get("artist", "")),
                "album": str(m.get("album", "")),
            }

        return {
            "id": trial["id"],
            "seed": card(trial["seed"]),
            "a": [card(k) for k in trial["a"]],
            "b": [card(k) for k in trial["b"]],
        }
