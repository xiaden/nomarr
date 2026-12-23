#!/usr/bin/env python3
# ======================================================================
#  Config Service - Configuration loading and caching
#  - Loads config from YAML, env vars, DB configuration
#  - Caches composed config for performance
#  - Provides reload() for runtime changes
# ======================================================================

from __future__ import annotations

import dataclasses
import logging
import os
import threading
from typing import TYPE_CHECKING, Any, Literal, get_args, get_type_hints

import yaml

from nomarr.components.ml.onnx.ml_discovery_comp import compute_model_suite_hash
from nomarr.helpers.config_schema import (
    ALL_CONFIG_KEYS,
    BOOTSTRAP_ONLY_KEYS,
    OBSERVABLE_KEYS,
    STORED_CONFIG_KEYS,
    WEB_EDITABLE_KEYS,
    DynamicConfig,
    StaticConfig,
)
from nomarr.helpers.constants.worker_limits import TAGGER_WORKER_COUNT_MAX, TAGGER_WORKER_COUNT_MIN
from nomarr.helpers.database_url_helper import database_url
from nomarr.helpers.dto.config_dto import ConfigResult, GetInternalInfoResult, WebConfigResult
from nomarr.helpers.dto.processing_dto import ProcessorConfig
from nomarr.helpers.season_windows_helper import parse_season_windows
from nomarr.helpers.secret_box import (
    SealedValueError,
    load_or_create_secret_key,
    open_sealed,
    seal,
    secret_key_path,
)
from nomarr.persistence.db import Database

if TYPE_CHECKING:
    from collections.abc import Callable

    from nomarr.services.worker_system_svc import WorkerSystemService

# ======================================================================
# Internal Constants (Not User-Configurable)
# ======================================================================
# These values control internal Nomarr behavior and are not exposed
# in config.yaml or environment variables. They represent operational
# parameters that users should not need to adjust.

# Tag namespace and versioning
INTERNAL_NAMESPACE = "nom"
INTERNAL_VERSION_TAG = "nom_version"

# Audio processing parameters
INTERNAL_MIN_DURATION_S = 60  # Skip tracks shorter than 60s
INTERNAL_BATCH_SIZE = 11  # Patches per batch for head inference
INTERNAL_ALLOW_SHORT = False  # Don't process files < min_duration

# API and worker settings
INTERNAL_HOST = "0.0.0.0"
INTERNAL_PORT = 8356
INTERNAL_POLL_INTERVAL = 2  # Worker queue check interval (seconds)
INTERNAL_WORKER_ENABLED = True  # Start worker on startup

# Library scanner settings
INTERNAL_LIBRARY_SCAN_POLL_INTERVAL = 10  # Library scanner poll interval (seconds)


# Key sets derived from config_schema — see nomarr.helpers.config_schema
# ALL_CONFIG_KEYS and WEB_EDITABLE_KEYS are imported at the top of this file.
_ALLOWED_CONFIG_KEYS = ALL_CONFIG_KEYS

# Keys whose values must never be transmitted to the web UI in plaintext.
# Returned as None from get_config_for_web so the frontend knows a value exists
# but cannot read it. The frontend must treat None as "unchanged" on save.
# They are also stored encrypted (nomarr.helpers.secret_box); the cache holds plaintext.
SENSITIVE_CONFIG_KEYS: frozenset[str] = frozenset(
    {
        "navidrome_api_password",
        "spotify_client_secret",
        "lidarr_api_key",
    }
)


