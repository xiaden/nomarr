"""Which files Nomarr treats as music."""

from __future__ import annotations

#: Lower-cased extensions (with dot) of the files Nomarr scans, analyses and writes tags into. Every
#: other file in a library is ignored, WAV, AAC, AIFF, WavPack and APE included: Nomarr has no tag
#: writer for them.
AUDIO_EXTENSIONS = frozenset({".mp3", ".m4a", ".mp4", ".flac", ".ogg", ".opus"})

# Another program converting a file in place writes to ``<name>.converted.<format>`` and renames it when done.
# Such a file is unfinished or left over from a failed conversion, never a song.
CONVERSION_IN_PROGRESS_MARK = ".converted"
