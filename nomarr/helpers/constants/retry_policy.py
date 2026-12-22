"""How many times Nomarr retries an idempotent write before it reports a failure.

Writes are idempotent, so a failed or unknown-outcome write is repeated, a bounded number of times. Retry
counts are named here, not inside the module that uses them.
"""

from __future__ import annotations

#: Attempts in total (first try included) for one mood publication batch. Each attempt
#: runs on a fresh session and re-reads the stored state, so an attempt after a write
#: that did land finds nothing to change.
MOOD_WRITE_ATTEMPTS = 3

#: Automatic builds of one cache (sound neighbours, mood mix index) after the build fails:
#: attempts in total (first try included), and the wait before each retry. After the last
#: attempt Nomarr stops trying by itself, logs it, and leaves the failure on the cache's
#: status until someone presses Build (which starts the count again) or the app restarts.
CACHE_BUILD_ATTEMPTS = 3
CACHE_BUILD_RETRY_DELAYS_SECONDS = (60.0, 300.0)

#: How long a self-maintained cache trusts its last "is it out of date?" answer before asking
#: the database again (one aggregate query per check).
CACHE_STALE_CHECK_SECONDS = 60.0

#: Attempts in total (first try included) for one file's tag write during reconciliation.
MAX_WRITE_ATTEMPTS = 3
