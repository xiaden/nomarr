"""Stand-ins for the vibe backfill process, so the supervisor can be tested without spawning anything.

A ``FakeChild`` runs a script on a thread and sends the same messages the real process sends (``SongDone``,
then one ``Final``) through a real pipe. ``Children`` is the child factory the service takes.
"""

from __future__ import annotations

import multiprocessing
import threading
import time
from typing import TYPE_CHECKING, Any

from nomarr.helpers.dataclasses.vector_dataclass import MissingVectors
from nomarr.helpers.time_helper import internal_s
from nomarr.services.workers.vibe_backfill_worker import Final, FinalKind, SongDone
from nomarr.workflows.processing.backfill_vibe_vectors_wf import VibeOutcome

if TYPE_CHECKING:
    from collections.abc import Callable, Collection

    from nomarr.helpers.dataclasses.vector_dataclass import SongToEmbed


def missing_counter(pending: list[SongToEmbed]) -> Callable[..., tuple[MissingVectors, ...]]:
    """Counts *pending* the way the repository does: per library, with the unreadable paths apart."""

    def count(_backbone: str, _tag: str, unreadable_paths: Collection[str] = ()) -> tuple[MissingVectors, ...]:
        by_library: dict[str, list[bool]] = {}
        for item in pending:
            by_library.setdefault(str(item.song.library.library_uuid), []).append(item.path in unreadable_paths)
        return tuple(MissingVectors(uuid, flags.count(False), flags.count(True)) for uuid, flags in by_library.items())

    return count


class FakeChild:
    """A backfill process that runs ``script(self)`` on a thread."""

    def __init__(
        self, script: Callable[[FakeChild], None], skip: Collection[str], stop: Any, events: list[str]
    ) -> None:
        self.skip = set(skip)
        self.stop = stop
        self.events = events
        self.exitcode: int | None = None
        self.terminated = False
        self.killed = False
        self.hard_stop = threading.Event()  # set by terminate/kill: a script that ignores ``stop`` ends on it
        self.receive, self._send = multiprocessing.Pipe(duplex=False)
        self._script = script
        self._thread = threading.Thread(target=self._run, daemon=True)

    def _run(self) -> None:
        try:
            self._script(self)
            self.exitcode = 0 if self.exitcode is None else self.exitcode
        finally:
            self.events.append("child ended")

    def start(self) -> None:
        self._thread.start()

    def send(self, message: SongDone | Final) -> None:
        self._send.send(message)

    def is_alive(self) -> bool:
        return self._thread.is_alive()

    def join(self, timeout: float | None = None) -> None:
        self._thread.join(timeout)

    def terminate(self) -> None:
        self.terminated = True
        self.hard_stop.set()

    def kill(self) -> None:
        self.killed = True
        self.hard_stop.set()

    def wait_for(self, condition: Callable[[], bool], seconds: float = 10.0) -> bool:
        deadline = internal_s().value + seconds
        while internal_s().value < deadline:
            if condition():
                return True
            time.sleep(0.005)
        return False


class Children:
    """A child factory: the n-th child started runs the n-th script (the last one repeats)."""

    def __init__(self, *scripts: Callable[[FakeChild], None]) -> None:
        self._scripts = list(scripts)
        self.started: list[FakeChild] = []
        self.events: list[str] = []

    def __call__(self, skip: Collection[str], stop: Any) -> tuple[FakeChild, Any]:
        script = self._scripts[min(len(self.started), len(self._scripts) - 1)]
        child = FakeChild(script, skip, stop, self.events)
        self.started.append(child)
        self.events.append("child started")
        child.start()
        return child, child.receive


def work_through(
    pending: list[SongToEmbed],
    unreadable: set[str] | None = None,
    *,
    gone: set[str] | None = None,
    after_song: Callable[[SongToEmbed], None] | None = None,
    end: FinalKind | None = FinalKind.FINISHED,
) -> Callable[[FakeChild], None]:
    """A script that deals with every song in *pending* that is not skipped, the way the real process does.

    A made song leaves *pending* (the process wrote its vector). Ends with the stop message when told to stop,
    otherwise with *end* (or without any last message when *end* is ``None``).
    """
    unreadable = unreadable if unreadable is not None else set()
    gone = gone if gone is not None else set()

    def script(child: FakeChild) -> None:
        for item in list(pending):
            if item.path in child.skip:
                continue
            if child.stop.is_set():
                child.send(Final(FinalKind.STOPPED))
                return
            if item.path in unreadable:
                child.send(SongDone(VibeOutcome.UNREADABLE, item.path))
            elif item.path in gone:
                child.send(SongDone(VibeOutcome.GONE, item.path))
            else:
                pending[:] = [p for p in pending if p.song != item.song]
                child.send(SongDone(VibeOutcome.MADE, item.path))
            if after_song is not None:
                after_song(item)
        if end is not None:
            child.send(Final(end))

    return script


def wait_until_told_to_stop(child: FakeChild, *, answer: bool = True) -> None:
    """A script that works until told to stop (or killed); with *answer* it then sends the stop message."""
    while not child.stop.is_set() and not child.hard_stop.is_set():
        time.sleep(0.005)
    if answer and not child.hard_stop.is_set():
        child.send(Final(FinalKind.STOPPED))
