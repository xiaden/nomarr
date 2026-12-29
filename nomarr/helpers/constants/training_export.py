"""The bulk export a separate trainer reads (``GET /api/v1/export/songs``)."""

#: The whole-song vectors every exported song carries, and their sizes. A song missing one is left out.
TRAINING_EXPORT_BACKBONES: dict[str, int] = {"musicnn": 200, "effnet": 1280, "vibe": 512}

#: Songs per page when the reader does not say, and the most it may ask for (a song is about 6 KB).
TRAINING_EXPORT_PAGE_DEFAULT = 500
TRAINING_EXPORT_PAGE_MAX = 1000

#: The tags the export reads, besides the year sources and the mood tiers. They are part of its version.
TRAINING_EXPORT_TAG_NAMES = ("artist", "artists", "title", "album", "genre")
