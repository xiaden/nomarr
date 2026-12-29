"""Fingerprint decoding in helper processes, so a crash in the native decoder costs one file.

Essentia is native code: a segfault in it cannot be caught and ends the process it runs in. The
application process therefore never decodes itself. It sends a path to a spawned helper and gets
back the fingerprint and duration, or an error.

Each call has a helper to itself, so a helper that dies names the file that killed it. Helpers are
reused after a successful decode, end themselves when idle, and end with the application.

This module is what a helper imports on start: keep its imports light.
"""

from __future__ import annotations

import faulthandler
import multiprocessing
import os
import sys
import threading
from typing import TYPE_CHECKING

from nomarr.components.ml.audio.ml_audio_comp import AudioLoadCrashError, load_audio_mono
from nomarr.components.ml.audio.ml_chromaprint_comp import compute_chromaprint
from nomarr.helpers.constants.move_detection import (
    FINGERPRINT_IDLE_SECONDS,
    FINGERPRINT_TIMEOUT_SECONDS,
    FINGERPRINT_WORKERS,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from multiprocessing.connection import Connection
    from multiprocessing.context import SpawnProcess

Fingerprint = tuple[str, float | None]


class DecodeProcessStartError(Exception):
    """No helper took the file. A fault of the installation, not of the file."""


def keep_essentia_out_of_this_process() -> None:
    """Make any later ``import essentia`` in this process fail; helpers and workers are unaffected.

    The application calls this at startup, so that decoding in it fails at once instead of
    working until the first file that crashes the decoder.
    """
    sys.modules["essentia"] = None  # type: ignore[assignment]


def fingerprint_file(path: str) -> Fingerprint:
    """Decode *path* at 16 kHz and give its chromaprint and the duration of the whole file."""
    try:
        result = load_audio_mono(path, target_sr=16000)
    except AudioLoadCrashError as exc:
        # Callers (tag writes after an outside change, move detection) treat RuntimeError as "no fingerprint".
        raise RuntimeError(str(exc)) from exc
    chromaprint = compute_chromaprint(result.waveform, result.sample_rate)
    return chromaprint, (result.duration if result.duration > 0 else None)


def _exit_with_parent() -> None:
    parent = multiprocessing.parent_process()
    if parent is not None:
        parent.join()
        os._exit(1)


def _serve(conn: Connection, decode: Callable[[str], Fingerprint], idle_seconds: float) -> None:
    """The helper: decode each path received, until none arrives for *idle_seconds*."""
    faulthandler.enable()
    threading.Thread(target=_exit_with_parent, daemon=True).start()
    while conn.poll(idle_seconds):
        try:
            path = conn.recv()
        except EOFError:
            return
        conn.send(None)  # taken: a death from here on is this file's doing
        try:
            conn.send((decode(path), None))
        except Exception as exc:
            conn.send((None, exc))


class DecodeProcesses:
    """Up to *size* helpers, each running *decode* on one path at a time."""

    def __init__(
        self,
        decode: Callable[[str], Fingerprint],
        *,
        size: int = FINGERPRINT_WORKERS,
        idle_seconds: float = FINGERPRINT_IDLE_SECONDS,
        timeout_seconds: float = FINGERPRINT_TIMEOUT_SECONDS,
    ) -> None:
        self._decode = decode
        self._idle_seconds = idle_seconds
        self._timeout_seconds = timeout_seconds
        self._slots = threading.BoundedSemaphore(size)
        self._lock = threading.Lock()
        self._idle: list[tuple[SpawnProcess, Connection]] = []

    def run(self, path: str) -> Fingerprint:
        """``decode(path)`` in a helper.

        Raises:
            RuntimeError: If the decoder crashed or hung on this file, or *decode* raised it.
            DecodeProcessStartError: If no helper could be started to take the file.
        """
        with self._slots:
            process, conn = self._helper_holding(path)
            reusable = False
            try:
                if not conn.poll(self._timeout_seconds):
                    msg = f"Decoding took over {self._timeout_seconds:g} s and was stopped: {path}"
                    raise RuntimeError(msg)
                try:
                    result, error = conn.recv()
                except (EOFError, OSError) as exc:
                    process.join(self._timeout_seconds)
                    msg = f"The audio decoder crashed (exit code {process.exitcode}) on: {path}"
                    raise RuntimeError(msg) from exc
                # A decoder that failed may have left the helper's memory damaged (the empty-FLAC crash
                # comes after the error), so such a helper is not given another file.
                reusable = error is None
            finally:
                if reusable:
                    with self._lock:
                        self._idle.append((process, conn))
                else:
                    _stop(process, conn)
        if error is not None:
            raise error
        return result  # type: ignore[no-any-return]

    def _helper_holding(self, path: str) -> tuple[SpawnProcess, Connection]:
        """A helper that has taken *path*.

        An idle helper may have ended just as the path was sent; that is not the file's fault,
        so the path goes to another one.
        """
        while True:
            with self._lock:
                helper = self._idle.pop() if self._idle else None
            process, conn = helper or self._start()
            try:
                conn.send(path)
                if conn.poll(self._timeout_seconds):
                    conn.recv()
                    return process, conn
            except EOFError, OSError:
                pass
            _stop(process, conn)
            if helper is None:
                msg = f"A decoding helper did not start (exit code {process.exitcode}); file not decoded: {path}"
                raise DecodeProcessStartError(msg)

    def _start(self) -> tuple[SpawnProcess, Connection]:
        context = multiprocessing.get_context("spawn")  # never fork: the application has threads
        ours, theirs = context.Pipe()
        process = context.Process(
            target=_serve, args=(theirs, self._decode, self._idle_seconds), name="fingerprint", daemon=True
        )
        process.start()
        theirs.close()  # so that the helper's death reads as end of file
        return process, ours


def _stop(process: SpawnProcess, conn: Connection) -> None:
    conn.close()
    process.kill()
    process.join()


fingerprint_processes = DecodeProcesses(fingerprint_file)
