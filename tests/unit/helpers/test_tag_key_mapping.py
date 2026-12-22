"""Unit tests for tag_key_mapping.py: the one mapping from a database tag name to its file name.

"""

from __future__ import annotations

import pytest

from nomarr.components.tagging.mood_labels_comp import normalize_tag_label
from nomarr.helpers.dto.ml_head_dto import HeadInfo
from nomarr.helpers.tag_key_mapping import (
    FileTagNames,
    is_head_score,
    navidrome_field_name,
    parse_head_tag,
    shared_labels,
    vorbis_key,
)

pytestmark = [pytest.mark.unit]

# The registered heads of production: model stem, backbone, output labels, and the file name of each label.
_REAL_HEADS = [
    ("approachability_2c-discogs-effnet-1", "effnet", {"Fringe": "nom:fringe", "Mainstream": "nom:mainstream"}),
    ("danceability-msd-musicnn-1", "musicnn", {"Easy dancing": "nom:easy_dancing", "Hard dancing": "nom:hard_dancing"}),
    ("engagement_2c-discogs-effnet-1", "effnet", {"Atmospheric": "nom:atmospheric", "Captivating": "nom:captivating"}),
    (
        "gender-msd-musicnn-1",
        "musicnn",
        {"High-pitch vocal": "nom:high-pitch_vocal", "Low-pitch vocal": "nom:low-pitch_vocal"},
    ),
    (
        "mood_aggressive-msd-musicnn-1",
        "musicnn",
        {"Aggressive": "nom:aggressive", "Not aggressive": "nom:not_aggressive"},
    ),
    ("mood_happy-msd-musicnn-1", "musicnn", {"Happy": "nom:happy", "Not happy": "nom:not_happy"}),
    ("mood_party-msd-musicnn-1", "musicnn", {"Not party-like": "nom:not_party-like", "Party-like": "nom:party-like"}),
    ("mood_relaxed-msd-musicnn-1", "musicnn", {"Not relaxed": "nom:not_relaxed", "Relaxed": "nom:relaxed"}),
    ("mood_sad-msd-musicnn-1", "musicnn", {"Not sad": "nom:not_sad", "Sad": "nom:sad"}),
    ("timbre-discogs-effnet-1", "effnet", {"Bright timbre": "nom:bright_timbre", "Dark timbre": "nom:dark_timbre"}),
    (
        "voice_instrumental-msd-musicnn-1",
        "musicnn",
        {"Instrumental only": "nom:instrumental_only", "Has vocals": "nom:has_vocals"},
    ),
]


_HAPPY = "nom:happy_musicnn_mood_happy-msd-musicnn-1"
_HAPPY_EFFNET = "nom:happy_effnet_mood_happy-discogs-effnet-1"


class TestParseHeadTag:
    """The versioned key the code builds: ``{label}_{backbone}_{model_stem}``."""

    @pytest.mark.spec("20261222-040330-a-head-s-score-is-written-to-files-as-nom-label-with-the-backbone-append")
    def test_parses_the_production_key(self) -> None:
        parsed = parse_head_tag(_HAPPY)
        assert parsed is not None
        assert (parsed.label, parsed.backbone) == ("happy", "musicnn")

    @pytest.mark.spec("20261222-040330-a-head-s-score-is-written-to-files-as-nom-label-with-the-backbone-append")
    def test_label_may_contain_underscores_and_the_prefix_is_optional(self) -> None:
        parsed = parse_head_tag("not_happy_effnet_mood_happy-discogs-effnet-1")
        assert parsed is not None
        assert (parsed.label, parsed.backbone) == ("not_happy", "effnet")

    @pytest.mark.spec("20261222-040330-a-head-s-score-is-written-to-files-as-nom-label-with-the-backbone-append")
    def test_model_stem_may_contain_underscores(self) -> None:
        parsed = parse_head_tag("nom:has_vocals_musicnn_voice_instrumental-msd-musicnn-1")
        assert parsed is not None
        assert (parsed.label, parsed.backbone) == ("has_vocals", "musicnn")

    @pytest.mark.spec("20261222-040330-a-head-s-score-is-written-to-files-as-nom-label-with-the-backbone-append")
    @pytest.mark.parametrize(
        "name",
        [
            "nom:mood-strict",
            "nom:mood-regular",
            "nom_version",
            "nom:effnet_engaging",
            "nom:happy_none_0",
            "nom:happy_musicnn_mood_happy",  # the stem has no version: not a registered model
            "nom:happy_unknownnet_mood_happy-msd-unknownnet-1",  # unknown backbone
            "nom:happy_musicnn_mood_happy-msd-musicnn-1_none_0",  # calibration leftover
            "nom:happy_musicnn_mood_happy-msd-musicnn-1_none_0_tier",
            "nom:happy_essentia21-beta6-dev_musicnn20200331_happy20220825",  # the 2022 shape is gone
            "nom:happy",
            "",
        ],
    )
    def test_other_names_are_not_head_keys(self, name: str) -> None:
        assert parse_head_tag(name) is None
        assert is_head_score(name) is False


