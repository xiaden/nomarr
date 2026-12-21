"""Head-to-head duels: whole-song vs section similarity, one disagreement at a time.

Two whole playlists are too hard to call by ear, so the listener judges single songs taken from the places
where the two embeddings drift apart the most.

Each duel picks a random seed and backbone, ranks the library both ways and takes one pick
per method where they disagree. The kind of pick is chosen at random per duel and stored
with it ("we'd want outliers and high score not in others both as candidates. mixed
together"): ``outlier`` (``duel_comp.pick_duel``) or ``top`` (``duel_comp.pick_top_duel``).
The two picks are shown as A and B in random order; the mapping stays server-side. The
listener answers two questions: which sounds closer to the seed, and which they would rather
hear next: A, B, both fit, or neither fits ("you can't really compare bone thugs ... with
neffex and dirty heads"). Each question is tallied on its own (overall, per backbone, per
kind of pick) with an exact sign test over A/B answers, hidden until the number of answered
duels fixed at the start is reached or the experiment is revealed early (which ends it).
"""

from __future__ import annotations

import logging
import random
import threading
import uuid
from typing import TYPE_CHECKING, Any

from nomarr.components.research.compare_comp import SIDES, tally
from nomarr.components.research.duel_comp import pick_duel, pick_top_duel
from nomarr.facades.research_rankings import (
    ResearchUnavailableError,
    key_song,
    pick_seed,
    section_ranking,
    section_scores,
    song_key,
    song_metadata,
    songs_exist,
    whole_song_ranking,
)
from nomarr.helpers.time_helper import now_ms

if TYPE_CHECKING:
    from nomarr.helpers.dataclasses.song_command_dataclass import SongIdentity
    from nomarr.persistence.db import Database
    from nomarr.services.section_index_svc import SectionIndexService

logger = logging.getLogger(__name__)

DEPTH = 1000  # how far down each ranking a pick's rank by the other method is looked up
TOP = 25  # an outlier pick is among its own method's best TOP songs
TOP_DEPTH = 100  # a top pick is outside the other method's best TOP_DEPTH songs
MODES = ("top", "outlier")
PICK_ATTEMPTS = 5
ANSWERS = ("a", "b", "both", "neither")
TIES = ("both", "neither", "same")  # "same": the single tie answer before 2026-11-29
QUESTIONS = ("closer", "next")
DEFAULTS = {"target_votes": 75}
LIMITS = {"target_votes": (20, 500)}
HISTORY_KEEP = 20


def _norm(text: str) -> str:
    return " ".join(text.casefold().split())


