"""Limits on what a client may send, and on how long what it was given keeps working."""

from __future__ import annotations

from typing import Final

MAX_REQUEST_BYTES: Final = 16 * 1024 * 1024
"""Largest request body. FastAPI reads the whole body into memory before it checks the credential, so
without a limit anyone who reaches the port could fill the memory. The largest real one, a play history
from the Navidrome plugin, is a few megabytes."""

PLAY_LINK_SPARE_SECONDS: Final = 15 * 60
"""How much longer than the song a play link works. The link's signature is in its address, which a
proxy may log, so it is short; the player asks for a new one when it runs out, for example after a
long pause."""
