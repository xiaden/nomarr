"""Navidrome custom-tag configuration lists each file name once, with its aliases and a numeric type.

"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from nomarr.helpers.tag_key_mapping import FileTagNames
from nomarr.workflows.navidrome import generate_navidrome_config_wf as wf

_HAPPY = "nom:happy_musicnn_mood_happy-msd-musicnn-1"
_HAPPY_EFFNET = "nom:happy_effnet_mood_happy-discogs-effnet-1"


def _generate(monkeypatch: pytest.MonkeyPatch, names: list[str], shared: list[str] | None = None) -> str:
    monkeypatch.setattr(wf, "get_nomarr_tag_names", lambda _db: names)
    monkeypatch.setattr(wf, "load_file_tag_names", lambda _db: FileTagNames(shared or []))
    summaries = dict.fromkeys(names, (100, 5))
    db = SimpleNamespace(library=SimpleNamespace(list_tag_name_summaries=lambda **_k: summaries))
    return wf.generate_navidrome_config_workflow(db)  # type: ignore[arg-type]


@pytest.mark.spec("20261222-040330-a-head-s-score-is-written-to-files-as-nom-label-with-the-backbone-append")
@pytest.mark.spec("20261222-040328-nomarr-s-file-tags-use-short-names-that-other-music-apps-can-show-and-fi")
@pytest.mark.unit
@pytest.mark.proves(
    "The Navidrome configuration lists each file name once with its three format aliases and a numeric type for scores."
)
def test_head_score_has_the_label_name_three_aliases_and_a_float_type(monkeypatch: pytest.MonkeyPatch) -> None:
    config = _generate(monkeypatch, [_HAPPY, "nom:mood-strict"])
    assert 'Tags.nom_happy.Aliases = ["nom:happy", "----:com.apple.iTunes:nom:happy", "NOM_HAPPY"]' in config
    assert 'Tags.nom_happy.Type = "float"' in config
    assert "Tags.nom_happy.Split" not in config
    # the versioned key appears only in the comment saying where the values are stored
    assert "Tags.nom_happy_essentia" not in config
    assert 'Aliases = ["nom:happy_essentia' not in config


@pytest.mark.spec("20261222-040328-nomarr-s-file-tags-use-short-names-that-other-music-apps-can-show-and-fi")
@pytest.mark.unit
@pytest.mark.proves(
    "Navidrome's custom-tag configuration and smart-playlist fields use the same names, so the file, the configuration and the playlists agree"
)
def test_mood_tiers_keep_their_names_and_stay_strings(monkeypatch: pytest.MonkeyPatch) -> None:
    config = _generate(monkeypatch, ["nom:mood-strict"])
    assert (
        'Tags.nom_mood_strict.Aliases = ["nom:mood-strict", "----:com.apple.iTunes:nom:mood-strict", "NOM_MOOD_STRICT"]'
        in config
    )
    assert "Tags.nom_mood_strict.Type" not in config


@pytest.mark.spec("20261222-040330-a-head-s-score-is-written-to-files-as-nom-label-with-the-backbone-append")
@pytest.mark.unit
@pytest.mark.proves("The Navidrome configuration lists each file name once with its three format aliases")
def test_a_shared_label_is_listed_once_per_label_and_backbone(monkeypatch: pytest.MonkeyPatch) -> None:
    config = _generate(monkeypatch, [_HAPPY, _HAPPY_EFFNET], shared=["happy"])
    assert config.count("Tags.nom_happy_musicnn.Aliases") == 1
    assert config.count("Tags.nom_happy_effnet.Aliases") == 1
    assert "Tags.nom_happy.Aliases" not in config


@pytest.mark.spec("20261222-040330-a-head-s-score-is-written-to-files-as-nom-label-with-the-backbone-append")
@pytest.mark.unit
@pytest.mark.proves("The Navidrome configuration lists each file name once with its three format aliases")
def test_versioned_keys_with_one_file_name_are_listed_once(monkeypatch: pytest.MonkeyPatch) -> None:
    rebuilt = _HAPPY.replace("musicnn-1", "musicnn-2")
    config = _generate(monkeypatch, [_HAPPY, rebuilt])
    assert config.count("Tags.nom_happy.Aliases") == 1
