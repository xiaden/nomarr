"""Mood duels: does mood read section by section beat mood read over the whole song?

Whole-song and section embeddings are near equal, so segments are only better if the segmented head scores
tell songs apart; and playlists for the Navidrome plugin are made by mood. Two kinds of duel:

- ``unseeded``: "Which fits a {mood} playlist better?" Whole-song ranks songs by their
  whole-song score for the mood; sections rank them by their share of the song in the mood
  (the ``nom:share-*`` reading; ties broken by the whole-song score).
- ``seeded``: "Which fits a {mood} playlist built from this seed?" The seed is in the mood by
  both readings; candidates are songs in the mood by either reading. Whole-song ranks them
  by how closely their whole-song mood profile leans like the seed's; sections by two-way
  best match of their sections' mood profiles with the seed's ("has a most similar
  representation of happy between two songs ... done for the mood scores instead").

Each duel draws its kind, mood and kind of pick (``top``/``outlier``, as in Duels) at random
and stores them; A and B are the two methods' picks in random order, never shown. One
question per duel: A, B, both fit, or neither fits. Tallied overall and per kind, mood and
pick, hidden until the target or an early reveal.
"""

from __future__ import annotations

import logging
import random
import threading
import uuid
from typing import TYPE_CHECKING, Any

import numpy as np

from nomarr.components.ml.segmentation.ml_mood_index_comp import PLAYLIST_MOODS
from nomarr.components.ml.segmentation.ml_section_similarity_comp import SongSections
from nomarr.components.research.compare_comp import SIDES, tally
from nomarr.components.research.duel_comp import pick_duel, pick_top_duel
from nomarr.facades.research_rankings import ResearchUnavailableError, key_song, song_key, song_metadata, songs_exist
from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity
from nomarr.helpers.time_helper import now_ms

if TYPE_CHECKING:
    from nomarr.components.ml.segmentation.ml_mood_index_comp import MoodIndex
    from nomarr.persistence.db import Database
    from nomarr.services.section_index_svc import SectionIndexService

logger = logging.getLogger(__name__)

# Paused: both kinds rest on the share's unvalidated 0.75 cut-off (the unseeded pick is the share's; seeded
# seeds and candidates are filtered by it), so votes would test the share tag, not segmentation. To be
# redesigned on raw section scores.
PAUSED = (
    "Mood duels are paused: they read mood through the share's cut-off, which is itself being decided. "
    "They will return rebuilt on raw section scores."
)
KINDS = ("unseeded", "seeded")
MODES = ("top", "outlier")
DEPTH = 1000
TOP = 25
TOP_DEPTH = 100
IN_MOOD_SHARE = 0.5  # a song is "in" a mood by share when at least half of it is
PICK_ATTEMPTS = 8
ANSWERS = ("a", "b", "both", "neither")
DEFAULTS = {"target_votes": 75}
LIMITS = {"target_votes": (20, 500)}
HISTORY_KEEP = 20
_NOBODY = SongIdentity(library=LibraryIdentity(library_uuid="-"), normalized_path="-")  # excluded seed when unseeded


def _norm(text: str) -> str:
    return " ".join(text.casefold().split())


def unseeded_rankings(mood: MoodIndex, dim: int, depth: int) -> tuple[list[int], list[int]]:
    """Song positions best first for one mood: ``(by sections' share, by whole-song score)``."""
    whole = mood.whole[:, dim].astype(np.float64)
    share = mood.share[:, dim].astype(np.float64) + 1e-3 * whole  # ties broken by the whole-song score
    return [int(i) for i in np.argsort(-share)[:depth]], [int(i) for i in np.argsort(-whole)[:depth]]


def in_mood(mood: MoodIndex, dim: int) -> tuple[np.ndarray, np.ndarray]:
    """Per song: in the mood by its whole-song score, and by its share."""
    return mood.whole[:, dim] >= mood.cutoff[dim], mood.share[:, dim] >= IN_MOOD_SHARE


def seeded_rankings(mood: MoodIndex, seed: int, pool: np.ndarray, depth: int) -> tuple[list[int], list[int]]:
    """Pool positions best first by likeness to the seed: ``(by section profiles, by whole profile)``."""
    candidates = np.flatnonzero(pool)
    whole = mood.whole_profiles[candidates] @ mood.whole_profiles[seed]
    index = mood.profiles
    lo, hi = int(index.offsets[seed]), int(index.offsets[seed + 1])
    sections = index.scores(
        SongSections(index.vectors[lo:hi].astype(np.float32), index.weights[lo:hi].astype(np.float32))
    )[candidates]
    by = lambda values: [int(candidates[i]) for i in np.argsort(-values)[:depth]]  # noqa: E731
    return by(sections), by(whole)


