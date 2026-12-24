"""Smart-playlist rules and the tag preview use the file names, as the Navidrome configuration does.

"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from nomarr.helpers.tag_key_mapping import FileTagNames
from nomarr.workflows.navidrome import preview_tag_stats_wf
from nomarr.workflows.navidrome.generate_smart_playlist_wf import generate_smart_playlist_workflow

_HAPPY = "nom:happy_musicnn_mood_happy-msd-musicnn-1"
_HAPPY_EFFNET = "nom:happy_effnet_mood_happy-discogs-effnet-1"


@pytest.mark.spec("20261222-040328-nomarr-s-file-tags-use-short-names-that-other-music-apps-can-show-and-fi")
@pytest.mark.spec("20261221-073412-navidrome-smart-playlist-tag-names-are-derived-from-nomarr-tag-keys")
@pytest.mark.unit
@pytest.mark.parametrize(
    ("tag_key", "field"),
    [(_HAPPY, "nom_happy"), ("nom:mood-strict", "nom_mood_strict"), ("mood-strict", "nom_mood_strict")],
)
@pytest.mark.proves("the Navidrome field name replaces hyphens with underscores (TOML-safe).")
def test_rule_field_is_the_file_name_as_a_navidrome_field(tag_key: str, field: str) -> None:
    nsp = generate_smart_playlist_workflow(f"tag:{tag_key} > 0.7", file_names=FileTagNames())
    assert nsp["all"] == [{"gt": {field: 0.7}}]


@pytest.mark.spec("20261222-040328-nomarr-s-file-tags-use-short-names-that-other-music-apps-can-show-and-fi")
@pytest.mark.proves("Navidrome's custom-tag configuration and smart-playlist fields use the same names")
@pytest.mark.unit
def test_rule_field_carries_the_backbone_for_a_shared_label() -> None:
    nsp = generate_smart_playlist_workflow(f"tag:{_HAPPY_EFFNET} > 0.5", file_names=FileTagNames(["happy"]))
    assert nsp["all"] == [{"gt": {"nom_happy_effnet": 0.5}}]


@pytest.mark.spec("20261222-040328-nomarr-s-file-tags-use-short-names-that-other-music-apps-can-show-and-fi")
@pytest.mark.unit
@pytest.mark.proves(
    "Navidrome's custom-tag configuration and smart-playlist fields use the same names, so the file, the configuration and the playlists agree"
)
def test_tag_preview_reports_the_file_name_and_field_name(monkeypatch: pytest.MonkeyPatch) -> None:
    stats = {_HAPPY: {"type": "string"}, "nom:mood-strict": {"type": "string"}, "artist": {"type": "string"}}
    monkeypatch.setattr(preview_tag_stats_wf, "get_all_tag_stats_batched", lambda _db: stats)
    monkeypatch.setattr(preview_tag_stats_wf, "load_file_tag_names", lambda _db: FileTagNames())

    result = preview_tag_stats_wf.preview_tag_stats_workflow(SimpleNamespace())  # type: ignore[arg-type]

    assert (result[_HAPPY]["short_name"], result[_HAPPY]["field_name"]) == ("nom:happy", "nom_happy")
    assert result[_HAPPY]["is_versioned"] is True
    assert result["nom:mood-strict"]["field_name"] == "nom_mood_strict"
    assert result["nom:mood-strict"]["is_versioned"] is False


@pytest.mark.spec("20261221-061019-smart-playlist-queries-are-bounded-typed-namespaced-filters-with-safe-na")
@pytest.mark.unit
@pytest.mark.proves("standard Navidrome fields remain unprefixed")
def test_standard_fields_stay_unprefixed_in_rules() -> None:
    nsp = generate_smart_playlist_workflow('tag:artist = "Daft Punk" AND tag:year > 2000', file_names=FileTagNames())
    assert nsp["all"] == [{"is": {"artist": "Daft Punk"}}, {"gt": {"year": 2000}}]


@pytest.mark.spec("20261221-073412-navidrome-smart-playlist-tag-names-are-derived-from-nomarr-tag-keys")
@pytest.mark.unit
@pytest.mark.parametrize("key", ["nom_happy", "nom-happy"])
@pytest.mark.proves("the Navidrome field name replaces hyphens with underscores (TOML-safe)")
def test_navidrome_field_form_is_not_prefixed_twice(key: str) -> None:
    nsp = generate_smart_playlist_workflow(f"tag:{key} > 0.5", file_names=FileTagNames())
    assert nsp["all"] == [{"gt": {"nom_happy": 0.5}}]
