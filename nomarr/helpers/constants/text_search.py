"""Settings of text search: the vibe model that puts songs and words in one 512-number space."""

from __future__ import annotations

from enum import StrEnum

#: Backbone id under which the vibe vectors are stored in the ``embeddings`` table.
VIBE_BACKBONE = "vibe"

#: The audio side's sample rate and window: a song is cut into non-overlapping windows.
VIBE_SAMPLE_RATE = 32_000
VIBE_WINDOW_SECONDS = 10
VIBE_WINDOW_SAMPLES = VIBE_SAMPLE_RATE * VIBE_WINDOW_SECONDS

#: A shorter last window is kept when it is at least this long (the model's own rule).
VIBE_MIN_LAST_WINDOW_SAMPLES = 2 * VIBE_SAMPLE_RATE

#: Windows per audio model call. Measured on an RTX 2080 Ti: 8 windows run in 2.44 ms each inside a 600 MB arena cap,
#: 32 windows in 2.35 ms each but need 1,900 MB, so the small batch leaves the GPU the analysis workers share unsqueezed.
VIBE_AUDIO_BATCH = 8

#: Longest text (in tokens, instruction included) the text side reads.
VIBE_MAX_TOKENS = 256

#: Folder of the model under the models directory, and the files in it.
VIBE_MODEL_DIR = "vibe"
VIBE_AUDIO_FILE = "audio_encoder.onnx"
VIBE_TEXT_FILE = "text_encoder_int8.onnx"
VIBE_CONFIG_FILE = "config.json"
#: Written by ``scripts/tools/fetch_vibe_model.py`` once every file passed its hash: revision and SHA-256 of each file.
VIBE_MANIFEST_FILE = "manifest.json"
VIBE_TOKENIZER_FILE = "tokenizer.json"

#: Threads of the CPU text encoder (a query is one short text).
VIBE_TEXT_THREADS = 4

#: Results of a text search: the default, and the most one request may ask for.
TEXT_SEARCH_DEFAULT_LIMIT = 50
TEXT_SEARCH_MAX_LIMIT = 500

#: Longest query accepted, in characters.
TEXT_SEARCH_MAX_QUERY_CHARS = 500

#: Songs the backfill lists per database read (more when many listed songs are skipped).
VIBE_BACKFILL_BATCH = 200

#: Text vectors of recent queries kept in memory (a repeated search costs no model run).
TEXT_SEARCH_QUERY_CACHE = 64

#: The backfill moves its new vectors to the searchable (cold, indexed) tier every this many songs.
VIBE_BACKFILL_PROMOTE_EVERY = 2000

#: With a filter, a search reads this many times as many nearest songs as asked for (up to 2000), then filters.
TEXT_SEARCH_FILTER_OVERFETCH = 10

#: The text encoder (about 757 MB) is given back after this many seconds without a query (10 minutes).
TEXT_ENCODER_IDLE_SECONDS = 600

#: Songs whose file could not be read are left alone by automatic runs for this long (one day), then tried again.
VIBE_UNREADABLE_RETRY_SECONDS = 86400


class BackfillMode(StrEnum):
    """Whether the application itself may make the song vectors (one value, stored once a person changes it)."""

    ON = "on"  # the default: a step of the pipeline, which runs by itself like the others
    STOPPED = "stopped"  # a person pressed Stop: nothing starts by itself until they press Continue


STORED_BACKFILL_MODES = tuple(BackfillMode)

#: How often the application looks for songs without a vector while none are being made or analysed. The count took
#: 0.24 s on a library of 46,500 songs.
VIBE_MAINTENANCE_SECONDS = 300.0

#: Storage key of the backfill mode. Not a ``config_`` key: it is not a setting.
TEXT_SEARCH_MODE_KEY = "text_search_backfill_mode"

#: Nice value of the whole backfill process (the lowest priority), its decode threads and model included.
VIBE_BACKFILL_NICE = 19

#: Name under which the backfill process registers its GPU memory promise, as an analysis worker does under its own.
VIBE_BACKFILL_WORKER_ID = "vibe-backfill"

