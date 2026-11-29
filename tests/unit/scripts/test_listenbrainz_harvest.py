"""The ListenBrainz harvest: every library recording fetched once, resumably.

Each recording is looked up once and its similar recordings fetched once; a rerun fetches only what is missing
or failed (up to a limit), so the job can stop and resume; the first evaluation's cache is imported instead of
fetched again.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "scripts/segmentation_research"))
_spec = importlib.util.spec_from_file_location(
    "lb_harvest", REPO / "scripts/segmentation_research/listenbrainz_harvest.py"
)
assert _spec is not None and _spec.loader is not None
lh = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(lh)


class FakeClient:
    def __init__(self, answers: dict[str, tuple[str, object]]) -> None:
        self.answers = answers
        self.calls: list[str] = []

    def get(self, url: str, *, auth: bool):
        self.calls.append(url)
        for fragment, answer in self.answers.items():
            if fragment in url:
                return answer
        return "none", None


def _store(tmp_path: Path):
    tsv = tmp_path / "rec.tsv"
    tsv.write_text("Dolly Parton\tJolene\nDolly Parton\tJolene (Live)\nNobody\tNothing\nBand\tFlaky\n")
    db = lh.connect(tmp_path / "lb.sqlite")
    assert lh.load_recordings(db, tsv) == 3  # "Jolene (Live)" is the same recording
    return db


@pytest.mark.unit
def test_each_recording_is_fetched_once_and_a_rerun_only_retries_failures(tmp_path: Path) -> None:
    db = _store(tmp_path)
    client = FakeClient({
        "Jolene": ("ok", {"recording_mbid": "m-jolene"}),
        "m-jolene": ("ok", [{"recording_name": "Coat of Many Colors", "artist_credit_name": "Dolly Parton"}]),
        "Flaky": ("error", "RemoteDisconnected"),
    })  # fmt: skip
    lh.harvest(db, client)
    assert dict(db.execute("SELECT key_title, status FROM lookups").fetchall()) == {
        "jolene": "ok", "nothing": "none", "flaky": "error",
    }  # fmt: skip
    assert db.execute("SELECT count(*) FROM similar WHERE status = 'ok'").fetchone()[0] == 1

    client.calls.clear()
    lh.harvest(db, client)  # only the failed lookup is tried again
    assert len(client.calls) == 1 and "Flaky" in client.calls[0]
    for _ in range(lh.MAX_ATTEMPTS):
        lh.harvest(db, client)
    assert db.execute("SELECT attempts FROM lookups WHERE key_title = 'flaky'").fetchone()[0] == lh.MAX_ATTEMPTS
    assert lh.pending(db) == []  # given up after MAX_ATTEMPTS


@pytest.mark.unit
def test_the_first_evaluations_cache_is_imported_instead_of_fetched(tmp_path: Path) -> None:
    db = _store(tmp_path)
    cache = tmp_path / "cache.json"
    cache.write_text(json.dumps({
        lh.LOOKUP + "?artist_name=Dolly+Parton&recording_name=Jolene": {"recording_mbid": "m-jolene"},
        f"{lh.SIMILAR}?recording_mbids=m-jolene&algorithm={lh.ALGORITHM}": [],
        lh.LOOKUP + "?artist_name=Nobody&recording_name=Nothing": None,
    }))  # fmt: skip
    assert lh.import_cache(db, cache) == (2, 1)
    client = FakeClient({"Flaky": ("ok", {"recording_mbid": "m-f"}), "m-f": ("ok", [])})
    lh.harvest(db, client)
    assert all("Jolene" not in c and "Nothing" not in c for c in client.calls)
