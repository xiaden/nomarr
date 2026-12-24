"""Settings secrets sealed at rest (AES-256-GCM bound to the setting's name)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from nomarr.helpers.secret_box import (
    SealedValueError,
    SecretKeyError,
    load_or_create_secret_key,
    open_sealed,
    seal,
)

if TYPE_CHECKING:
    from pathlib import Path

_KEY = bytes(range(32))

pytestmark = [pytest.mark.unit]


@pytest.mark.spec("20261222-235350-settings-secrets-are-sealed-with-aes-256-gcm-bound-to-the-setting-s-name")
@pytest.mark.proves("so a value moved to another setting does not open")
def test_a_sealed_value_opens_only_for_its_setting_and_key() -> None:
    sealed = seal(_KEY, "spotify_client_secret", "s3cret")

    assert sealed.startswith("enc:v1:")
    assert "s3cret" not in sealed
    assert open_sealed(_KEY, "spotify_client_secret", sealed) == "s3cret"
    with pytest.raises(SealedValueError):
        open_sealed(_KEY, "navidrome_api_password", sealed)
    with pytest.raises(SealedValueError):
        open_sealed(bytes(32), "spotify_client_secret", sealed)


@pytest.mark.spec("20261222-235350-settings-secrets-are-sealed-with-aes-256-gcm-bound-to-the-setting-s-name")
@pytest.mark.proves("Settings secrets are sealed with AES-256-GCM bound to the setting's name")
def test_a_changed_or_plaintext_value_does_not_open() -> None:
    sealed = seal(_KEY, "spotify_client_secret", "s3cret")
    flipped = sealed[:-2] + ("A" if sealed[-2] != "A" else "B") + sealed[-1]

    for value in (flipped, "s3cret", "enc:v1:not-base64!"):
        with pytest.raises(SealedValueError):
            open_sealed(_KEY, "spotify_client_secret", value)


@pytest.mark.spec("20261222-235350-settings-secrets-are-sealed-with-aes-256-gcm-bound-to-the-setting-s-name")
@pytest.mark.proves("startup makes it owner-only (0600) when absent")
def test_the_key_is_made_owner_only_once_and_reused(tmp_path: Path) -> None:
    path = tmp_path / "config" / "secret.key"

    key = load_or_create_secret_key(path)

    assert len(key) == 32
    assert path.stat().st_mode & 0o777 == 0o600
    assert load_or_create_secret_key(path) == key


@pytest.mark.spec("20261222-235350-settings-secrets-are-sealed-with-aes-256-gcm-bound-to-the-setting-s-name")
@pytest.mark.proves("startup makes it owner-only (0600) when absent and fails when it is unreadable or not 32 bytes.")
def test_a_key_file_of_the_wrong_size_stops_startup_naming_the_variable(tmp_path: Path) -> None:
    path = tmp_path / "secret.key"
    path.write_bytes(b"short")

    with pytest.raises(SecretKeyError, match="NOMARR_SECRET_KEY_FILE"):
        load_or_create_secret_key(path)