#: Threads that decode songs ahead of the model in the backfill, with a GPU and without. Decoding is the slow part
#: beside a GPU (about 0.7 CPU-seconds a song against 0.06 s of GPU time); without one the model is.
VIBE_BACKFILL_DECODE_THREADS_GPU = 4
VIBE_BACKFILL_DECODE_THREADS_CPU = 1

#: Decoded songs that may wait beyond the ones being decoded. A song of 3.5 minutes is about 27 MB at 32 kHz.
VIBE_BACKFILL_DECODED_AHEAD = 2

#: A run that found no room on the machine's GPU works on the CPU for this long, then tries the GPU again.
VIBE_BACKFILL_GPU_RETRY_SECONDS = 600

#: How often the backfill looks at its stop request: the supervisor (analysis workers, the process's messages) and
#: the workflow inside the process (while it waits for a decode).
VIBE_BACKFILL_POLL_SECONDS = 0.5

#: After analysis workers had work, they must stay idle this long before a backfill process starts: a process needs
#: seconds to import and load the model before it can notice a stop, so one started on every short pause between songs
#: of a trickling scan would be ended again without having made a vector.
VIBE_BACKFILL_QUIET_SECONDS = 5.0

#: A backfill process asked to stop gets this long to finish the song in hand; then it is killed (each vector is
#: committed on its own, so nothing made is lost). A stop request from the library admin waits 60 s in all, which
#: covers this, the kill and the last move to the searchable tier.
VIBE_BACKFILL_STOP_GRACE_SECONDS = 10.0

#: Once a backfill process has sent its last message it leaves at once; the supervisor waits this long for that
#: before it ends the process.
VIBE_BACKFILL_EXIT_SECONDS = 2.0

#: The backfill run fails when the model itself makes no vector for this many songs in a row (a song with audio
#: that the model cannot embed). One bad song is a bad song; this many is a broken model, and counting them all as
#: unreadable would hide every song for a day.
VIBE_BACKFILL_MODEL_FAILURES_IN_A_ROW = 5

#: An analysis worker that is about to load its models waits at most this long for the backfill to leave the GPU.
VIBE_BACKFILL_YIELD_WAIT_SECONDS = 20.0

#: Version of how a song becomes a vector (decode, windows, averaging, graph rewrite). Part of the model tag: raise
#: it when a change makes the vectors differ, and every song gets a new one.
VIBE_VECTOR_VERSION = 1

#: Intra-op threads of the backfill's CPU session. Measured on a busy 16-thread server, same 40 songs, at
#: nice 19: 1 thread took 6.7 s and 4.4 CPU-seconds a song, 2 threads 6.6 s and 5.6 CPU-seconds.
#: The analysis workers' session of the same model keeps the default (``ONNX_INTRA_OP_THREADS``).
VIBE_BACKFILL_ONNX_THREADS = 1

#: Descriptions a track is scored against to tell talk (skits, voicemails, interviews) from music.
TALK_PROMPTS = (
    "people talking, no music",
    "a comedy skit with voices and sound effects",
    "spoken word, a man speaking without music",
    "a phone call or voicemail recording",
    "dialogue between two people",
)
MUSIC_PROMPTS = (
    "a song with singing and instruments",
    "a full band playing a song",
    "rap vocals over a beat",
    "an instrumental piece of music",
    "a catchy song with a melody and a beat",
)

#: A track is talk when its best talk similarity is more than this above its best music similarity (measured on a
#: library of 46,668 songs: 399 tracks).
TALK_MARGIN = 0.03

#: Words that make a text search ask for talk (matched case-insensitively, on word boundaries; each pattern is a
#: regular expression fragment). The typed words decide, not a score: a joke scores as close to talk as a request for it.
TALK_QUERY_WORDS = (
    r"skits?",
    r"spoken",
    r"stand-?up",
    r"stand up comed(?:y|ian)",
    r"comedian",
    r"monologues?",
    r"dialog(?:ue)?",
    r"talking",
    r"conversations?",
    r"narrations?",
    r"narrators?",
    r"speech(?:es)?",
    r"interviews?",
    r"podcasts?",
    r"audiobooks?",
    r"poems?",
    r"poetry",
    r"voicemails?",
    r"phone calls?",
    r"talk show",
    r"radio host",
)
