"""How many files or folders Nomarr works on at once in its thread pools."""

from __future__ import annotations

#: Files written at once when reconciling tags. Each write holds one database connection
#: while it updates state, so this stays well under the pool (5 + 10 overflow) the app shares.
WRITE_CONCURRENCY = 8

#: Files cleaned at once; like tag writes (WRITE_CONCURRENCY), well under the app's
#: database pool, since each file holds a connection only for its own calls.
CLEAN_CONCURRENCY = 8

#: Folders measured at once. Measuring stats every audio file; on a network mount each stat
#: is a round trip, so one at a time took 6.5 minutes for 46k files on the NAS.
DISCOVERY_CONCURRENCY = 8

#: Longest wait, in seconds, for a finishing calibration apply to end before the next run is
#: started for libraries analysed meanwhile. The wait only spans the end of the task's own thread.
CALIBRATION_RERUN_WAIT_S = 30.0
