"""Spec: genre tags group into broad families, one genre mix per family.

The families are a fixed list in Settings; a tag joins the family named in it, otherwise the family its
songs are most often also tagged with.

| Requirement | Test |
|---|---|
| A tag joins the family whose keyword starts one of its words | test_a_tag_joins_the_family_named_in_it |
| The first family in list order wins | test_the_first_family_in_the_list_wins |
| A tag with no keyword follows its songs' other tags, weighted by plays | test_a_tag_without_a_keyword_follows_its_songs |
| A tag with neither stays its own family; an empty list keeps one mix per tag | test_unplaceable_tags_and_an_empty_list_keep_their_own_mix |
| The default list keeps six metal genres as one mix | test_the_default_list_makes_the_metal_mixes_one |
"""

import pytest

from nomarr.components.navidrome.genre_family_comp import (
    DEFAULT_GENRE_FAMILIES,
    assign_families,
    family_named_in,
    parse_families,
)

FAMILIES = parse_families("Metal: metal | Hip Hop: hip hop, rap, trap | Rock: rock | Pop: pop")


@pytest.mark.spec("20261221-061020-genre-tags-are-grouped-into-configured-families-deterministically")
@pytest.mark.unit
@pytest.mark.proves("has a keyword starting one of the tag's whole words")
def test_a_tag_joins_the_family_named_in_it() -> None:
    assert family_named_in("Melodic Death Metal", FAMILIES) == "Metal"
    assert family_named_in("Metalcore", FAMILIES) == "Metal"  # a keyword may start a longer word
    assert family_named_in("Rap/Hip Hop", FAMILIES) == "Hip Hop"
    assert family_named_in("Strapped", FAMILIES) is None  # "rap" must start a word


@pytest.mark.spec("20261221-061020-genre-tags-are-grouped-into-configured-families-deterministically")
@pytest.mark.unit
@pytest.mark.proves("assigned to the first configured family, in configured order")
def test_the_first_family_in_the_list_wins() -> None:
    assert family_named_in("Pop Rap", FAMILIES) == "Hip Hop"
    assert family_named_in("Pop Rock", FAMILIES) == "Rock"


@pytest.mark.spec("20261221-061020-genre-tags-are-grouped-into-configured-families-deterministically")
@pytest.mark.unit
@pytest.mark.proves(
    "A tag matching no keyword joins the family most often carried by the other tags on its songs, weighted by play counts"
)
def test_a_tag_without_a_keyword_follows_its_songs() -> None:
    tags = {"a": {"Instrumental", "Hip Hop"}, "b": {"Instrumental", "Rock"}, "c": {"Instrumental", "Rock"}}
    weights = {"a": 10.0, "b": 1.0, "c": 1.0}

    assert assign_families(tags, weights, FAMILIES)["Instrumental"] == "Hip Hop"


@pytest.mark.spec("20261221-061020-genre-tags-are-grouped-into-configured-families-deterministically")
@pytest.mark.unit
@pytest.mark.proves("An empty family configuration keeps one mix per tag")
def test_unplaceable_tags_and_an_empty_list_keep_their_own_mix() -> None:
    assert assign_families({"a": {"Comedy"}}, {"a": 1.0}, FAMILIES) == {"Comedy": "Comedy"}
    assert assign_families({"a": {"Metal", "Power Metal"}}, {"a": 1.0}, []) == {
        "Metal": "Metal",
        "Power Metal": "Power Metal",
    }


@pytest.mark.spec("20261221-061020-genre-tags-are-grouped-into-configured-families-deterministically")
@pytest.mark.unit
@pytest.mark.proves(
    "The default family list puts Death Metal, Heavy Metal, Melodic Death Metal, Metal, Power Metal and Symphonic Metal in the single family"
)
def test_the_default_list_makes_the_metal_mixes_one() -> None:
    families = parse_families(DEFAULT_GENRE_FAMILIES)
    tags = ["Death Metal", "Heavy Metal", "Melodic Death Metal", "Metal", "Power Metal", "Symphonic Metal"]

    assert {family_named_in(tag, families) for tag in tags} == {"Metal"}