class TestBuilderAndParserAgree:
    """The key ``HeadInfo.build_versioned_tag_key`` builds is the key ``parse_head_tag`` reads."""

    @pytest.mark.spec("20261222-040330-a-head-s-score-is-written-to-files-as-nom-label-with-the-backbone-append")
    @pytest.mark.parametrize(("model_stem", "backbone", "file_names"), _REAL_HEADS)
    def test_a_registered_head_s_keys_parse_and_map_to_their_file_names(
        self, model_stem: str, backbone: str, file_names: dict[str, str]
    ) -> None:
        head = HeadInfo(
            name=model_stem,
            labels=list(file_names),
            backbone=backbone,
            head_type="softmax",
            model_stem=model_stem,
            model_path="/models/head.onnx",
            embedding_graph="embedding.pb",
        )
        names = FileTagNames()
        for label, file_name in file_names.items():
            key = f"nom:{head.build_versioned_tag_key(normalize_tag_label(label))[0]}"
            parsed = parse_head_tag(key)
            assert parsed is not None
            assert (parsed.label, parsed.backbone) == (label, backbone)
            assert is_head_score(key)
            assert names.file_name(key) == file_name


class TestFileTagNames:
    """A head score is ``nom:{label}``; ``nom:{label}_{backbone}`` only when a label is shared."""

    @pytest.mark.spec("20261222-040328-nomarr-s-file-tags-use-short-names-that-other-music-apps-can-show-and-fi")
    @pytest.mark.spec("20261222-040330-a-head-s-score-is-written-to-files-as-nom-label-with-the-backbone-append")
    def test_head_score_is_named_for_its_label(self) -> None:
        assert FileTagNames().file_name(_HAPPY) == "nom:happy"

    @pytest.mark.spec("20261222-040330-a-head-s-score-is-written-to-files-as-nom-label-with-the-backbone-append")
    def test_a_shared_label_gets_the_backbone_appended_for_every_head(self) -> None:
        names = FileTagNames(shared_labels=["happy"])
        assert names.file_name(_HAPPY) == "nom:happy_musicnn"
        assert names.file_name(_HAPPY_EFFNET) == "nom:happy_effnet"

    @pytest.mark.spec("20261222-040330-a-head-s-score-is-written-to-files-as-nom-label-with-the-backbone-append")
    def test_another_label_is_not_affected_by_a_shared_one(self) -> None:
        names = FileTagNames(shared_labels=["happy"])
        assert names.file_name("nom:sad_musicnn_mood_sad-msd-musicnn-1") == "nom:sad"

    @pytest.mark.spec("20261222-040328-nomarr-s-file-tags-use-short-names-that-other-music-apps-can-show-and-fi")
    @pytest.mark.parametrize("name", ["nom:mood-strict", "nom:mood-regular", "nom:mood-loose", "nom_version"])
    def test_mood_tiers_and_version_keep_their_names(self, name: str) -> None:
        assert FileTagNames(shared_labels=["happy"]).file_name(name) == name

    @pytest.mark.spec("20261222-040330-a-head-s-score-is-written-to-files-as-nom-label-with-the-backbone-append")
    def test_group_lists_each_file_name_once_with_the_keys_stored_under_it(self) -> None:
        grouped = FileTagNames().group([_HAPPY, "nom:mood-strict", _HAPPY.replace("musicnn-1", "musicnn-2")])
        assert grouped == {
            "nom:happy": [_HAPPY, _HAPPY.replace("musicnn-1", "musicnn-2")],
            "nom:mood-strict": ["nom:mood-strict"],
        }


class TestSharedLabels:
    """The collision rule is decided from the registered heads."""

    @pytest.mark.spec("20261222-040330-a-head-s-score-is-written-to-files-as-nom-label-with-the-backbone-append")
    def test_a_label_two_heads_produce_is_shared(self) -> None:
        assert shared_labels([{"happy", "sad"}, {"happy", "party"}, {"relaxed"}]) == frozenset({"happy"})

    @pytest.mark.spec("20261222-040330-a-head-s-score-is-written-to-files-as-nom-label-with-the-backbone-append")
    def test_distinct_labels_share_nothing(self) -> None:
        assert shared_labels([{"happy"}, {"sad"}]) == frozenset()

    @pytest.mark.spec("20261222-040330-a-head-s-score-is-written-to-files-as-nom-label-with-the-backbone-append")
    def test_one_head_repeating_a_label_does_not_share_it(self) -> None:
        assert shared_labels([["happy", "happy"], ["sad"]]) == frozenset()


class TestFormatNames:
    """The same file name in each format and in Navidrome's configuration."""

    @pytest.mark.spec("20261222-040328-nomarr-s-file-tags-use-short-names-that-other-music-apps-can-show-and-fi")
    def test_vorbis_key(self) -> None:
        assert vorbis_key("nom:happy") == "NOM_HAPPY"
        assert vorbis_key("nom:mood-strict") == "NOM_MOOD_STRICT"

    @pytest.mark.spec("20261222-040328-nomarr-s-file-tags-use-short-names-that-other-music-apps-can-show-and-fi")
    def test_navidrome_field_name(self) -> None:
        assert navidrome_field_name("nom:happy") == "nom_happy"
        assert navidrome_field_name("nom:mood-strict") == "nom_mood_strict"
        assert navidrome_field_name("nom_happy") == "nom_happy"
