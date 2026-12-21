"""Section thresholds: measured defaults, editable per backbone.

make effnet 0.6 and musicnn 0.55 the defaults, editable in Research -> Advanced). The defaults come from
measure_uniqueness.py on 500 songs: explained variance and recurrence peaked at effnet 0.60 and musicnn 0.55.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from nomarr.components.ml.segmentation.ml_section_settings_comp import (
    DEFAULT_SECTION_THRESHOLDS,
    load_section_thresholds,
    save_section_threshold,
)


def _db(stored: dict | None = None) -> MagicMock:
    db = MagicMock()
    db.app.get_section_thresholds.return_value = dict(stored or {})
    return db


@pytest.mark.spec("20261221-073411-section-thresholds-default-per-backbone-and-a-stored-override-replaces-o")
@pytest.mark.unit
def test_the_defaults_are_the_measured_peaks() -> None:
    assert DEFAULT_SECTION_THRESHOLDS == {"effnet": 0.60, "musicnn": 0.55}
    assert load_section_thresholds(_db()) == {"effnet": 0.60, "musicnn": 0.55}


@pytest.mark.spec("20261221-073411-section-thresholds-default-per-backbone-and-a-stored-override-replaces-o")
@pytest.mark.unit
def test_an_override_replaces_only_its_backbone() -> None:
    assert load_section_thresholds(_db({"musicnn": 0.45})) == {"effnet": 0.60, "musicnn": 0.45}


@pytest.mark.spec("20261221-073411-section-thresholds-default-per-backbone-and-a-stored-override-replaces-o")
@pytest.mark.unit
def test_a_stored_value_out_of_range_or_for_an_unknown_backbone_is_ignored() -> None:
    assert load_section_thresholds(_db({"effnet": 9.0, "vggish": 0.5})) == DEFAULT_SECTION_THRESHOLDS


@pytest.mark.spec("20261221-073411-saving-a-section-threshold-stores-one-backbone-and-refuses-out-of-range-")
@pytest.mark.unit
def test_saving_stores_one_backbone_and_none_returns_it_to_the_default() -> None:
    db = _db({"effnet": 0.7})
    save_section_threshold(db, "musicnn", 0.5)
    db.app.set_section_thresholds.assert_called_with({"effnet": 0.7, "musicnn": 0.5})

    db = _db({"effnet": 0.7, "musicnn": 0.5})
    save_section_threshold(db, "effnet", None)
    db.app.set_section_thresholds.assert_called_with({"musicnn": 0.5})


@pytest.mark.spec("20261221-073411-saving-a-section-threshold-stores-one-backbone-and-refuses-out-of-range-")
@pytest.mark.unit
@pytest.mark.parametrize("value", [0.2, 1.6, True])
def test_values_outside_the_range_are_refused(value: float) -> None:
    db = _db()
    with pytest.raises(ValueError, match=r"from 0\.3 to 1\.5"):
        save_section_threshold(db, "effnet", value)
    db.app.set_section_thresholds.assert_not_called()


@pytest.mark.spec("20261221-073411-saving-a-section-threshold-stores-one-backbone-and-refuses-out-of-range-")
@pytest.mark.unit
def test_an_unknown_backbone_is_refused() -> None:
    with pytest.raises(LookupError):
        save_section_threshold(_db(), "vggish", 0.5)


@pytest.mark.spec("20261221-061019-research-mood-rankings-use-stored-calibrated-patch-scores-and-section-aw")
@pytest.mark.unit
def test_a_saved_section_index_loads_back_identically(tmp_path) -> None:
    """The cached index (one file per backbone and threshold) restores keys, sections and scores."""
    import numpy as np

    from nomarr.components.ml.segmentation.ml_section_index_comp import (
        index_file,
        load_section_index,
        save_section_index,
    )
    from nomarr.components.ml.segmentation.ml_section_similarity_comp import SectionIndex, SongSections
    from nomarr.helpers.dataclasses.song_command_dataclass import LibraryIdentity, SongIdentity

    rng = np.random.default_rng(1)
    keys = [
        SongIdentity(library=LibraryIdentity(library_uuid=f"lib-{i % 2}"), normalized_path=f"a/{i}.flac")
        for i in range(5)
    ]
    sections = []
    for k in (1, 3, 2, 4, 1):
        v = rng.normal(size=(k, 8)).astype(np.float32)
        sections.append(SongSections(v / np.linalg.norm(v, axis=1, keepdims=True), np.full(k, 1 / k, np.float32)))
    index = SectionIndex(keys, sections)
    path = index_file(tmp_path, "effnet", 0.6)
    save_section_index(path, "effnet", 0.6, keys, index)

    info, loaded_keys, loaded = load_section_index(path)
    assert path.name == "sections-effnet-0.60.npz"
    assert (info.backbone, info.threshold, info.songs, info.sections) == ("effnet", 0.6, 5, 11)
    assert loaded_keys == keys
    assert np.array_equal(loaded.scores(sections[2]), index.scores(sections[2]))
