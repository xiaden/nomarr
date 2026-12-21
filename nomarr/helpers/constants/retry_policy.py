"""How many times Nomarr retries an idempotent write before it reports a failure.

Writes are idempotent, so a failed or unknown-outcome write is repeated, a bounded number of times. Retry
counts are named here, not inside the module that uses them.
"""

from __future__ import annotations

#: Attempts in total (first try included) for one mood publication batch. Each attempt
#: runs on a fresh session and re-reads the stored state, so an attempt after a write
#: that did land finds nothing to change.
MOOD_WRITE_ATTEMPTS = 3
