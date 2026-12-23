"""Encrypt settings secrets at rest with AES-256-GCM.

A sealed value is ``enc:v1:`` followed by base64 of ``nonce || ciphertext || tag``.
The setting's name is the associated data, so a sealed value moved to another
setting does not open. The key is a 32-byte file Nomarr makes on first start
(``NOMARR_SECRET_KEY_FILE``, or ``secret.key`` beside ``config.yaml``) and keeps
outside the database, so a database dump or backup holds no usable secret.
"""

from __future__ import annotations

import base64
import os
import secrets
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from nomarr.helpers.constants.secrets_at_rest import (
    DEFAULT_SECRET_KEY_FILENAME,
    SEALED_PREFIX,
    SECRET_KEY_BYTES,
    SECRET_NONCE_BYTES,
)

KEY_FILE_ENV = "NOMARR_SECRET_KEY_FILE"


class SecretKeyError(RuntimeError):
    """The secret key file exists but is not usable."""


class SealedValueError(ValueError):
    """A stored value is not a sealed value this key opens."""


def secret_key_path() -> Path:
    """Where the key lives: ``NOMARR_SECRET_KEY_FILE``, else beside ``config.yaml``."""
    named = os.environ.get(KEY_FILE_ENV)
    if named:
        return Path(named)
    config = Path(os.environ.get("NOMARR_CONFIG", "/app/config/config.yaml"))
    return config.parent / DEFAULT_SECRET_KEY_FILENAME


def load_or_create_secret_key(path: Path) -> bytes:
    """Read the key, making it (owner-only) when the file does not exist yet."""
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        key = secrets.token_bytes(SECRET_KEY_BYTES)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as handle:
            handle.write(key)
        return key
    try:
        key = path.read_bytes()
    except OSError as exc:
        msg = f"{KEY_FILE_ENV}: cannot read the secret key file {path}: {exc}"
        raise SecretKeyError(msg) from exc
    if len(key) != SECRET_KEY_BYTES:
        msg = f"{KEY_FILE_ENV}: the secret key file {path} must hold exactly {SECRET_KEY_BYTES} bytes"
        raise SecretKeyError(msg)
    return key


def seal(key: bytes, field: str, plaintext: str) -> str:
    """Encrypt *plaintext* for the setting *field*."""
    nonce = secrets.token_bytes(SECRET_NONCE_BYTES)
    sealed = AESGCM(key).encrypt(nonce, plaintext.encode("utf-8"), field.encode("utf-8"))
    return SEALED_PREFIX + base64.b64encode(nonce + sealed).decode("ascii")


def open_sealed(key: bytes, field: str, value: str) -> str:
    """Decrypt a value :func:`seal` made for *field*; raise :class:`SealedValueError` otherwise."""
    if not value.startswith(SEALED_PREFIX):
        msg = "not a sealed value"
        raise SealedValueError(msg)
    try:
        raw = base64.b64decode(value[len(SEALED_PREFIX) :], validate=True)
        plain = AESGCM(key).decrypt(raw[:SECRET_NONCE_BYTES], raw[SECRET_NONCE_BYTES:], field.encode("utf-8"))
    except (ValueError, InvalidTag) as exc:
        msg = "the sealed value does not open with this key and setting"
        raise SealedValueError(msg) from exc
    return plain.decode("utf-8")
