"""Numbers of the format conversion policy."""

from __future__ import annotations

from typing import Final

VBR_LOWEST_SHARE: Final = 0.7
"""Lowest average bitrate, as a share of the bitrate asked for, that still counts as that bitrate.

A variable-bitrate encoder spends less on simple music: of 45,802 songs converted to Opus 160k
(2026-12-24), 12 % average under 160k, 0.3 % under 128k and 9 songs under 112k (0.7 of 160)."""

STEP_SEARCH_FROM_HZ: Final = 15500
STEP_SEARCH_BELOW_HZ: Final = 19000
STEP_SEARCH_STEP_HZ: Final = 100
STEP_BELOW_BAND_HZ: Final = (450, 50)
STEP_ABOVE_BAND_HZ: Final = (100, 500)
STEP_MIN_DB: Final = 12.0
"""The soft lowpass finder: for each centre from STEP_SEARCH_FROM_HZ to just under STEP_SEARCH_BELOW_HZ, the mean level
in the band STEP_BELOW_BAND_HZ below it (offsets from the centre) minus the mean level in the band STEP_ABOVE_BAND_HZ
above it. The largest such step is a lowpass when it is at least STEP_MIN_DB. It finds an old cut in a file
converted to Opus since, which has no wall there any more."""

DISMISSED_SUFFIX: Final = "; dismissed"
"""Ends a conversion record (and so the note in the file) once the song was dismissed from the re-acquire list."""

NO_BETTER_COPY_SUFFIX: Final = "; no better copy"
"""Ends a conversion record (before the dismissed mark, when both are there) once Lidarr's lossless download left a
lossless source that still falls short: another download would bring nothing better."""

REACQUIRE_POLICY_KEYS: Final = frozenset(
    {
        "format_target",
        "format_target_kbps",
        "format_reacquire_kbps",
        "format_reacquire_cutoff_khz",
        "format_reacquire_leave_out_no_better",
    }
)
"""The settings the re-acquire verdict of a recorded source depends on; saving one of them recomputes every song."""

#: Why an audio file without a single byte is on the re-acquire list. Read from the file's size, not stored.
EMPTY_FILE_REASON = "empty file"
