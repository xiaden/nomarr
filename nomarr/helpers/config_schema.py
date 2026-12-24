"""Config schema registry — single source of truth for all config keys.

This module defines the typed dataclasses, defaults, UI metadata, and derived
key sets that ConfigService and the web frontend consume.  Nothing else in the
codebase should hard-code config key names or defaults.

Architecture:
    StaticConfig  — frozen, startup-only (paths, admin password)
    DynamicConfig — mutable, web-editable (worker count, flags, API creds)
    DYNAMIC_FIELD_META — UI labels/descriptions co-located with DynamicConfig
    LibraryConfigFields — per-library document sub-schema (TypedDict)
"""

import dataclasses
from dataclasses import dataclass
from typing import Literal, TypedDict

from nomarr.helpers.constants.genre_families import DEFAULT_GENRE_FAMILIES
from nomarr.helpers.constants.seasons import DEFAULT_KEPT_OUT, SEASONS

# Per-codec bitrate bars for flagging a lossy source as worth re-acquiring
# (roughly where each codec matches Opus 160k); "other" covers the rest.
DEFAULT_REACQUIRE_KBPS = "mp3:224, aac:192, vorbis:192, opus:160, other:256"

# ---------------------------------------------------------------------------
# Static config — set once via file / ENV, never changed at runtime
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class StaticConfig:
    """Startup-only configuration values.

    Set via config.yaml or environment variables during bootstrap.
    Never exposed to the web UI.  Never mutated after startup.
    """

    models_dir: str = "/app/models"
    library_root: str = "/media"
    admin_password: str | None = None


# ---------------------------------------------------------------------------
# Dynamic config — web-editable, stored in DB, read from cache
# ---------------------------------------------------------------------------


@dataclass
class DynamicConfig:
    """User-configurable settings editable via the web UI.

    Stored in PostgreSQL (JSONB), cached in-memory by ConfigService.
    Defaults here match the bootstrap defaults that seed the DB on first run.
    """

    calibrate_heads: bool = False
    tagger_worker_count: int | None = None  # most workers (1-8); None = as many as the machine has room for
    spotify_client_id: str | None = None
    spotify_client_secret: str | None = None
    navidrome_api_url: str | None = None
    navidrome_api_user: str | None = None
    navidrome_api_password: str | None = None
    lidarr_enabled: bool = False
    lidarr_url: str | None = None
    lidarr_api_key: str | None = None
    lidarr_path_map: str = ""
    lidarr_add_artists: bool = False
    m3u_output_path: str = ""

    # Personal playlists
    pp_backbone_id: str = "effnet"
    pp_half_life_days: float = 30.0
    pp_max_songs: int = 50
    pp_min_songs: int = 10
    pp_max_genre_playlists: int = 5
    pp_max_clusters: int = 10
    pp_artist_repeat_step: float = 0.18
    mood_mix_half_life_days: float = 7.0
    pp_genre_families: str = DEFAULT_GENRE_FAMILIES
    seasonal_windows: str = ""  # empty = every season's default dates
    seasonal_kept_out: str = DEFAULT_KEPT_OUT

    # Format conversion (Curate → Formats)
    format_target: str = "opus"
    format_target_kbps: int = 160
    format_convert_lossless: bool = True
    format_convert_lossy: bool = True
    format_skip_lossy_below_kbps: int = 0
    format_downmix_stereo: bool = True
    format_reacquire_kbps: str = DEFAULT_REACQUIRE_KBPS
    format_reacquire_cutoff_khz: float = 19.0
    format_workers: int = 2


# ---------------------------------------------------------------------------
# UI metadata for DynamicConfig fields
# ---------------------------------------------------------------------------


class FieldMeta(TypedDict, total=False):
    """UI metadata for a single config field."""

    label: str  # required
    description: str
    ui_type: Literal["text", "password", "boolean", "select", "number"]
    options: list[dict[str, str]]  # for select fields: [{value, label}]


