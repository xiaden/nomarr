"""Ground truth for the full ListenBrainz evaluation, read from the harvested store.

a seed's ground truth is the library recordings ListenBrainz listeners play with it, by other artists
(ListenBrainz's own lists leave the seed's artist out); the seed itself never counts.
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
    "lb_full", REPO / "scripts/segmentation_research/listenbrainz_full_eval.py"
)
assert _spec is not None and _spec.loader is not None
full = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(full)
harvest = sys.modules["listenbrainz_harvest"]


@pytest.mark.unit
def test_truth_is_co_listened_library_recordings_by_other_artists(tmp_path: Path) -> None:
    store = tmp_path / "lb.sqlite"
    db = harvest.connect(store)
    now = harvest.now_ms()
    db.execute("INSERT INTO lookups VALUES ('dolly parton', 'jolene', 'ok', 'm1', '{}', 1, ?)", (now,))
    similar = [
        {"artist_credit_name": "Loretta Lynn", "recording_name": "Fist City"},  # in the library
        {"artist_credit_name": "Dolly Parton", "recording_name": "9 to 5"},  # the seed's artist
        {"artist_credit_name": "Nobody", "recording_name": "Not Here"},  # not in the library
        {"artist_credit_name": "Dolly Parton", "recording_name": "Jolene (Live)"},  # the seed itself
    ]
    db.execute("INSERT INTO similar VALUES ('m1', ?, 'ok', ?, 1, ?)", (harvest.ALGORITHM, json.dumps(similar), now))
    db.commit()
    keys = {("dolly parton", "jolene"): 0, ("loretta lynn", "fist city"): 1, ("dolly parton", "9 to 5"): 2}
    rid_artist = {0: "dolly parton", 1: "loretta lynn", 2: "dolly parton"}
    assert full.ground_truth(store, keys, rid_artist) == {0: {1}}
