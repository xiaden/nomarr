"""What a password a person chooses must be: long enough, short enough for bcrypt, and not a common one.

There are no rules about capitals, digits or symbols: they make passwords harder to remember, not
harder to guess.
"""

from __future__ import annotations

from functools import cache
from pathlib import Path

from nomarr.helpers.constants.password_limits import MAX_PASSWORD_BYTES, MIN_PASSWORD_LENGTH

_COMMON_PASSWORDS = Path(__file__).with_name("common_passwords.txt")


@cache
def _common_passwords() -> frozenset[str]:
    """The 10,000 most used passwords of at least 8 characters, in lower case."""
    return frozenset(_COMMON_PASSWORDS.read_text(encoding="utf-8").splitlines())


def password_problem(password: str) -> str | None:
    """Why *password* cannot be used, in words for the person choosing it; ``None`` when it can."""
    if len(password) < MIN_PASSWORD_LENGTH:
        return f"Password must be at least {MIN_PASSWORD_LENGTH} characters"
    if len(password.encode("utf-8")) > MAX_PASSWORD_BYTES:
        return f"Password must be at most {MAX_PASSWORD_BYTES} bytes (non-ASCII characters take 2-4 bytes each)"
    if password.lower() in _common_passwords():
        return "Password is one of the most used ones, so it is among the first anyone would try. Choose another"
    return None