DYNAMIC_FIELD_META: dict[str, FieldMeta] = {
    "calibrate_heads": {
        "label": "Auto-Calibrate Heads",
        "description": "Automatically calibrate tag thresholds for optimal results",
        "ui_type": "boolean",
    },
    "tagger_worker_count": {
        "label": "Analysis workers",
        "description": "The most worker processes that analyse songs at once (1-8); empty: chosen automatically",
        "ui_type": "text",
    },
    "spotify_client_id": {
        "label": "Spotify Client ID",
        "description": "From https://developer.spotify.com/dashboard - for playlist import",
        "ui_type": "text",
    },
    "spotify_client_secret": {
        "label": "Spotify Client Secret",
        "description": "From https://developer.spotify.com/dashboard - keep this private",
        "ui_type": "password",
    },
    "navidrome_api_url": {
        "label": "Navidrome API URL",
        "description": "Navidrome server URL (e.g. http://navidrome:4533)",
        "ui_type": "text",
    },
    "navidrome_api_user": {
        "label": "Navidrome Username",
        "description": "Navidrome admin username for API access",
        "ui_type": "text",
    },
    "navidrome_api_password": {
        "label": "Navidrome Password",
        "description": "Navidrome admin password for API access",
        "ui_type": "password",
    },
    "lidarr_enabled": {
        "label": "Lidarr connection",
        "description": "Let Nomarr tell Lidarr about files it converts and ask it to fetch better copies. Off by default.",
        "ui_type": "boolean",
    },
    "lidarr_url": {
        "label": "Lidarr URL",
        "description": "Where Lidarr answers, e.g. http://lidarr:8686",
        "ui_type": "text",
    },
    "lidarr_api_key": {
        "label": "Lidarr API key",
        "description": "Lidarr's Settings > General > API key. Stored sealed, never shown again.",
        "ui_type": "password",
    },
    "lidarr_path_map": {
        "label": "Lidarr path mapping",
        "description": "Leave empty at first: Nomarr looks under Lidarr's own root folders. Fill it in only if songs "
        "Lidarr does have come back as not in its library. Comma-separated lidarr:nomarr prefix pairs, e.g. /data/media/music:/music",
        "ui_type": "text",
    },
    "lidarr_add_artists": {
        "label": "Add missing artists to Lidarr",
        "description": "When a song is sent to Lidarr and Lidarr lacks its artist, add the artist, unmonitored, if "
        "exactly one has the folder's name. Off by default.",
        "ui_type": "boolean",
    },
    "m3u_output_path": {
        "label": "M3U Output Path",
        "description": (
            "Directory path (relative to library root) where M3U playlist files are "
            "saved. Leave empty to disable M3U file output."
        ),
        "ui_type": "text",
    },
    # -- Personal playlists --
    "pp_backbone_id": {
        "label": "Backbone ID",
        "description": "Embedding backbone model ID used for similarity calculations",
        "ui_type": "text",
    },
    "pp_half_life_days": {
        "label": "Recency Half-Life (days)",
        "description": "Half-life in days for exponential time-decay weighting of play history",
        "ui_type": "number",
    },
    "pp_max_songs": {
        "label": "Max Songs per Playlist",
        "description": "Maximum number of songs in each generated playlist",
        "ui_type": "number",
    },
    "pp_min_songs": {
        "label": "Min Songs per Playlist",
        "description": "Minimum number of songs required to create a playlist",
        "ui_type": "number",
    },
    "pp_max_genre_playlists": {
        "label": "Max Genre Playlists",
        "description": "Maximum number of genre-focused playlists to generate per run",
        "ui_type": "number",
    },
    "pp_max_clusters": {
        "label": "Max Taste Clusters",
        "description": "Maximum number of genre clusters per taste profile. Caps ANN query count to clusters x 4 builders.",
        "ui_type": "number",
    },
    "pp_artist_repeat_step": {
        "label": "Artist Spread",
        "description": (
            "How far each song already taken from an artist pushes that artist's next song back, "
            "as a share of the playlist length (0.18 = 9 places in 50). 0 keeps pure similarity order."
        ),
        "ui_type": "number",
    },
    "pp_genre_families": {
        "label": "Genre Families",
        "description": (
            "Genre mixes are one per family. 'Family: keyword, keyword | Family: ...'; a genre tag joins the first "
            "family with a keyword starting one of its words, else the family its songs most often also carry. "
            "Empty = one mix per genre tag."
        ),
        "ui_type": "text",
    },
    "seasonal_windows": {
        "label": "Season Dates",
        "description": (
            "When each season's mix is built. 'season: MM-DD to MM-DD | season: ...'; the seasons are "
            f"{', '.join(SEASONS)}. A season left out keeps its default, an end before the start runs into the "
            "next year, and easter-47 is the day 47 days before Easter."
        ),
        "ui_type": "text",
    },
    "seasonal_kept_out": {
        "label": "Seasons kept out of everyday mixes",
        "description": (
            "Seasons whose confirmed songs play only in their own mix, as 'season | season'. Empty lets every song "
            "play all year."
        ),
        "ui_type": "text",
    },
    "format_target": {
        "label": "Convert to",
        "description": "Format Curate's format conversion writes: Opus, AAC (.m4a), MP3 or FLAC.",
        "ui_type": "select",
        "options": [
            {"value": "opus", "label": "Opus"},
            {"value": "aac", "label": "AAC (.m4a)"},
            {"value": "mp3", "label": "MP3"},
            {"value": "flac", "label": "FLAC"},
        ],
    },
    "format_target_kbps": {
        "label": "Bitrate (kbps)",
        "description": "Target bitrate for lossy formats (VBR for Opus). Ignored for FLAC.",
        "ui_type": "number",
    },
    "format_convert_lossless": {
        "label": "Convert lossless files",
        "description": "FLAC, ALAC, WAV and other lossless files are converted.",
        "ui_type": "boolean",
    },
    "format_convert_lossy": {
        "label": "Convert lossy files",
        "description": "MP3, AAC, Vorbis and other lossy files are converted (never to FLAC).",
        "ui_type": "boolean",
    },
    "format_skip_lossy_below_kbps": {
        "label": "Keep lossy files under (kbps)",
        "description": "Lossy files under this bitrate are left as they are. 0 converts them all.",
        "ui_type": "number",
    },
    "format_downmix_stereo": {
        "label": "Downmix surround to stereo",
        "description": "Files with more than two channels come out stereo.",
        "ui_type": "boolean",
    },
    "format_reacquire_kbps": {
        "label": "Re-acquire under (kbps per codec)",
        "description": "Lossy sources under these bitrates are flagged for re-acquiring, e.g. 'mp3:224, aac:192, other:256'.",
        "ui_type": "text",
    },
    "format_reacquire_cutoff_khz": {
        "label": "Re-acquire lowpass under (kHz)",
        "description": "Files whose spectrum stops dead under this frequency (an upconverted or fake lossless file) "
        "are flagged for re-acquiring. 0 turns the check off.",
        "ui_type": "number",
    },
    "format_workers": {
        "label": "Conversion workers",
        "description": "Files encoded at once. Each takes one CPU core.",
        "ui_type": "number",
    },
    "mood_mix_half_life_days": {
        "label": "Mood Mix Seed Half-Life (days)",
        "description": (
            "Nightly mood mixes are seeded from recent plays of songs carrying the mood; "
            "a play this many days old counts half as much as one today."
        ),
        "ui_type": "number",
    },
}

