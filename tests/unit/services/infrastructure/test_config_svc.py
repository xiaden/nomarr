"""Unit tests for ``nomarr.services.config_svc``."""

from __future__ import annotations

import threading
from unittest.mock import MagicMock, patch

import pytest

from nomarr.helpers.dataclasses.app_dataclasses import ConfigOption
from nomarr.helpers.dto.config_dto import WebConfigResult
from nomarr.services.config_svc import (
    ConfigService,
)


def _make_service() -> ConfigService:
    """Build a ``ConfigService`` instance without running ``__init__``."""
    service = ConfigService.__new__(ConfigService)
    service._cache = {}
    service._subscriptions = {}
    service._background_tasks: set = set()
    service._lock = threading.Lock()
    service._write_lock = threading.Lock()
    service._logger = MagicMock()  # type: ignore[assignment]
    service._secret_key = bytes(32)
    return service


class TestWriteToDb:
    """Tests for ``ConfigService._write_to_db``."""

    @pytest.mark.spec("20261221-101950-the-configuration-in-effect-is-the-last-durably-stored-value")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_propagates_db_failure(self) -> None:
        """A failed write raises so callers cannot report success (issue #186)."""
        service = _make_service()

        with (
            patch("nomarr.services.config_svc.Database", side_effect=RuntimeError("conn failed")),
            pytest.raises(RuntimeError, match="conn failed"),
        ):
            service._write_to_db("namespace", "myns")


class TestCoerceValue:
    """Tests for conversion of web-form config values."""

    @pytest.mark.spec("20261221-073411-setting-a-configuration-value-rejects-unknown-keys-and-coerces-typed-val")
    @pytest.mark.unit
    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            ("true", True),
            ("YES", True),
            ("1", True),
            (" on ", True),
            ("false", False),
            ("NO", False),
            ("0", False),
            (" off ", False),
        ],
    )
    def test_coerces_common_boolean_strings(self, value: str, expected: bool) -> None:
        """Common boolean spellings should become actual booleans."""
        assert ConfigService._coerce_value("calibrate_heads", value) is expected

    @pytest.mark.spec("20261221-073411-setting-a-configuration-value-rejects-unknown-keys-and-coerces-typed-val")
    @pytest.mark.unit
    @pytest.mark.parametrize(
        ("key", "value"),
        [("calibrate_heads", "maybe"), ("format_target_kbps", "lots"), ("pp_half_life_days", "soon")],
    )
    def test_rejects_unparseable_typed_values(self, key: str, value: str) -> None:
        """A typed setting never caches a string it could not parse (issue #185)."""
        with pytest.raises(ValueError, match=f"Invalid value for '{key}'"):
            ConfigService._coerce_value(key, value)


