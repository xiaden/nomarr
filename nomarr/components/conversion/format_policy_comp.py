"""Format conversion policy: what to do with one file, and whether to flag it for re-acquiring.

Pure functions over a probed (or, for the dry run, estimated) description of a
file's audio. Nothing here touches the filesystem or the database.

Rules (agreed in the format-normalization design):

- A file already in the target codec is left alone: re-encoding a lossy codec
  into itself only loses quality.
- A lossy source is never converted to a lossless target: the file would only
  get bigger and hide that the audio was lossy.
- Lossless and lossy sources can each be switched off, and lossy sources under
  a bitrate can be kept as they are.
- A source is flagged for re-acquiring when it is worse than the target can
  carry: a lossy bitrate under the per-codec bar, a sample rate too low for the
  cutoff bar, or a brick-wall lowpass under it (an upconverted or "fake
  lossless" file). Flagged files are still converted.
- A file already in the target codec is as good as the target when its average
  bitrate is what an encode at the target bitrate gives. With a variable bitrate
  (Opus) that is often below the number asked for, so its bar is lowered to match.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Literal

from nomarr.helpers.config_schema import DEFAULT_REACQUIRE_KBPS
from nomarr.helpers.constants.format_conversion import (
    DISMISSED_SUFFIX,
    NO_BETTER_COPY_SUFFIX,
    VBR_LOWEST_SHARE,
)

# ffprobe codec names. PCM variants (pcm_s16le, pcm_f32be, ...) are matched by prefix.
_LOSSLESS_CODECS = frozenset({"flac", "alac", "wavpack", "ape", "tak", "tta", "mlp", "truehd"})


@dataclass(frozen=True)
class TargetFormat:
    """One output format: codec, file extension, ffmpeg muxer and encoder arguments."""

    codec: str  # ffprobe codec name of the output stream
    label: str
    extension: str
    muxer: str
    lossless: bool
    max_sample_rate: int | None  # resample down to this when the source is higher
    variable_bitrate: bool = False  # the average may end up well below the bitrate asked for

    def encoder_args(self, kbps: int) -> list[str]:
        """FFmpeg arguments selecting this format's encoder at *kbps* (ignored for lossless)."""
        if self.codec == "opus":
            return ["-c:a", "libopus", "-b:a", f"{kbps}k", "-vbr", "on", "-compression_level", "10"]
        if self.codec == "aac":
            return ["-c:a", "aac", "-b:a", f"{kbps}k", "-movflags", "+faststart"]
        if self.codec == "mp3":
            return ["-c:a", "libmp3lame", "-b:a", f"{kbps}k", "-id3v2_version", "4"]
        return ["-c:a", "flac", "-compression_level", "8"]


TARGET_FORMATS: dict[str, TargetFormat] = {
    "opus": TargetFormat("opus", "Opus", ".opus", "opus", lossless=False, max_sample_rate=48000, variable_bitrate=True),
    "aac": TargetFormat("aac", "AAC", ".m4a", "ipod", lossless=False, max_sample_rate=48000),
    "mp3": TargetFormat("mp3", "MP3", ".mp3", "mp3", lossless=False, max_sample_rate=48000),
    "flac": TargetFormat("flac", "FLAC", ".flac", "flac", lossless=True, max_sample_rate=None),
}


@dataclass(frozen=True)
class SourceAudio:
    """What a file's audio is, as far as the policy cares."""

    codec: str  # ffprobe codec name ("" when no audio stream was found)
    bitrate_kbps: int | None
    sample_rate: int | None
    channels: int | None
    bits_per_sample: int | None = None
    duration_seconds: float | None = None

    @property
    def family(self) -> str:
        """Codec family: the codec name, with every PCM variant folded into ``pcm``."""
        return "pcm" if self.codec.startswith("pcm_") else self.codec

    @property
    def lossless(self) -> bool:
        return self.family == "pcm" or self.family in _LOSSLESS_CODECS


@dataclass(frozen=True)
class FormatPolicy:
    """The user's conversion rules (Curate → Formats)."""

    target: str = "opus"
    target_kbps: int = 160
    convert_lossless: bool = True
    convert_lossy: bool = True
    skip_lossy_below_kbps: int = 0  # 0 = convert every lossy source
    downmix_stereo: bool = True
    reacquire_kbps: dict[str, int] = field(default_factory=lambda: parse_reacquire_kbps(DEFAULT_REACQUIRE_KBPS))
    reacquire_cutoff_hz: int = 19000  # 0 = no cutoff or sample-rate check
    leave_out_no_better: bool = True  # a song marked "no better copy" is not flagged

    def __post_init__(self) -> None:
        if self.target not in TARGET_FORMATS:
            msg = f"Unknown target format {self.target!r}; choose one of {', '.join(TARGET_FORMATS)}"
            raise ValueError(msg)
        if not TARGET_FORMATS[self.target].lossless and not 32 <= self.target_kbps <= 512:
            msg = f"Target bitrate {self.target_kbps} kbps is outside 32-512"
            raise ValueError(msg)

    @property
    def target_format(self) -> TargetFormat:
        return TARGET_FORMATS[self.target]

    @property
    def target_label(self) -> str:
        fmt = self.target_format
        return fmt.label if fmt.lossless else f"{fmt.label} {self.target_kbps}k"