class DuelFacade:
    """Runs the blind head-to-head duel experiment."""

    def __init__(self, db: Database, sections: SectionIndexService) -> None:
        self._db = db
        self._sections = sections
        self._lock = threading.Lock()
        self._random = random.Random()

    # ── experiment ───────────────────────────────────────────────────

    def state(self) -> dict[str, Any]:
        """Settings, progress, the open duel (if any), and the result once it may be shown."""
        with self._lock:
            return self._view_state(self._doc())

    def clear(self) -> None:
        """Delete every experiment and its history; the next visit starts a fresh one."""
        with self._lock:
            self._db.app.clear_duel_state()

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
            self._db.app.set_duel_state(doc)
            return self._view_state(doc)

    def reveal(self) -> dict[str, Any]:
        """Show the result now. This ends the experiment: no more votes are taken."""
        with self._lock:
            doc = self._doc()
            doc["experiment"]["revealed"] = True
            self._db.app.set_duel_state(doc)
            return self._view_state(doc)

    # ── duels ────────────────────────────────────────────────────────

    def next_duel(self) -> dict[str, Any]:
        """The open duel, or a new one. An open duel whose songs are gone is replaced.

        Raises:
            ResearchUnavailableError: nothing to compare with yet.
            RuntimeError: the experiment is finished; start a new one.

        """
        with self._lock:
            doc = self._doc()
            if self._finished(doc):
                msg = "This experiment is finished; start a new one"
                raise RuntimeError(msg)
            open_duel = next((d for d in doc["duels"] if not self._answered(d)), None)
            if open_duel is not None and not songs_exist(
                self._db, [key_song(k) for k in (open_duel["seed"], open_duel["a"], open_duel["b"])]
            ):
                logger.info("Duels: replacing open duel %s, its songs are no longer in a library", open_duel["id"])
                doc["duels"].remove(open_duel)
                open_duel = None
            if open_duel is None:
                open_duel = self._make_duel()
                doc["duels"].append(open_duel)
                self._db.app.set_duel_state(doc)
            return self._view_duel(open_duel)

    def vote(self, duel_id: str, closer: str | None, next_: str | None, *, skip: bool = False) -> dict[str, Any]:
        """Answer both questions for the open duel, or skip it.

        Raises:
            ValueError: an answer is not one of a, b, same (both are needed unless skipping).
            LookupError: no open duel with that id.
            RuntimeError: the experiment is finished.

        """
        if not skip and (closer not in ANSWERS or next_ not in ANSWERS):
            msg = f"Both answers must be one of {', '.join(ANSWERS)}"
            raise ValueError(msg)
        with self._lock:
            doc = self._doc()
            if self._finished(doc):
                msg = "This experiment is finished; start a new one"
                raise RuntimeError(msg)
            duel = next((d for d in doc["duels"] if d["id"] == duel_id and not self._answered(d)), None)
            if duel is None:
                msg = f"No open duel {duel_id}"
                raise LookupError(msg)
            duel["skipped"] = skip
            duel["closer"] = None if skip else closer
            duel["next"] = None if skip else next_
            duel["voted_at_ms"] = now_ms().value
            self._db.app.set_duel_state(doc)
            return self._view_state(doc)

    # ── internals ────────────────────────────────────────────────────

    def _fresh_experiment(self, values: dict[str, int]) -> dict[str, Any]:
        return {"id": uuid.uuid4().hex[:12], **values, "started_at_ms": now_ms().value, "revealed": False}

    def _doc(self) -> dict[str, Any]:
        doc = self._db.app.get_duel_state()
        if "experiment" not in doc:
            doc = {"experiment": self._fresh_experiment(dict(DEFAULTS)), "duels": [], "history": []}
        doc.setdefault("history", [])
        return doc

    @staticmethod
    def _answered(duel: dict[str, Any]) -> bool:
        return bool(duel.get("skipped")) or duel.get("closer") is not None

    def _decided(self, doc: dict[str, Any]) -> list[dict[str, Any]]:
        return [d for d in doc["duels"] if self._answered(d) and not d.get("skipped")]

    def _finished(self, doc: dict[str, Any]) -> bool:
        return bool(doc["experiment"]["revealed"]) or len(self._decided(doc)) >= doc["experiment"]["target_votes"]

    def _result(self, doc: dict[str, Any]) -> dict[str, Any]:
        decided = self._decided(doc)
        skipped = sum(1 for d in doc["duels"] if d.get("skipped"))

        def counted(rows: list[dict[str, Any]], question: str) -> dict[str, Any]:
            answers = [r[question] for r in rows]
            t = tally([("same" if a in TIES else a, r["sections_side"]) for a, r in zip(answers, rows, strict=True)])
            return {
                "sections": t.sections,
                "whole_song": t.whole_song,
                "both_fit": answers.count("both"),
                "neither_fits": answers.count("neither"),
                "same": answers.count("same"),
                "skipped": skipped,
                "p_value": t.p_value,
            }

        backbones = sorted({d["backbone"] for d in decided})
        modes = [m for m in MODES if any(d.get("mode", "outlier") == m for d in decided)]
        return {
            question: {
                "overall": counted(decided, question),
                "per_backbone": {b: counted([d for d in decided if d["backbone"] == b], question) for b in backbones},
                "per_mode": {
                    m: counted([d for d in decided if d.get("mode", "outlier") == m], question) for m in modes
                },
            }
            for question in QUESTIONS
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
        open_duel = next((d for d in doc["duels"] if not self._answered(d)), None)
        return {
            "experiment": {
                **{k: experiment[k] for k in ("id", "target_votes", "started_at_ms", "revealed")},
                "votes": len(self._decided(doc)),
                "skipped": sum(1 for d in doc["duels"] if d.get("skipped")),
                "finished": finished,
            },
            "open_duel_id": open_duel["id"] if open_duel and not finished else None,
            "result": self._result(doc) if finished else None,
            "history": doc["history"],
        }

    def _make_duel(self) -> dict[str, Any]:
        for _ in range(PICK_ATTEMPTS):
            backbone, loaded, seed, seed_vector = pick_seed(self._db, self._sections, self._random)
            whole = whole_song_ranking(self._db, backbone, seed_vector, DEPTH)
            sectioned = section_ranking(loaded, section_scores(loaded, seed), DEPTH)
            meta = song_metadata(self._db, [seed, *whole, *sectioned])

            def recording(song: SongIdentity, meta: dict[SongIdentity, dict[str, Any]] = meta) -> tuple[str, str]:
                m = meta.get(song, {})
                return _norm(str(m.get("artist", ""))), _norm(str(m.get("title", "")))

            mode = self._random.choice(MODES)
            picks = (
                pick_top_duel(sectioned, whole, exclude=seed, recording=recording, depth=TOP_DEPTH)
                if mode == "top"
                else pick_duel(sectioned, whole, exclude=seed, recording=recording, top=TOP)
            )
            if picks is None:
                continue
            by_sections, by_whole = picks
            sections_side = self._random.choice(SIDES)
            other = "b" if sections_side == "a" else "a"
            return {
                "id": uuid.uuid4().hex[:12],
                "backbone": backbone,
                "mode": mode,
                "seed": song_key(seed),
                sections_side: song_key(by_sections.song),
                other: song_key(by_whole.song),
                "sections_side": sections_side,
                "ranks": {
                    "sections_pick": [by_sections.rank_by_picker, by_sections.rank_by_other],
                    "whole_pick": [by_whole.rank_by_picker, by_whole.rank_by_other],
                },
                "closer": None,
                "next": None,
                "skipped": False,
                "created_at_ms": now_ms().value,
                "voted_at_ms": None,
            }
        msg = "Could not find a seed where the two methods pick different songs"
        raise ResearchUnavailableError(msg)

    def _view_duel(self, duel: dict[str, Any]) -> dict[str, Any]:
        """The duel as the listener sees it: the seed, A and B, with no hint of method."""
        songs = [key_song(duel[k]) for k in ("seed", "a", "b")]
        meta = song_metadata(self._db, songs)

        def card(song: SongIdentity) -> dict[str, Any]:
            m = meta.get(song, {})
            return {
                "song": song,
                "title": str(m.get("title", "")) or song.normalized_path.rsplit("/", 1)[-1],
                "artist": str(m.get("artist", "")),
                "album": str(m.get("album", "")),
            }

        return {"id": duel["id"], "seed": card(songs[0]), "a": card(songs[1]), "b": card(songs[2])}
