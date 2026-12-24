"""What a tag write puts into a file: the song's nom tags under their file names.

"""

from __future__ import annotations

import pytest

from nomarr.components.tagging.tag_write_plan_comp import nom_tags
from nomarr.helpers.dataclasses.song_tag_dataclass import SongTagAssignment
from nomarr.helpers.tag_key_mapping import FileTagNames

_HAPPY = "nom:happy_musicnn_mood_happy-msd-musicnn-1"
_HAPPY_EFFNET = "nom:happy_effnet_mood_happy-discogs-effnet-1"


def _nom(name: str, value: str) -> SongTagAssignment:
    return SongTagAssignment(name=name, value=value, namespace="nom")


@pytest.mark.spec("20261222-040328-nomarr-s-file-tags-use-short-names-that-other-music-apps-can-show-and-fi")
@pytest.mark.unit
@pytest.mark.proves(
    "named for what it means (a head's label, a mood tier, the ISRC), not for the model build that produced it"
)
def test_versioned_head_score_is_named_for_its_label_and_other_tags_keep_their_names() -> None:
    tags = nom_tags(
        [_nom(_HAPPY, "0.83"), _nom("nom:mood-strict", "happy"), _nom("nom_version", "1.0")],
        FileTagNames(),
    )
    assert tags is not None
    assert {tag.name: tag.values for tag in tags} == {
        "nom:happy": ("0.83",),
        "nom:mood-strict": ("happy",),
        "nom_version": ("1.0",),
    }


@pytest.mark.spec("20261222-040330-a-head-s-score-is-written-to-files-as-nom-label-with-the-backbone-append")
@pytest.mark.unit
@pytest.mark.proves("When two registered heads share a label, both get nom:{label}_{backbone}.")
def test_heads_sharing_a_label_are_written_under_label_and_backbone() -> None:
    tags = nom_tags([_nom(_HAPPY, "0.8"), _nom(_HAPPY_EFFNET, "0.6")], FileTagNames(["happy"]))
    assert tags is not None
    assert {tag.name: tag.values for tag in tags} == {"nom:happy_musicnn": ("0.8",), "nom:happy_effnet": ("0.6",)}


@pytest.mark.spec("20261222-034800-a-tag-is-nomarr-s-by-its-nom-namespace-in-every-file-format")
@pytest.mark.unit
@pytest.mark.proves("The nom namespace marks a tag as Nomarr's")
def test_only_the_nom_namespace_is_written_and_none_when_it_has_no_tags() -> None:
    other = SongTagAssignment(name="genre", value="rock", namespace="default")
    assert nom_tags([other], FileTagNames()) is None
    assert nom_tags([], FileTagNames()) is None