def parse_reacquire_kbps(text: str) -> dict[str, int]:
    """Parse ``"mp3:224, aac:192, other:256"`` into ``{"mp3": 224, ...}``.

    Raises:
        ValueError: An entry is not ``codec:kbps`` with a positive whole number.

    """
    bars: dict[str, int] = {}
    for raw in text.replace(";", ",").split(","):
        entry = raw.strip()
        if not entry:
            continue
        codec, sep, kbps = entry.partition(":")
        codec = codec.strip().lower()
        if not sep or not codec or not kbps.strip().isdigit() or int(kbps) <= 0:
            msg = f"Re-acquire bar {entry!r} is not codec:kbps (e.g. mp3:224)"
            raise ValueError(msg)
        bars[codec] = int(kbps)
    return bars


Action = Literal["convert", "skip"]


@dataclass(frozen=True)
class Decision:
    action: Action
    reason: str


def decide(source: SourceAudio, policy: FormatPolicy) -> Decision:
    """Convert or skip one file, and why."""
    target = policy.target_format
    if not source.codec:
        return Decision("skip", "no audio stream")
    if source.family == target.codec:
        return Decision("skip", f"already {target.label}")
    if source.lossless:
        if not policy.convert_lossless:
            return Decision("skip", "lossless sources are kept")
    else:
        if target.lossless:
            return Decision("skip", f"lossy source; {target.label} would only be bigger")
        if not policy.convert_lossy:
            return Decision("skip", "lossy sources are kept")
        below = policy.skip_lossy_below_kbps
        if below and source.bitrate_kbps is not None and source.bitrate_kbps < below:
            return Decision("skip", f"lossy under {below}k is kept")
    return Decision("convert", f"to {policy.target_label}")


def reacquire_reason(source: SourceAudio, cutoff_hz: int | None, policy: FormatPolicy) -> str | None:
    """Why this source is worse than the target can carry, or ``None`` when it is not.

    The reason is a coarse bucket (``"mp3 under 224k"``, ``"lowpass under 19 kHz"``)
    so flagged songs group by cause; the per-song detail is ``source_label``.
    """
    if not source.lossless and source.bitrate_kbps is not None:
        bar = policy.reacquire_kbps.get(source.family, policy.reacquire_kbps.get("other"))
        target = policy.target_format
        if bar is not None and target.variable_bitrate and source.family == target.codec:
            bar = min(bar, round(policy.target_kbps * VBR_LOWEST_SHARE))
        if bar is not None and source.bitrate_kbps < bar:
            return f"{source.family} under {bar}k"
    floor = policy.reacquire_cutoff_hz
    if floor:
        floor_khz = f"{floor / 1000:g}"
        if source.sample_rate and source.sample_rate / 2 < floor:
            return f"sample rate under {2 * floor / 1000:g} kHz"
        if cutoff_hz is not None and cutoff_hz < floor:
            return f"lowpass under {floor_khz} kHz"
    return None


def source_label(source: SourceAudio, cutoff_hz: int | None) -> str:
    """One line describing a source file, e.g. ``"mp3 128k 44.1kHz, lowpass 16.0kHz"``."""
    parts = [source.family]
    if source.lossless:
        if source.bits_per_sample:
            parts.append(f"{source.bits_per_sample}-bit")
    elif source.bitrate_kbps is not None:
        parts.append(f"{source.bitrate_kbps}k")
    if source.sample_rate:
        parts.append(f"{source.sample_rate / 1000:g}kHz")
    label = " ".join(parts)
    if source.channels and source.channels > 2:
        label += f", {source.channels}ch"
    if cutoff_hz is not None:
        label += f", lowpass {cutoff_hz / 1000:.1f}kHz"
    return label


_LABEL_HEAD = re.compile(
    r"^(?P<codec>[a-z0-9_-]+)(?: (?:(?P<bits>\d+)-bit|(?P<kbps>\d+)k))?(?: (?P<khz>\d+(?:\.\d+)?)kHz)?$"
)
_LABEL_CHANNELS = re.compile(r"^(?P<channels>\d+)ch$")
_LABEL_LOWPASS = re.compile(r"^lowpass (?P<khz>\d+(?:\.\d+)?)kHz$")


@dataclass(frozen=True)
class ParsedSource:
    """What a source label says: the audio, its lowpass, and whether the song was left out or dismissed."""

    source: SourceAudio
    cutoff_hz: int | None
    dismissed: bool
    no_better: bool = False


