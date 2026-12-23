"""Which files Nomarr scans as audio, and which of them it can write tags into."""

from __future__ import annotations

#: Lower-cased file extensions (with dot) that make a file count as audio for scanning.
AUDIO_EXTENSIONS = frozenset(
    {".mp3", ".m4a", ".mp4", ".flac", ".ogg", ".wav", ".aac", ".opus", ".wv", ".ape", ".aiff", ".aif"},
)

#: Lower-cased extensions (with dot) whose tags Nomarr can write. Scanning also lists WAV, AAC, WavPack,
#: APE and AIFF files, which are only read.
WRITABLE_EXTENSIONS = frozenset({".mp3", ".m4a", ".mp4", ".m4b", ".flac", ".ogg", ".opus"})
