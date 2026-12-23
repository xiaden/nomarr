"""MusicBrainz identifiers read from a file's own tags, and where they are shown."""

from __future__ import annotations

#: Canonical tag names the identifiers are stored under (default namespace, like ``isrc``).
MB_RECORDING_TAG = "musicbrainz_recordingid"
MB_ARTIST_TAG = "musicbrainz_artistid"
MB_RELEASE_TAG = "musicbrainz_albumid"
MB_RELEASE_GROUP_TAG = "musicbrainz_releasegroupid"
MB_WORK_TAG = "musicbrainz_workid"

#: Every identifier tag name; also the order they are shown in.
MB_ID_TAGS = (MB_RECORDING_TAG, MB_ARTIST_TAG, MB_RELEASE_TAG, MB_RELEASE_GROUP_TAG, MB_WORK_TAG)

#: Tag name -> musicbrainz.org entity path (``https://musicbrainz.org/<path>/<id>``).
MB_ENTITY_PATH = {
    MB_RECORDING_TAG: "recording",
    MB_ARTIST_TAG: "artist",
    MB_RELEASE_TAG: "release",
    MB_RELEASE_GROUP_TAG: "release-group",
    MB_WORK_TAG: "work",
}

MB_BASE_URL = "https://musicbrainz.org"

#: Key mutagen gives the ID3 UFID frame MusicBrainz Picard writes the recording ID into (owner, exactly).
MB_UFID_KEY = "UFID:http://musicbrainz.org"