def visible_label(label: str) -> str:
    """*label* as people see it: without the dismissed and no-better-copy marks."""
    return label.removesuffix(DISMISSED_SUFFIX).removesuffix(NO_BETTER_COPY_SUFFIX)


def parse_source_label(text: str) -> ParsedSource | None:
    """Read back what ``source_label`` wrote (and the dismiss added); ``None`` when *text* is not one.

    A note in a file may be anything, so this never raises: text that is not a label is ignored.
    """
    dismissed = text.endswith(DISMISSED_SUFFIX)
    no_better = text.removesuffix(DISMISSED_SUFFIX).endswith(NO_BETTER_COPY_SUFFIX)
    parts = visible_label(text).split(", ")
    head = _LABEL_HEAD.match(parts[0])
    if head is None:
        return None
    channels: int | None = None
    cutoff_hz: int | None = None
    for part in parts[1:]:
        if (match := _LABEL_CHANNELS.match(part)) and channels is None:
            channels = int(match["channels"])
        elif (match := _LABEL_LOWPASS.match(part)) and cutoff_hz is None:
            cutoff_hz = round(float(match["khz"]) * 1000)
        else:
            return None
    source = SourceAudio(
        codec=head["codec"],
        bitrate_kbps=int(head["kbps"]) if head["kbps"] else None,
        sample_rate=round(float(head["khz"]) * 1000) if head["khz"] else None,
        channels=channels,
        bits_per_sample=int(head["bits"]) if head["bits"] else None,
    )
    return ParsedSource(source, cutoff_hz, dismissed, no_better)


def reacquire_reason_of_label(text: str, policy: FormatPolicy) -> str | None:
    """The re-acquire reason of a recorded source label under *policy*.

    ``None`` for a dismissed or unreadable one, and for one marked "no better copy" while the policy leaves those out.
    """
    parsed = parse_source_label(text)
    if parsed is None or parsed.dismissed or (parsed.no_better and policy.leave_out_no_better):
        return None
    return reacquire_reason(parsed.source, parsed.cutoff_hz, policy)


def first_assessment_label(label: str, policy: FormatPolicy, *, sent: bool) -> str:
    """The label to store for a song's first measurement: *label*, marked "no better copy" when it should be.

    That is when the source is lossless and still falls short (whether or not the policy leaves such songs out),
    and a request to Lidarr for its folder was taken, so the lossless copy that came is the one measured.
    """
    parsed = parse_source_label(label)
    if not sent or parsed is None or parsed.dismissed or parsed.no_better or not parsed.source.lossless:
        return label
    if reacquire_reason(parsed.source, parsed.cutoff_hz, policy) is None:
        return label
    return label + NO_BETTER_COPY_SUFFIX


# ── Dry-run estimate (database facts only: extension, size, duration) ──────────

_CODEC_BY_EXTENSION = {
    ".mp3": "mp3",
    ".m4a": "aac",
    ".mp4": "aac",
    ".flac": "flac",
    ".ogg": "vorbis",
    ".opus": "opus",
}

# Above this an .m4a is ALAC, not AAC (AAC tops out around 320 kbps).
_ALAC_MIN_KBPS = 500


def estimate_source(normalized_path: str, file_size: int, duration_seconds: float | None) -> SourceAudio:
    """Guess a file's audio from its extension and average bitrate, without opening it.

    The bitrate includes embedded cover art, so lossy files read a little high;
    conversion probes the real stream before deciding anything.
    """
    extension = PurePosixPath(normalized_path).suffix.lower()
    codec = _CODEC_BY_EXTENSION.get(extension, "")
    kbps = int(file_size * 8 / duration_seconds / 1000) if duration_seconds else None
    if codec == "aac" and kbps is not None and kbps >= _ALAC_MIN_KBPS:
        codec = "alac"
    return SourceAudio(
        codec=codec,
        bitrate_kbps=kbps,
        sample_rate=None,
        channels=None,
        duration_seconds=duration_seconds,
    )


def projected_size(source: SourceAudio, file_size: int, policy: FormatPolicy) -> int:
    """Expected bytes after conversion (audio only; cover art adds a little)."""
    target = policy.target_format
    if target.lossless or not source.duration_seconds:
        return file_size
    return int(source.duration_seconds * policy.target_kbps * 1000 / 8)


def target_paths(path: str, normalized_path: str, policy: FormatPolicy) -> tuple[str, str]:
    """The converted file's stored path and library-relative path (same folder, new extension)."""
    extension = policy.target_format.extension
    stem_path = path[: -len(PurePosixPath(path).suffix)] if PurePosixPath(path).suffix else path
    stem_norm = (
        normalized_path[: -len(PurePosixPath(normalized_path).suffix)]
        if PurePosixPath(normalized_path).suffix
        else normalized_path
    )
    return stem_path + extension, stem_norm + extension
