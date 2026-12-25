"""Fixed sentences shown to users in place of an exception's text, which can carry paths, ids or SQL."""

#: A background job failed; the exception is in the log.
TASK_FAILED = "The job failed; the Nomarr log says why."
#: A background job's completion step failed; the exception is in the log.
TASK_COMPLETION_FAILED = "The job finished but its final step failed; the Nomarr log says why."
#: An index build failed; the exception is in the log.
INDEX_BUILD_FAILED = "The index could not be built; the Nomarr log says why."
#: The vibe backfill failed; the exception is in the log.
VIBE_BACKFILL_FAILED = "The vibe backfill failed; the Nomarr log says why."
#: A library scan crashed; the exception is in the log.
SCAN_FAILED = "The scan failed; the Nomarr log says why."

#: A request met an error nobody foresaw; the exception is in the log.
UNEXPECTED_ERROR = "Something unexpected went wrong; the Nomarr log says what."
#: A song's file could not be read or converted for the browser; the exception is in the log.
PLAYBACK_FAILED = "This song could not be prepared for playback; the Nomarr log says why."
#: A library could not be stored; the exception is in the log.
LIBRARY_CREATE_FAILED = "The library could not be created; the Nomarr log says why."
