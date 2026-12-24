"""Which files Nomarr treats as music."""

from __future__ import annotations

#: Lower-cased extensions (with dot) of the files Nomarr scans, analyses and writes tags into. Every
#: other file in a library is ignored, WAV, AAC, AIFF, WavPack and APE included: Nomarr has no tag
#: writer for them.
AUDIO_EXTENSIONS = frozenset({".mp3", ".m4a", ".mp4", ".flac", ".ogg", ".opus"})
