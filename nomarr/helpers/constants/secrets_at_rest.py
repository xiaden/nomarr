"""Sizes for settings secrets encrypted at rest (AES-256-GCM, CNSA 2.0)."""

SECRET_KEY_BYTES = 32  # AES-256
SECRET_NONCE_BYTES = 12  # GCM's standard nonce; random per seal
SEALED_PREFIX = "enc:v1:"
DEFAULT_SECRET_KEY_FILENAME = "secret.key"  # beside config.yaml unless NOMARR_SECRET_KEY_FILE names a file
