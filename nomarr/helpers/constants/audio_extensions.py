"""Which files Nomarr scans as audio."""

from __future__ import annotations

#: Lower-cased file extensions (with dot) that make a file count as audio for scanning.
AUDIO_EXTENSIONS = frozenset(
    {".mp3", ".m4a", ".mp4", ".flac", ".ogg", ".wav", ".aac", ".opus", ".wv", ".ape", ".aiff", ".aif"},
)
