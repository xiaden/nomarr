"""Spec: the default personal-playlist backbone names a backbone Nomarr stores.

A default ``pp_backbone_id`` that matches no stored embedding backbone ("effnet-discogs"; they are
keyed "effnet" / "musicnn") makes personal playlists return no_data.

| Requirement | Test |
|---|---|
| Default pp_backbone_id is a known stored backbone id | test_pp_backbone_default_is_known_backbone |
"""

import pytest

from nomarr.helpers.config_schema import DynamicConfig
from nomarr.helpers.constants.file_tags import KNOWN_BACKBONES


@pytest.mark.spec("20261221-073412-the-default-personal-playlist-backbone-names-a-backbone-nomarr-stores")
@pytest.mark.unit
@pytest.mark.proves("names an embedding backbone Nomarr stores")
def test_pp_backbone_default_is_known_backbone() -> None:
    assert DynamicConfig().pp_backbone_id in KNOWN_BACKBONES
