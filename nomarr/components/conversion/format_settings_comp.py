"""The format conversion rules (Curate → Formats) as the settings hold them.

One reader for both places that need them: the facade, which reads the live settings cache, and
the worker processes, which have only the database (the settings are stored there as text).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from nomarr.components.conversion.format_policy_comp import FormatPolicy, parse_reacquire_kbps
from nomarr.helpers.config_schema import DynamicConfig

if TYPE_CHECKING:
    from collections.abc import Callable

    from nomarr.persistence.db import Database

_DEFAULTS = DynamicConfig()
_TRUE = frozenset({"true", "yes", "1", "on"})


def policy_from_settings(get: Callable[[str, Any], Any]) -> FormatPolicy:
    """The conversion rules from *get* (``get(key, default)``, typed values).

    Raises:
        ValueError: A setting is invalid (unknown target, bitrate out of range,
            unreadable re-acquire bars).

    """
    return FormatPolicy(
        target=str(get("format_target", _DEFAULTS.format_target)).strip().lower(),
        target_kbps=int(get("format_target_kbps", _DEFAULTS.format_target_kbps)),
        convert_lossless=bool(get("format_convert_lossless", _DEFAULTS.format_convert_lossless)),
        convert_lossy=bool(get("format_convert_lossy", _DEFAULTS.format_convert_lossy)),
        skip_lossy_below_kbps=max(0, int(get("format_skip_lossy_below_kbps", 0) or 0)),
        downmix_stereo=bool(get("format_downmix_stereo", _DEFAULTS.format_downmix_stereo)),
        reacquire_kbps=parse_reacquire_kbps(str(get("format_reacquire_kbps", _DEFAULTS.format_reacquire_kbps))),
        reacquire_cutoff_hz=max(0, round(float(get("format_reacquire_cutoff_khz", 19.0) or 0) * 1000)),
        leave_out_no_better=bool(
            get("format_reacquire_leave_out_no_better", _DEFAULTS.format_reacquire_leave_out_no_better)
        ),
    )


def policy_from_database(db: Database) -> FormatPolicy:
    """The conversion rules as stored (a worker process has no settings cache).

    A setting never saved has its default. Raises ``ValueError`` as ``policy_from_settings`` does.
    """

    def get(key: str, default: Any) -> Any:
        option = db.app.get_config_option(key)
        if option is None or option.value is None:
            return default
        text = str(option.value).strip()
        if isinstance(default, bool):
            return text.lower() in _TRUE
        if isinstance(default, int):
            return int(float(text))
        if isinstance(default, float):
            return float(text)
        return text

    return policy_from_settings(get)