class MoodDuelFacade:
    """Runs the blind mood duel experiment."""

    def __init__(self, db: Database, sections: SectionIndexService) -> None:
        self._db = db
        self._sections = sections
        self._lock = threading.Lock()
        self._random = random.Random()

    # ── experiment ───────────────────────────────────────────────────

    def index_status(self) -> dict[str, Any]:
        status = self._sections.status()["build"]
        return {**self._sections.mood_status(), "build": status}

    def start_index_build(self) -> bool:
        """Build only the mood index (the section indexes are left as they are)."""
        return self._sections.start_build(moods_only=True)

    def state(self) -> dict[str, Any]:
        with self._lock:
            return self._view_state(self._doc())

    def clear(self) -> None:
        """Delete every experiment and its history; the next visit starts a fresh one."""
        with self._lock:
            self._db.app.clear_mood_duel_state()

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
            doc["experiment"] = self._fresh_experiment(values)
            doc["duels"] = []
            self._db.app.set_mood_duel_state(doc)
            return self._view_state(doc)

    def reveal(self) -> dict[str, Any]:
        with self._lock:
            doc = self._doc()
            doc["experiment"]["revealed"] = True
            self._db.app.set_mood_duel_state(doc)
            return self._view_state(doc)

    # ── duels ────────────────────────────────────────────────────────

    def next_duel(self) -> dict[str, Any]:
        """The open duel, or a new one. An open duel whose songs are gone is replaced.

        Raises:
            ResearchUnavailableError: no mood index yet.
            RuntimeError: the experiment is finished; start a new one.

        """
        if PAUSED:
            raise ResearchUnavailableError(PAUSED)
        with self._lock:
            doc = self._doc()
            if self._finished(doc):
                msg = "This experiment is finished; start a new one"
                raise RuntimeError(msg)
            open_duel = next((d for d in doc["duels"] if d["answer"] is None and not d["skipped"]), None)
            if open_duel is not None:
                keys = [open_duel["a"], open_duel["b"]] + ([open_duel["seed"]] if open_duel["seed"] else [])
                if not songs_exist(self._db, [key_song(k) for k in keys]):
                    logger.info("Moods: replacing open duel %s, its songs are no longer in a library", open_duel["id"])
                    doc["duels"].remove(open_duel)
                    open_duel = None
            if open_duel is None:
                open_duel = self._make_duel()
                doc["duels"].append(open_duel)
                self._db.app.set_mood_duel_state(doc)
            return self._view_duel(open_duel)

    def vote(self, duel_id: str, answer: str | None, *, skip: bool = False) -> dict[str, Any]:
        """Answer the open duel (a, b, both, neither), or skip it.

        Raises:
            ValueError: the answer is not one of a, b, both, neither.
            LookupError: no open duel with that id.
            RuntimeError: the experiment is finished.

        """
        if not skip and answer not in ANSWERS:
            msg = f"The answer must be one of {', '.join(ANSWERS)}"
            raise ValueError(msg)
        with self._lock:
            doc = self._doc()
            if self._finished(doc):
                msg = "This experiment is finished; start a new one"
                raise RuntimeError(msg)
            duel = next(
                (d for d in doc["duels"] if d["id"] == duel_id and d["answer"] is None and not d["skipped"]), None
            )
            if duel is None:
                msg = f"No open duel {duel_id}"
                raise LookupError(msg)
            duel["skipped"] = skip
            duel["answer"] = None if skip else answer
            duel["voted_at_ms"] = now_ms().value
            self._db.app.set_mood_duel_state(doc)
            return self._view_state(doc)

    # ── internals ────────────────────────────────────────────────────

    @staticmethod
    def _fresh_experiment(values: dict[str, int]) -> dict[str, Any]:
        return {"id": uuid.uuid4().hex[:12], **values, "started_at_ms": now_ms().value, "revealed": False}

    def _doc(self) -> dict[str, Any]:
        doc = self._db.app.get_mood_duel_state()
        if "experiment" not in doc:
            doc = {"experiment": self._fresh_experiment(dict(DEFAULTS)), "duels": [], "history": []}
        doc.setdefault("history", [])
        return doc

    @staticmethod
    def _decided(doc: dict[str, Any]) -> list[dict[str, Any]]:
        return [d for d in doc["duels"] if d["answer"] is not None]

    def _finished(self, doc: dict[str, Any]) -> bool:
        return bool(doc["experiment"]["revealed"]) or len(self._decided(doc)) >= doc["experiment"]["target_votes"]

    def _result(self, doc: dict[str, Any]) -> dict[str, Any]:
        decided = self._decided(doc)
        skipped = sum(1 for d in doc["duels"] if d["skipped"])

        def counted(rows: list[dict[str, Any]]) -> dict[str, Any]:
            answers = [r["answer"] for r in rows]
            t = tally(
                [
                    ("same" if a in ("both", "neither") else a, r["sections_side"])
                    for a, r in zip(answers, rows, strict=True)
                ]
            )
            return {
                "sections": t.sections,
                "whole_song": t.whole_song,
                "both_fit": answers.count("both"),
                "neither_fits": answers.count("neither"),
                "skipped": skipped,
                "p_value": t.p_value,
            }

        def split(field: str, values: tuple[str, ...]) -> dict[str, Any]:
            return {
                v: counted([d for d in decided if d[field] == v]) for v in values if any(d[field] == v for d in decided)
            }

        return {
            "overall": counted(decided),
            "per_kind": split("kind", KINDS),
            "per_mood": split("mood", PLAYLIST_MOODS),
            "per_mode": split("mode", MODES),
        }

    def _archive(self, doc: dict[str, Any]) -> None:
        decided = self._decided(doc)
        if not decided:
            return
        doc["history"].insert(
            0,
            {
                **{k: doc["experiment"][k] for k in ("id", "target_votes", "started_at_ms")},
                "ended_at_ms": now_ms().value,
                "revealed_early": bool(doc["experiment"]["revealed"])
                and len(decided) < doc["experiment"]["target_votes"],
                "result": self._result(doc),
            },
        )
        del doc["history"][HISTORY_KEEP:]

    def _view_state(self, doc: dict[str, Any]) -> dict[str, Any]:
        experiment = doc["experiment"]
        finished = self._finished(doc)
        open_duel = next((d for d in doc["duels"] if d["answer"] is None and not d["skipped"]), None)
        return {
            "experiment": {
                **{k: experiment[k] for k in ("id", "target_votes", "started_at_ms", "revealed")},
                "votes": len(self._decided(doc)),
                "skipped": sum(1 for d in doc["duels"] if d["skipped"]),
                "finished": finished,
            },
            "open_duel_id": open_duel["id"] if open_duel and not finished else None,
            "result": self._result(doc) if finished else None,
            "history": doc["history"],
        }

    def _make_duel(self) -> dict[str, Any]:
        index = self._sections.get_mood()
        if index is None or not index.keys:
            msg = "Build the section index first (it builds the mood index too)"
            raise ResearchUnavailableError(msg)
        for _ in range(PICK_ATTEMPTS):
            kind, mood_name, mode = (
                self._random.choice(KINDS),
                self._random.choice(PLAYLIST_MOODS),
                self._random.choice(MODES),
            )
            dim = index.dim(mood_name)
            seed: int | None = None
            if kind == "unseeded":
                by_sections, by_whole = unseeded_rankings(index, dim, DEPTH)
            else:
                by_score, by_share = in_mood(index, dim)
                seeds = np.flatnonzero(by_score & by_share)
                if seeds.size == 0:
                    continue
                seed = int(self._random.choice(seeds.tolist()))
                by_sections, by_whole = seeded_rankings(index, seed, by_score | by_share, DEPTH)
            sections_songs = [index.keys[i] for i in by_sections]
            whole_songs = [index.keys[i] for i in by_whole]
            seed_song = index.keys[seed] if seed is not None else _NOBODY
            meta = song_metadata(self._db, [*sections_songs, *whole_songs] + ([seed_song] if seed is not None else []))

            def recording(song: SongIdentity, meta: dict[SongIdentity, dict[str, Any]] = meta) -> tuple[str, str]:
                m = meta.get(song, {})
                return _norm(str(m.get("artist", ""))), _norm(str(m.get("title", "")))

            picks = (
                pick_top_duel(sections_songs, whole_songs, exclude=seed_song, recording=recording, depth=TOP_DEPTH)
                if mode == "top"
                else pick_duel(sections_songs, whole_songs, exclude=seed_song, recording=recording, top=TOP)
            )
            if picks is None:
                continue
            by_sec, by_wh = picks
            sections_side = self._random.choice(SIDES)
            other = "b" if sections_side == "a" else "a"
            return {
                "id": uuid.uuid4().hex[:12],
                "kind": kind,
                "mood": mood_name,
                "mode": mode,
                "seed": song_key(seed_song) if seed is not None else None,
                sections_side: song_key(by_sec.song),
                other: song_key(by_wh.song),
                "sections_side": sections_side,
                "ranks": {
                    "sections_pick": [by_sec.rank_by_picker, by_sec.rank_by_other],
                    "whole_pick": [by_wh.rank_by_picker, by_wh.rank_by_other],
                },
                "answer": None,
                "skipped": False,
                "created_at_ms": now_ms().value,
                "voted_at_ms": None,
            }
        msg = "Could not find a mood duel where the two readings pick different songs"
        raise ResearchUnavailableError(msg)

    def _view_duel(self, duel: dict[str, Any]) -> dict[str, Any]:
        """What the listener sees: kind, mood, the seed (seeded only), A and B; no method."""
        keys = [k for k in (duel["seed"], duel["a"], duel["b"]) if k]
        songs = [key_song(k) for k in keys]
        meta = song_metadata(self._db, songs)

        def card(song: SongIdentity) -> dict[str, Any]:
            m = meta.get(song, {})
            return {
                "song": song,
                "title": str(m.get("title", "")) or song.normalized_path.rsplit("/", 1)[-1],
                "artist": str(m.get("artist", "")),
                "album": str(m.get("album", "")),
            }

        return {
            "id": duel["id"],
            "kind": duel["kind"],
            "mood": duel["mood"],
            "seed": card(key_song(duel["seed"])) if duel["seed"] else None,
            "a": card(key_song(duel["a"])),
            "b": card(key_song(duel["b"])),
        }