class TestBootstrapAndLoad:
    """Tests for ``ConfigService._bootstrap_and_load``."""

    @pytest.mark.spec("20261221-073411-startup-seeds-absent-configuration-keys-without-overwriting-stored-value")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_seeds_missing_key_to_db(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Missing bootstrap keys should be seeded into the DB."""
        service = _make_service()
        monkeypatch.setattr(service, "_build_bootstrap_config", MagicMock(return_value={"library_root": "/test-root"}))

        with patch("nomarr.services.config_svc.Database") as mock_database:
            mock_db_instance = mock_database.return_value
            mock_db_instance.app.list_config_options = MagicMock(side_effect=[[], []])
            mock_db_instance.app.set_config_option = MagicMock()
            mock_db_instance.close = MagicMock()

            service._bootstrap_and_load()

        mock_db_instance.app.set_config_option.assert_called_once_with("library_root", "/test-root")

    @pytest.mark.spec("20261221-073411-startup-seeds-absent-configuration-keys-without-overwriting-stored-value")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_populates_cache_from_db_values(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Loaded DB values should populate the in-memory cache."""
        service = _make_service()
        monkeypatch.setattr(
            service, "_build_bootstrap_config", MagicMock(return_value={"library_root": "/bootstrap-root"})
        )

        with patch("nomarr.services.config_svc.Database") as mock_database:
            mock_db_instance = mock_database.return_value
            mock_db_instance.app.list_config_options = MagicMock(
                side_effect=[
                    [],
                    [ConfigOption(key="config_library_root", value="/myns")],
                ]
            )
            mock_db_instance.app.set_config_option = MagicMock()
            mock_db_instance.close = MagicMock()

            service._bootstrap_and_load()

        assert service._cache.get("library_root") == "/myns"

    @pytest.mark.spec("20261221-073411-startup-seeds-absent-configuration-keys-without-overwriting-stored-value")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_startup_fails_when_db_unavailable(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """With the DB unreachable, bootstrap raises and the cache holds no file/env values."""
        service = _make_service()
        monkeypatch.setattr(
            service, "_build_bootstrap_config", MagicMock(return_value={"library_root": "/fallback-root"})
        )

        with (
            patch("nomarr.services.config_svc.Database", side_effect=RuntimeError("no db")),
            pytest.raises(RuntimeError, match="no db"),
        ):
            service._bootstrap_and_load()

        assert not service._cache


_STORED_KEYS_SPEC = "20261222-034755-stored-configuration-holds-only-known-valid-keys-and-the-web-sees-and-ch"


class TestStoredKeys:
    """Only settings this version knows are stored; the first admin password never is.

    Values of settings that no longer exist must not stay stored: one of them was the first-start admin
    password, in plain text, after it had been changed.
    """

    @pytest.mark.spec(_STORED_KEYS_SPEC)
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_startup_deletes_stored_keys_this_version_does_not_store(self, monkeypatch: pytest.MonkeyPatch) -> None:
        service = _make_service()
        monkeypatch.setattr(service, "_build_bootstrap_config", MagicMock(return_value={}))
        stored = [
            ConfigOption(key="config_library_root", value="/music"),
            ConfigOption(key="config_pp_min_play_count", value="3"),
            ConfigOption(key="config_admin_password", value="old-plaintext"),
        ]

        with patch("nomarr.services.config_svc.Database") as mock_database:
            app = mock_database.return_value.app
            app.list_config_options = MagicMock(side_effect=[stored, stored])

            service._bootstrap_and_load()

        removed = sorted(call.args[0] for call in app.remove_config_option.call_args_list)
        assert removed == ["admin_password", "pp_min_play_count"]
        assert service._cache == {"library_root": "/music"}

    @pytest.mark.spec(_STORED_KEYS_SPEC)
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_the_first_admin_password_is_read_from_bootstrap_and_never_stored(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        service = _make_service()
        monkeypatch.setattr(
            service,
            "_build_bootstrap_config",
            MagicMock(return_value={"admin_password": "first", "library_root": "/m"}),
        )

        with patch("nomarr.services.config_svc.Database") as mock_database:
            app = mock_database.return_value.app
            app.list_config_options = MagicMock(side_effect=[[], []])

            service._bootstrap_and_load()

        assert [call.args[0] for call in app.set_config_option.call_args_list] == ["library_root"]
        assert service._cache["admin_password"] == "first"

    @pytest.mark.spec(_STORED_KEYS_SPEC)
    @pytest.mark.unit
    def test_setting_the_admin_password_as_configuration_is_refused(self) -> None:
        service = _make_service()

        with pytest.raises(ValueError, match="not an allowed config key"):
            service.set("admin_password", "new")


class TestSetCallbacks:
    """Tests for ``ConfigService.set()`` callback firing."""

    @pytest.mark.spec("20261221-101950-the-configuration-in-effect-is-the-last-durably-stored-value")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_observable_key_fires_callbacks(self) -> None:
        """set() fires registered callbacks for observable keys."""
        service = _make_service()
        cb = MagicMock()

        service.subscribe("tagger_worker_count", cb)

        with patch.object(service, "_write_to_db") as mock_write:
            service.set("tagger_worker_count", 3)

        mock_write.assert_called_once_with("tagger_worker_count", "3")
        cb.assert_called_once_with("tagger_worker_count", 3)


class TestSet:
    """Tests for ``ConfigService.set(key, value)`` happy path."""

    @pytest.mark.spec("20261221-073411-setting-a-configuration-value-rejects-unknown-keys-and-coerces-typed-val")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_raises_valueerror_for_invalid_key(self) -> None:
        """set() raises ValueError for keys not in ALL_CONFIG_KEYS."""
        service = _make_service()

        with pytest.raises(ValueError, match="not an allowed config key"):
            service.set("nonexistent_key", 1)

    @pytest.mark.spec("20261221-101950-the-configuration-in-effect-is-the-last-durably-stored-value")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_updates_cache_for_valid_key(self) -> None:
        """set() updates the in-memory cache for valid keys."""
        service = _make_service()

        with patch.object(service, "_write_to_db"):
            service.set("models_dir", "/new/path")

        assert service._cache["models_dir"] == "/new/path"

    @pytest.mark.spec("20261221-073411-setting-a-configuration-value-rejects-unknown-keys-and-coerces-typed-val")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_coerces_web_form_values_before_caching(self) -> None:
        service = _make_service()
        with patch.object(service, "_write_to_db"):
            service.set("calibrate_heads", "false")
            service.set("format_target_kbps", "192")
            service.set("pp_half_life_days", "12.5")

        assert service.get("calibrate_heads") is False
        assert service.get("format_target_kbps") == 192
        assert service.get("pp_half_life_days") == 12.5

    @pytest.mark.spec("20261221-101950-the-configuration-in-effect-is-the-last-durably-stored-value")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_failed_persist_leaves_cache_unchanged(self) -> None:
        """The live value stays on the last durable value when the DB write fails (issue #186)."""
        service = _make_service()
        service._cache["tagger_worker_count"] = 2
        callback = MagicMock()
        service._subscriptions["tagger_worker_count"] = [callback]

        with (
            patch.object(service, "_write_to_db", side_effect=RuntimeError("db down")),
            pytest.raises(RuntimeError),
        ):
            service.set("tagger_worker_count", "4")

        assert service.get("tagger_worker_count") == 2
        callback.assert_not_called()


class TestGetWorkerCount:
    """Tests for ``ConfigService.get_worker_count()``."""

    @pytest.mark.spec("20261221-073411-the-tagger-worker-count-is-the-configured-value-clamped-to-1-8")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_returns_configured_count(self) -> None:
        """get_worker_count() returns the configured value when present."""
        service = _make_service()
        service._cache = {"tagger_worker_count": 4}

        assert service.get_worker_count("tagger") == 4

    @pytest.mark.spec("20261221-073411-the-tagger-worker-count-is-the-configured-value-clamped-to-1-8")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_clamps_to_max_8(self) -> None:
        """get_worker_count() clamps to 8 when value exceeds maximum."""
        service = _make_service()
        service._cache = {"tagger_worker_count": 20}

        assert service.get_worker_count("tagger") == 8

    @pytest.mark.spec("20261221-073411-the-tagger-worker-count-is-the-configured-value-clamped-to-1-8")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_clamps_to_min_1(self) -> None:
        """get_worker_count() clamps to 1 when value is below minimum."""
        service = _make_service()
        service._cache = {"tagger_worker_count": 0}

        assert service.get_worker_count("tagger") == 1

    @pytest.mark.spec("20261221-073411-the-tagger-worker-count-is-the-configured-value-clamped-to-1-8")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_defaults_to_1_when_not_configured(self) -> None:
        """get_worker_count() defaults to 1 when key is missing from cache."""
        service = _make_service()

        assert service.get_worker_count("tagger") == 1

    @pytest.mark.spec("20261221-073411-the-tagger-worker-count-is-the-configured-value-clamped-to-1-8")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_handles_empty_string_as_default(self) -> None:
        """get_worker_count() defaults to 1 when value is an empty string."""
        service = _make_service()
        service._cache = {"tagger_worker_count": ""}

        assert service.get_worker_count("tagger") == 1


class TestGetConfigForWeb:
    """Tests for ``ConfigService.get_config_for_web()``."""

    @pytest.mark.spec("20261221-102010-reading-configuration-for-the-web-returns-only-web-editable-keys-and-nev")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_returns_only_web_editable_keys(self) -> None:
        """get_config_for_web() filters config to WEB_EDITABLE_KEYS only."""
        service = _make_service()
        service._cache = {
            "calibrate_heads": True,
            "tagger_worker_count": 2,
            "models_dir": "/test/models",  # static key — NOT web-editable
        }

        result = service.get_config_for_web()

        assert isinstance(result, WebConfigResult)
        assert "calibrate_heads" in result.config
        assert "tagger_worker_count" in result.config
        assert "models_dir" not in result.config

    @pytest.mark.spec("20261221-102010-reading-configuration-for-the-web-returns-only-web-editable-keys-and-nev")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_redacts_sensitive_keys_to_none(self) -> None:
        """get_config_for_web() redacts sensitive keys to None."""
        service = _make_service()
        service._cache = {
            "navidrome_api_password": "secret123",
            "spotify_client_secret": "topsecret",
            "calibrate_heads": False,
        }

        result = service.get_config_for_web()

        assert result.config["navidrome_api_password"] is None
        assert result.config["spotify_client_secret"] is None
        assert result.config["calibrate_heads"] is False


class TestSecretsAtRest:
    """The database holds secret settings only sealed; the running service sees plaintext."""

    @pytest.mark.spec("20261222-235345-settings-secrets-nomarr-must-use-are-stored-encrypted-with-the-key-outsi")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_a_secret_setting_is_stored_sealed_and_read_back_plain(self, monkeypatch: pytest.MonkeyPatch) -> None:
        service = _make_service()
        written: dict[str, str] = {}
        monkeypatch.setattr(service, "_write_to_db", lambda key, value: written.update({key: value}))

        service.set("spotify_client_secret", "s3cret")

        assert written["spotify_client_secret"].startswith("enc:v1:")
        assert "s3cret" not in written["spotify_client_secret"]
        assert service.get("spotify_client_secret") == "s3cret"

        monkeypatch.setattr(service, "_build_bootstrap_config", MagicMock(return_value={}))
        stored = [ConfigOption(key="config_spotify_client_secret", value=written["spotify_client_secret"])]
        with patch("nomarr.services.config_svc.Database") as mock_database:
            mock_database.return_value.app.list_config_options = MagicMock(side_effect=[stored, stored])
            reloaded = _make_service()
            reloaded._bootstrap_and_load()

        assert reloaded._cache["spotify_client_secret"] == "s3cret"

    @pytest.mark.spec("20261222-235345-settings-secrets-nomarr-must-use-are-stored-encrypted-with-the-key-outsi")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_a_stored_secret_that_does_not_decrypt_is_dropped_not_used(self, monkeypatch: pytest.MonkeyPatch) -> None:
        service = _make_service()
        monkeypatch.setattr(service, "_build_bootstrap_config", MagicMock(return_value={}))
        stored = [ConfigOption(key="config_navidrome_api_password", value="plaintext-from-before")]

        with patch("nomarr.services.config_svc.Database") as mock_database:
            app = mock_database.return_value.app
            app.list_config_options = MagicMock(side_effect=[stored, stored])
            service._bootstrap_and_load()

        assert service._cache["navidrome_api_password"] == ""
        assert [call.args[0] for call in app.remove_config_option.call_args_list] == ["navidrome_api_password"]


class TestSeededAndLoadedValuesAreTyped:
    """Values from a file, the environment or the database take their setting's declared type."""

    _SPEC = "20261222-034755-stored-configuration-holds-only-known-valid-keys-and-the-web-sees-and-ch"

    @pytest.mark.spec("20261223-194624-file-and-environment-values-fill-stored-settings-on-the-first-start-only")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_environment_spellings_load_as_typed_values_and_text_stays_text(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        service = _make_service()
        monkeypatch.setenv("NOMARR_LIDARR_ENABLED", "no")
        monkeypatch.setenv("NOMARR_TAGGER_WORKER_COUNT", "3")
        monkeypatch.setenv("NOMARR_NAVIDROME_API_USER", "12345678")
        stored: dict[str, str] = {}

        with patch("nomarr.services.config_svc.Database") as mock_database:
            app = mock_database.return_value.app
            app.list_config_options = MagicMock(
                side_effect=lambda: [ConfigOption(key=f"config_{k}", value=v) for k, v in stored.items()]
            )
            app.set_config_option = MagicMock(side_effect=lambda k, v: stored.__setitem__(k, v))
            monkeypatch.setattr(service, "_load_yaml", MagicMock(return_value={}))
            service._bootstrap_and_load()

        assert service._cache["lidarr_enabled"] is False
        assert service._cache["tagger_worker_count"] == 3
        assert service._cache["navidrome_api_user"] == "12345678"

    @pytest.mark.spec(_SPEC)
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_a_value_the_setting_cannot_hold_is_not_stored_and_the_default_is_used(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        service = _make_service()
        monkeypatch.setattr(service, "_build_bootstrap_config", MagicMock(return_value={"tagger_worker_count": "auto"}))
        stored: dict[str, str] = {}

        with patch("nomarr.services.config_svc.Database") as mock_database:
            app = mock_database.return_value.app
            app.list_config_options = MagicMock(
                side_effect=lambda: [ConfigOption(key=f"config_{k}", value=v) for k, v in stored.items()]
            )
            app.set_config_option = MagicMock(side_effect=lambda k, v: stored.__setitem__(k, v))
            service._bootstrap_and_load()

        assert service._cache["tagger_worker_count"] is None
        assert service.get_worker_count() == 1

    @pytest.mark.spec("20261223-194624-file-and-environment-values-fill-stored-settings-on-the-first-start-only")
    @pytest.mark.unit
    @pytest.mark.mocked
    def test_a_numeric_first_admin_password_stays_text(self, monkeypatch: pytest.MonkeyPatch) -> None:
        service = _make_service()
        monkeypatch.setattr(service, "_build_bootstrap_config", MagicMock(return_value={"admin_password": 12345678}))

        with patch("nomarr.services.config_svc.Database") as mock_database:
            mock_database.return_value.app.list_config_options = MagicMock(return_value=[])
            service._bootstrap_and_load()

        assert service._cache["admin_password"] == "12345678"