class ConfigService:
    """Service for loading and caching application configuration.

    Architecture (post-refactor):
    - Bootstrap: defaults → YAML → ENV → seed to DB (once at startup)
    - Cache: mutable dict populated from DB after bootstrap
    - Reads: always from cache (fast, no recomposition)
    - Writes: mutate cache → cache setter triggers DB write

    DB is the durable store. Cache is the fast read path.
    """

    def __init__(self) -> None:
        """Initialize ConfigService: bootstrap config to DB, load cache."""
        self._cache: dict[str, Any] = {}
        self._lock = threading.Lock()
        self._write_lock = threading.Lock()
        self._subscriptions: dict[str, list[Callable[[str, Any], None]]] = {}
        self._logger = logging.getLogger(__name__)
        # Read (or made) now, so an unusable key file stops startup with its name.
        self._secret_key: bytes | None = load_or_create_secret_key(secret_key_path())
        self._bootstrap_and_load()

    def get_config(self) -> ConfigResult:
        """Get a snapshot of the current configuration.

        Returns:
            ConfigResult wrapping a shallow copy of the cache

        """
        with self._lock:
            return ConfigResult(config=dict(self._cache))

    def get(self, key: str, default: Any = None) -> Any:
        """Get a config value by flat key from the mutable cache.

        Args:
            key: Flat config key (e.g. "namespace", "calibrate_heads")
            default: Default value if key not found

        Returns:
            Config value (typed Python object) or default

        """
        with self._lock:
            return self._cache.get(key, default)

    def set(self, key: str, value: Any) -> None:
        """Validate, persist, then publish a config value.

        The value is coerced to its declared schema type and written to the
        database before the live cache changes, so a failed write leaves the
        cache on the last durable value. If the key is in ``OBSERVABLE_KEYS``,
        registered callbacks run after both writes.

        Args:
            key: Config key (must be in STORED_CONFIG_KEYS)
            value: Typed value, or a web-form string parsed per the schema

        Raises:
            ValueError: If the key is not allowed or the value does not parse
                as the key's declared type.
            Exception: Whatever the database raises when persistence fails.

        """
        if key not in STORED_CONFIG_KEYS:
            msg = f"Config key '{key}' is not an allowed config key"
            raise ValueError(msg)

        value = self._coerce_value(key, value)
        if key == "seasonal_windows":
            parse_season_windows(str(value))  # raises ValueError with the reason

        with self._write_lock:
            self._write_to_db(key, self._stored_form(key, str(value) if value is not None else ""))
            with self._lock:
                self._cache[key] = value
                callbacks: list[Callable[[str, Any], None]] = (
                    list(self._subscriptions.get(key, [])) if key in OBSERVABLE_KEYS else []
                )
        self._logger.info("Config '%s' updated (cache + DB)", key)

        for cb in callbacks:
            try:
                cb(key, value)
            except Exception:
                self._logger.exception("Config callback failed for key '%s'", key)

    @staticmethod
    def _coerce_value(key: str, value: Any) -> Any:
        """Convert a web-form string to the key's declared schema type.

        Raises:
            ValueError: If the string does not parse as the declared bool/int/float.

        """
        if not isinstance(value, str):
            return value
        annotation = get_type_hints(DynamicConfig).get(key, get_type_hints(StaticConfig).get(key))
        if annotation is None:
            return value
        choices = get_args(annotation)
        optional = type(None) in choices
        value_type = next((choice for choice in choices if choice is not type(None)), annotation)
        text = value.strip()
        if value_type not in (bool, int, float):
            return value
        if not text and optional:
            return None
        if value_type is bool:
            if text.lower() in ("true", "yes", "1", "on"):
                return True
            if text.lower() in ("false", "no", "0", "off"):
                return False
        else:
            try:
                return value_type(text)
            except ValueError:
                pass
        msg = f"Invalid value for '{key}': expected {value_type.__name__}, got {value!r}"
        raise ValueError(msg)

    def subscribe(self, key: str, callback: Callable[[str, Any], None]) -> None:
        """Register a callback for runtime config changes.

        The callback is called synchronously after the value has been
        written to cache and DB.  Only keys in ``OBSERVABLE_KEYS``
        can be subscribed to.

        Args:
            key: Config key to observe (must be in OBSERVABLE_KEYS).
            callback: Sync callable ``(key, new_value) -> None``.

        Raises:
            ValueError: If *key* is not in OBSERVABLE_KEYS.

        """
        if key not in OBSERVABLE_KEYS:
            msg = f"Config key '{key}' is not observable (must be one of {sorted(OBSERVABLE_KEYS)})"
            raise ValueError(msg)

        with self._lock:
            self._subscriptions.setdefault(key, []).append(callback)

        self._logger.debug("Subscribed callback for observable key '%s'", key)

    def _key(self) -> bytes:
        """The settings-secret key, read (or made, on first start) when first needed."""
        if self._secret_key is None:
            self._secret_key = load_or_create_secret_key(secret_key_path())
        return self._secret_key

    def _stored_form(self, key: str, value: str) -> str:
        """What the database holds for *value*: sealed for secret settings, as-is otherwise."""
        if key in SENSITIVE_CONFIG_KEYS and value:
            return seal(self._key(), key, value)
        return value

    def _open_stored(self, db: Database, key: str, value: str) -> str:
        """Open a stored secret setting. One that does not open is dropped, so the admin sets it again."""
        if not value:
            return value
        try:
            return open_sealed(self._key(), key, value)
        except SealedValueError:
            db.app.remove_config_option(key)
            self._logger.warning(
                "[ConfigService] Stored setting %r could not be decrypted (a different secret key?); set it again",
                key,
            )
            return ""

    def _write_to_db(self, key: str, value: str) -> None:
        """Persist a configuration value via the semantic config intent using a throwaway connection (sync).

        Raises whatever the database raises; ``set()`` relies on that to keep
        the cache from claiming a value that was never saved.
        """
        db = Database(url=database_url())
        try:
            db.app.set_config_option(key, value)
        finally:
            db.close()

    def get_internal_info(self) -> GetInternalInfoResult:
        """Get internal (read-only) configuration constants.

        These are operational parameters that are not user-configurable.

        Returns:
            GetInternalInfoResult with internal constant values

        """
        return GetInternalInfoResult(
            namespace=INTERNAL_NAMESPACE,
            version_tag=INTERNAL_VERSION_TAG,
            min_duration_s=INTERNAL_MIN_DURATION_S,
            allow_short=INTERNAL_ALLOW_SHORT,
            poll_interval=INTERNAL_POLL_INTERVAL,
            library_scan_poll_interval=INTERNAL_LIBRARY_SCAN_POLL_INTERVAL,
            worker_enabled=INTERNAL_WORKER_ENABLED,
        )

    def get_config_for_web(self, worker_service: WorkerSystemService | None = None) -> WebConfigResult:
        """Get configuration for the web UI endpoint.

        Returns only WEB_EDITABLE_KEYS subset, plus internal constants
        and live worker status. Sensitive values (passwords, secrets) are
        redacted to None — the frontend must treat None as "unchanged".

        Args:
            worker_service: Optional WorkersCoordinator to check live worker status

        Returns:
            WebConfigResult with filtered config for web UI

        """
        with self._lock:
            filtered_config = {k: v for k, v in self._cache.items() if k in WEB_EDITABLE_KEYS}
        # Redact sensitive values before sending to web UI
        for key in SENSITIVE_CONFIG_KEYS:
            if key in filtered_config:
                filtered_config[key] = None
        internal_info = self.get_internal_info()
        worker_enabled = worker_service.is_worker_system_enabled() if worker_service else internal_info.worker_enabled

        return WebConfigResult(config=filtered_config, internal_info=internal_info, worker_enabled=worker_enabled)

    def get_worker_count(self, kind: Literal["tagger"] = "tagger") -> int:
        """Get worker count for the tagger worker pool.

        Args:
            kind: Worker pool type (only "tagger" is supported)

        Returns:
            Worker count (constrained to 1-8, defaults to 1)

        Example:
            >>> config_service.get_worker_count("tagger")
            2  # from tagger_worker_count

        """
        cfg = self.get_config().config

        pool_key = f"{kind}_worker_count"
        if pool_key in cfg and cfg[pool_key] not in (None, ""):
            count = int(cfg[pool_key])
            self._logger.debug(f"[ConfigService] Using {pool_key}={count}")
            return max(TAGGER_WORKER_COUNT_MIN, min(TAGGER_WORKER_COUNT_MAX, count))

        # Default to 1
        self._logger.debug(f"[ConfigService] No {pool_key} configured, defaulting to 1 for {kind} pool")
        return 1

    # ----------------------------------------------------------------------
    # Private composition logic
    # ----------------------------------------------------------------------

    def _bootstrap_and_load(self) -> None:
        """Bootstrap config to DB and load cache from DB.

        Opens a throwaway Database connection and performs:
        1. Compose bootstrap config (defaults → YAML → ENV)
        2. Seed to DB: write keys NOT already present (preserves web UI changes)
        3. Load all config_* keys from DB into self._cache (parsed to Python types),
           deleting stored keys this version does not store (removed settings, and
           bootstrap-only keys such as the first admin password)
        4. Cache bootstrap-only keys from the file/env layers, never the DB

        Cache holds parsed Python types (bool, int, float, str).
        DB holds string representations.
        """
        bootstrap_config = self._build_bootstrap_config()

        db = Database(url=database_url())  # unreachable database: startup fails with that error
        try:
            # Batch-read existing config keys from DB
            docs = db.app.list_config_options()
            existing_keys = {str(doc.key)[7:] for doc in docs}  # Strip 'config_' prefix

            # Seed: write only keys NOT already in DB
            for key in STORED_CONFIG_KEYS:
                if key not in existing_keys and key in bootstrap_config:
                    value = bootstrap_config[key]
                    db.app.set_config_option(key, self._stored_form(key, str(value) if value is not None else ""))

            # Load: read all config_* keys back into cache
            all_docs = db.app.list_config_options()
            for meta_doc in all_docs:
                meta_key = str(meta_doc.key)
                config_key = meta_key[7:]  # Strip 'config_' prefix
                if config_key in SENSITIVE_CONFIG_KEYS:
                    self._cache[config_key] = self._open_stored(db, config_key, str(meta_doc.value))
                elif config_key in STORED_CONFIG_KEYS:
                    self._cache[config_key] = self._parse_db_value(str(meta_doc.value))
                else:
                    db.app.remove_config_option(config_key)
                    self._logger.info(
                        "[ConfigService] Removed stored setting %r: not stored by this version", config_key
                    )
            for key in BOOTSTRAP_ONLY_KEYS:
                if bootstrap_config.get(key) is not None:
                    self._cache[key] = bootstrap_config[key]

            self._logger.debug("Config bootstrap complete: %d keys loaded", len(self._cache))
        finally:
            db.close()

    @staticmethod
    def _parse_db_value(value: str) -> bool | int | float | str:
        """Parse a DB string value to the appropriate Python type."""
        if value.lower() in ("true", "false"):
            return value.lower() == "true"
        # Handle negative integers: strip optional leading minus for digit check
        stripped = value.lstrip("-")
        if stripped.isdigit() and (len(stripped) == len(value) or len(value) == len(stripped) + 1):
            return int(value)
        if value.replace(".", "", 1).replace("-", "", 1).isdigit():
            try:
                return float(value)
            except ValueError:
                return value
        return value

    def _build_bootstrap_config(self) -> dict[str, Any]:
        """Build bootstrap config from defaults → YAML → ENV (no DB).

        Called once during bootstrap. DB seeding is handled separately
        in _bootstrap_and_load(). This method only composes the file/env layers.
        """
        cfg = self._default_config()

        # 1) System-wide YAML
        self._deep_merge(cfg, self._load_yaml("/etc/nomarr/config.yaml"))

        # 1b) Container-mounted or repo-local config (common Docker layout)
        app_cfg = self._load_yaml("/app/config/config.yaml")
        if app_cfg:
            self._deep_merge(cfg, app_cfg)
        repo_cfg = self._load_yaml(os.path.join(os.getcwd(), "config", "config.yaml"))
        if repo_cfg:
            self._deep_merge(cfg, repo_cfg)

        # 2) Optional path via env
        env_path = os.getenv("CONFIG_PATH")
        if env_path:
            self._deep_merge(cfg, self._load_yaml(env_path))

        # 3) Environment variable overrides (flat -> nested mapping)
        self._apply_env_overrides(cfg)

        self._logger.debug("Bootstrap config composed; keys: %s", list(cfg.keys()))

        return cfg

    def _default_config(self) -> dict[str, Any]:
        """Base defaults for all user-configurable settings.

        Derived from StaticConfig and DynamicConfig dataclass defaults.
        These settings are exposed to users via config.yaml,
        environment variables, or database overrides.

        All other operational parameters are internal constants
        defined at module level.
        """
        return {
            **dataclasses.asdict(StaticConfig()),
            **dataclasses.asdict(DynamicConfig()),
        }

    def _deep_merge(self, base_dict: dict[str, Any], override_dict: dict[str, Any]) -> dict[str, Any]:
        """Recursively merge dict b into dict a (mutates a, returns it)."""
        for key, value in override_dict.items():
            if isinstance(value, dict) and isinstance(base_dict.get(key), dict):
                self._deep_merge(base_dict[key], value)
            else:
                base_dict[key] = value
        return base_dict

    def _load_yaml(self, path: str) -> dict[str, Any]:
        """Load a YAML file; returns {} if not found or invalid."""
        if not path or not os.path.exists(path):
            return {}
        try:
            with open(path, encoding="utf-8") as f:
                return yaml.safe_load(f) or {}
        except Exception:
            self._logger.warning("Failed to load config YAML from %s — using defaults", path, exc_info=True)
            return {}

    def _apply_env_overrides(self, cfg: dict[str, Any]) -> None:
        """Apply NOMARR_* environment variable overrides to the config dict.

        Scans os.environ for keys prefixed with NOMARR_.  Only keys present in
        ALL_CONFIG_KEYS (derived from StaticConfig + DynamicConfig) are accepted.

        Values are parsed with the same ``_parse_db_value`` logic used for
        DB reads, which correctly handles booleans, negative integers, floats,
        and plain strings.

        Internal constants cannot be overridden via environment.
        """
        for env_key, env_value in os.environ.items():
            if not env_key.startswith("NOMARR_"):
                continue

            # Normalize to lowercase key name
            key = env_key.replace("NOMARR_", "").lower()

            # Only allow whitelisted keys
            if key not in _ALLOWED_CONFIG_KEYS:
                self._logger.debug("Ignoring environment override for unknown key: %s", key)
                continue

            try:
                cfg[key] = self._parse_db_value(env_value)
            except Exception as e:
                self._logger.warning("Failed to parse env override %s=%r: %s", env_key, env_value, e)
                continue

    def make_processor_config(self) -> ProcessorConfig:
        """Build a ProcessorConfig from the current configuration.

        Contains only startup-fixed values (model paths, internal constants,
        tagger versioning). Created once and serialized to worker subprocesses.

        Returns:
            ProcessorConfig instance for injection into worker spawn.

        """
        cfg = self.get_config()
        models_dir = str(cfg.config["models_dir"])

        # Compute tagger_version dynamically from installed models
        tagger_version = compute_model_suite_hash(models_dir)

        return ProcessorConfig(
            models_dir=models_dir,
            min_duration_s=INTERNAL_MIN_DURATION_S,
            allow_short=INTERNAL_ALLOW_SHORT,
            batch_size=INTERNAL_BATCH_SIZE,
            namespace=INTERNAL_NAMESPACE,
            version_tag_key=INTERNAL_VERSION_TAG,
            tagger_version=tagger_version,
        )
