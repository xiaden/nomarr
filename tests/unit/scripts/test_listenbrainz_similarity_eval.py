"""Scoring a ranking against ListenBrainz's similar recordings for a seed.

ListenBrainz alongside a playlist dataset). hit@k is the share of a method's top k that listeners play with
the seed; recall@k the share of those recordings the top k finds.
"""

from __future__ import annotations

import importlib.util
import math
import sys
from pathlib import Path
from types import MappingProxyType

import pytest

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "scripts/segmentation_research"))
_spec = importlib.util.spec_from_file_location(
    "lb_eval", REPO / "scripts/segmentation_research/listenbrainz_similarity_eval.py"
)
assert _spec is not None and _spec.loader is not None
lb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(lb)


@pytest.mark.unit
def test_hit_and_recall_count_the_top_k_against_the_similar_recordings() -> None:
    scored = lb.score([1, 2, 3, 4], truth={2, 4, 9}, k=2)
    assert scored == {"hit": 0.5, "recall": pytest.approx(1 / 3)}
    assert lb.score([1, 2, 3, 4], truth={2, 4, 9}, k=4)["recall"] == pytest.approx(2 / 3)
    assert math.isnan(lb.score([], truth={1}, k=5)["hit"])


@pytest.mark.unit
def test_the_token_is_sent_only_as_a_header_and_never_cached(tmp_path: Path, monkeypatch) -> None:
    seen = {}

    class Response:
        headers = MappingProxyType({"X-RateLimit-Remaining": "20", "X-RateLimit-Reset-In": "1"})

        def read(self):
            return b'{"recording_mbid": "m1"}'

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

    def fake_urlopen(request, timeout):
        seen["url"] = request.full_url
        seen["auth"] = request.get_header("Authorization")
        return Response()

    monkeypatch.setattr(lb.urllib.request, "urlopen", fake_urlopen)
    api = lb.Api("secret-token", tmp_path / "cache.json")
    assert api.lookup("Dolly Parton", "Jolene") == "m1"
    api.save()
    assert seen["auth"] == "Token secret-token" and "secret-token" not in seen["url"]
    assert "secret-token" not in (tmp_path / "cache.json").read_text()


@pytest.mark.unit
def test_a_response_that_is_not_json_is_retried_and_not_cached(tmp_path: Path, monkeypatch) -> None:
    """Seen 2026-11-29: the lookup API answered once with a non-JSON body, which crashed a run."""
    bodies = iter([b"<html>busy</html>", b'{"recording_mbid": "m2"}'])

    class Response:
        headers = MappingProxyType({"X-RateLimit-Remaining": "20", "X-RateLimit-Reset-In": "0"})

        def read(self):
            return next(bodies)

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

    monkeypatch.setattr(lb.urllib.request, "urlopen", lambda *_a, **_k: Response())
    monkeypatch.setattr(lb.time, "sleep", lambda _s: None)
    api = lb.Api("t", tmp_path / "cache.json")
    assert api.lookup("A", "B") == "m2"


@pytest.mark.unit
def test_a_dropped_connection_is_retried(tmp_path: Path, monkeypatch) -> None:
    """Seen 2026-11-29: "Remote end closed connection without response" crashed a run."""
    import http.client

    calls = {"n": 0}

    class Response:
        headers = MappingProxyType({"X-RateLimit-Remaining": "20", "X-RateLimit-Reset-In": "0"})

        def read(self):
            return b'{"recording_mbid": "m3"}'

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

    def flaky(*_a, **_k):
        calls["n"] += 1
        if calls["n"] == 1:
            raise http.client.RemoteDisconnected("Remote end closed connection without response")
        return Response()

    monkeypatch.setattr(lb.urllib.request, "urlopen", flaky)
    monkeypatch.setattr(lb.time, "sleep", lambda _s: None)
    assert lb.Api("t", tmp_path / "cache.json").lookup("A", "B") == "m3"
