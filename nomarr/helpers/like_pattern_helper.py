"""Escaping of caller text for SQL LIKE/ILIKE patterns."""

from __future__ import annotations


def escape_like(value: str) -> str:
    """Make *value* match literally in a LIKE pattern that uses backslash as its escape character.

    Percent, underscore and backslash are ordinary characters in caller text.
    """
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