# Drift guard: every DynamicConfig field must have metadata and vice-versa.
_dynamic_field_names = {f.name for f in dataclasses.fields(DynamicConfig)}
assert set(DYNAMIC_FIELD_META) == _dynamic_field_names, (
    f"DYNAMIC_FIELD_META keys != DynamicConfig fields: "
    f"extra_meta={set(DYNAMIC_FIELD_META) - _dynamic_field_names}, "
    f"missing_meta={_dynamic_field_names - set(DYNAMIC_FIELD_META)}"
)

# ---------------------------------------------------------------------------
# Derived key sets — ConfigService imports these instead of maintaining its own
# ---------------------------------------------------------------------------

STATIC_KEYS: frozenset[str] = frozenset(f.name for f in dataclasses.fields(StaticConfig))
DYNAMIC_KEYS: frozenset[str] = frozenset(f.name for f in dataclasses.fields(DynamicConfig))
ALL_CONFIG_KEYS: frozenset[str] = STATIC_KEYS | DYNAMIC_KEYS
WEB_EDITABLE_KEYS: frozenset[str] = DYNAMIC_KEYS  # all dynamic keys are web-editable
# Read from file/env at startup only, never stored: the first admin password is a credential.
BOOTSTRAP_ONLY_KEYS: frozenset[str] = frozenset({"admin_password"})
STORED_CONFIG_KEYS: frozenset[str] = ALL_CONFIG_KEYS - BOOTSTRAP_ONLY_KEYS
OBSERVABLE_KEYS: frozenset[str] = frozenset({"tagger_worker_count"})
"""Keys that support runtime subscription via ConfigService.subscribe().

Only keys listed here can be subscribed to.  Adding a key to this set is
an explicit acknowledgment that consumers can react to mid-runtime changes
safely.
"""


# ---------------------------------------------------------------------------
# Per-library config schema
# ---------------------------------------------------------------------------

_VALID_WRITE_MODES = frozenset({"none", "minimal", "full"})
