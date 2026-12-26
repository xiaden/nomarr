# Home

**The pipeline from files to tags, what needs you, and everything it is doing now**

![Home](../screenshots/home.png)

Home is the pipeline. Nomarr works through four steps on its own; Home shows where each library is, tells you if anything needs you, and holds the controls for each step.

## The quick path

At the top is one status line, for example "Everything is up to date" or "Listening to your music". Under it, **Needs you** lists anything only you can fix, each with the button that fixes it. Once Nomarr has listened to at least one song, three buttons follow: **Make a mix**, **Find a song** and **Things to check**. After that come the four steps, in order:

1. **Read files** - scan the music folder: what is there, what changed, existing tags, and an audio fingerprint so moved files are recognised
2. **Analyse** - run the ML models on every song that still needs tags. Each song gets its moods as soon as it is analysed. When moods have to be decided again (a release with new values, or a changed cut-off), the update shows here as **Updating moods**
3. **Prepare search** - make songs findable by how they sound: similar songs, the map, and search by description in [Explore](explore.md). Songs join every few minutes while the analysis goes on
4. **Write tags** - write the results into the audio files as `nom:` tags, if the library allows it

Press a step to open it. An open step explains what it does, shows live progress and holds its controls. A link such as `/?step=search` opens a step straight away. The first three steps work on Nomarr's database; only Write tags changes files on disk.

With several libraries, each step lists them one by one.

### Your library

Beside the steps, your library turns slowly in 3D. Every dot is a song, songs that sound alike sit together, and the colour is the song's strongest mood. During a first analysis the map appears after a few minutes and grows; the colours appear as songs are analysed. Drag to turn it yourself, tap a mood under it to single that mood out, or stop it with the button in its corner. If your system asks for less motion, it stands still until you start it. **Explore the map** opens the flat map in [Explore](explore.md), where you can pick songs and draw playlists.

### First run

With no libraries, Home is titled **Welcome to Nomarr** and shows a three-question setup: your music folder, whether Nomarr may write into your files, and whether to keep watching. Then it starts the first scan. You can add more libraries later in [Settings](settings.md), under Libraries.

### The moods note

Once the first songs are ready, a box appears at the top: **How your moods are decided**. It says that each song is compared with a broad collection of songs, not only with your own music. Dismiss it with the X. It will not return unless you use **Replay introductions** in [Settings](settings.md), under App.

### Where else things are

- The header's activity line shows what is running and links here. On a phone the five areas sit in a bottom bar, and the Settings gear and the Simple/Expert switch stay in the top bar.
- Every control Home shows is the same control as in [Settings](settings.md): change a library's write mode in either place.
- Rebuilding search indexes is in Settings, under Indexes. Text search vectors are made by **Prepare search** here and by the same row there.

## Power tools

In Simple mode the power tools of each step (full rescan, repair tags, cut-offs, write authority) are folded under **More controls**; Expert shows them open. Destructive actions stay behind a confirm.

## Auto-write setting

Each library has two settings that control file writeback, in the Write tags step:

- **Write tags into files** - `none`, `minimal` or `full`. `none` keeps results inside Nomarr and the Write tags step shows as skipped. `minimal` writes the mood tiers. `full` (also each head's score as a `nom:<label>` tag) cannot be chosen in the UI yet, because those scores still move each time moods are updated.
- **Write automatically after analysis** (`library_auto_write`) - decides what happens once analysis (and any mood update) finishes.

With auto-write on, Nomarr starts file writeback by itself when the library has tags waiting. With it off, Nomarr stops at "Analysed - tags ready to write" and waits for **Write tags**.

Turn auto-write on when you trust the current moods for that library and want a hands-off flow. Leave it off when you want to review tags in Nomarr before they reach your files, or use Nomarr mainly for curation and reporting. If you turn it on while tags are waiting (the write step is `not_written`), Nomarr starts writing at once; changing the write mode of a library that has auto-write on does the same when tags are waiting. If you turn it off while a write runs, Nomarr asks the write to stop gracefully; unwritten files stay pending and resumable.

## The two-phase tag model

Nomarr treats tag work as two separate phases. In **database curation** it analyses your music, stores model outputs and curates the tags inside its database; this decides what the tags should be. In **file writeback** it copies the curated tags into your audio files, after checking the file has not changed since it was scanned, writing a copy, and only then swapping it in. Keeping them apart lets you inspect tags before anything touches disk, and keeps auto-write off where you want approval.

## Pipeline states

Each library tracks three independent states: reading files, analysis and tag writing. Updating moods and preparing search are not per-library states. Any of them can move backwards: new files or a changed setting put a step back to its first state, and the pipeline picks the work up again.

| Step | States |
| --- | --- |
| Read files (`scan_state`) | `not_scanned`, `scanning`, `scanned` |
| Analyse (`ml_state`) | `not_ML_processed`, `ML_processing`, `ML_processed` |
| Write tags (`tag_write_state`) | `not_written`, `writing`, `written` |

Home summarises these in one line per library: "Not scanned yet", "Reading your files", "Listening to your music", "Updating moods", "Writing tags into your files", "Analysed - tags ready to write", or "Up to date". When **Write tags into files** is `none`, the write step shows as skipped and Home says "Up to date (tags kept in Nomarr only)".

The work-status API also reports one combined `state` key per library, derived from the three states (first step that still needs work): `scanning`, `scan_ready`, `ml_ready`, `ml_running`, `write_ready`, `writing`, `done`, or `idle` when nothing is recorded. `write_ready` means everything before file writeback is done and the write step has not completed, either because it has not started or because a previous run ended with files still pending.

## Other library controls

These are in Settings, under Libraries (folded under **More controls** in Simple mode), and the first two are also in the Read files step on Home:

- **Full rescan** and **Cancel scan**. The **Scan for changes** button runs a quick scan that re-reads only files whose size or modified time differ.
- **Repair tags** - marks every song for tag re-extraction and runs a full scan. Use it when tags read from files look wrong, or to read what a newer version of Nomarr reads from files (such as MusicBrainz recording IDs). ML results are kept. Edits made in Curate that are not written to the files yet are lost, so write them first.
- **Watch for changes** - `off`, `poll` or `event`. Poll checks every 5 minutes and works on any drive, including network shares. Event reacts instantly but only works on local disks. Off means you scan by hand.
- **Rename**, **Root path** and **Remove**. Removing forgets the library, its analysis, and its season marks and kept duplicates (the re-acquire list comes back from the notes in converted and dismissed files when the library is added and scanned again); your music files are not touched. A large library is removed in batches; if that is interrupted, remove it again and it carries on. A name cannot be blank. Changing the root path (and a write-mode change while a write runs) is refused with `409` while a scan or tag write runs, and nothing else in the request is applied; after the change the next scan walks every folder again so the songs move to the new root.

A scan removes a song from Nomarr only when it proves the file is gone. A folder that lists as completely empty (an unmounted share, a mount that came back empty) proves nothing, so its songs are kept; the same holds for a library root holding only Nomarr's own `.ignore` folder. Empty a folder for real by removing it, or leave other files in it. Reconcile with `delete_invalid` never removes songs of a disabled library.

## Partial writes

A tag-write run does not always finish every file. If Nomarr cannot write some files - for example because they were changed outside Nomarr, or because of a transient filesystem problem - the run ends with those files still pending instead of failing outright.

When this happens:

- The library's write step returns to `not_written` (the combined `state` reads `write_ready`), so the pending files remain resumable. Home shows "Analysed - tags ready to write" with the count of files still waiting.
- The Navidrome rescan is deliberately skipped until a later run writes every pending file.

To resume, press **Write tags** again. Nomarr attempts to write each pending file at most 3 times per run, and a new run starts with a fresh retry budget, so files still pending after one run are picked up again on the next.

Files changed by another app (a tag editor, a Lidarr retag) are skipped by a normal write. The Curate area counts them and offers to resolve them; see [Curate](curate.md#files-another-app-changed). In the Write tags step, **Write now, with authority** offers the same choice per library: **Normal** (skip files changed outside Nomarr), **Trust Nomarr** (write Nomarr's tags over same-audio files that changed elsewhere) and **Trust files** (take the tags of same-audio files that changed elsewhere; unwritten edits to those songs are lost). The last two ask before they run.

A scan or write request can also be rejected with HTTP `409 Conflict` while another lifecycle operation owns the library. The response detail includes `code`, `operation`, `scan_state`, `tag_write_state`, and `not_hydrated_count`. Do not treat this as a permanent failure: wait for the active scan/write or hydration work to finish, then retry. Automatic watchers and pipeline workers apply the same rule by deferring work so it remains resumable: a watcher scan that is refused is tried again after 30 seconds, and a second scan request while one runs gets this `409` as well.

When a pending file was changed outside Nomarr, the write result records recovery evidence and a terminal outcome. Nomarr compares the current file fingerprint with the persisted fingerprint: a matching fingerprint may be rebaselined and retried in `files` mode, or refreshed in `database` mode; a different fingerprint is replaced for re-import when that recovery intent is available. A race during the retry remains pending and resumable. Review the recovery outcome before retrying a file that is still pending.

## Starting file writeback through the API

The authenticated `POST /api/web/library/{library_name}/write-tag` endpoint starts a background write and returns HTTP `202 Accepted` immediately. Send an optional JSON object with one field, `overwrite`:

- `none` (default): use the normal write path; do not apply a recovery override to an externally modified file.
- `files`: when the external file has the same content fingerprint as the stored file, rebaseline it and retry writing the curated database tags.
- `database`: when the fingerprint is the same, refresh Nomarr's database-side metadata from the file instead of writing tags back to it.

The request object is strict: `overwrite` is the only accepted field, and its value must be one of `none`, `files`, or `database`. An omitted request body has the same effect as `{"overwrite":"none"}`. The response includes `status`, a background `task_id`, the normalized `requested_mode`, and an initial `outcome` (normally `active`):

```json
{
  "status": "started",
  "task_id": "<background-task-id>",
  "requested_mode": "files",
  "outcome": "active"
}
```

## Reading work status and recovery fields

`GET /api/web/machine-learning/work-status` returns overall activity plus a `pipeline_libraries` entry for each library. The top-level fields (`is_scanning`, `is_processing`, `is_busy`, pending/processed/total file counts, and processing velocity) support polling. Each library entry includes these lifecycle and recovery fields:

- `scan_state`, `hydration_state`, `hydration_count`, and `tag_write_state` show scan, hydration, and tag-write progress; `state` is the combined pipeline-state key described above.
- `requested_mode` records the selected recovery policy (`none`, `files`, or `database`), while `selected_run_counts` contains counts for the selected write run rather than global pending work.
- `outcome` describes the write lifecycle. Values include `active`, `written`, `partial`, `not_written`, `cancelled`, `conflict`, `indeterminate`, `raced`, `failed`, `replacement`, `deferred`, `unavailable`, and `evicted`.
- `evidence_class` explains external-change evidence: `fingerprint_same`, `fingerprint_different`, or `fingerprint_indeterminate`.
- `resumable` says whether pending work can be attempted again. `recovery_action` identifies the next handling (`none`, `manual_reconciliation`, `retry`, `adopt_database_metadata`, `project_database_to_files`, `replacement_reimport_requeue`, `deferred_retry`, or `refresh_status`). `message_code` is a machine-readable explanation code; clients should display it alongside the human-facing status rather than infer meaning from `write_outcome`.

These fields are optional while no write run has produced recovery information. Poll until `is_busy` is false, then use `outcome`, `resumable`, and `recovery_action` to decide whether to retry or review the pending files.

## What to expect in practice

For a typical library with auto-write disabled, the Home moves through:

```text
Reading your files -> Listening to your music -> Analysed - tags ready to write
```

and waits there until you click **Write tags**. With auto-write enabled, it continues:

```text
... -> Writing tags into your files -> Up to date
```

A song has its moods as soon as it is analysed. When moods have to be decided again (a release with new values, or a changed cut-off), Home shows **Updating moods** under Analyse. The update uses the stored scores and does not listen to the songs again. A restart in between carries on, and songs analysed meanwhile are included. A song whose moods cannot be stored stays waiting; Home says so under **Needs you** with the reason, and the update is not repeated by itself. **Update moods** under Analyse starts it by hand. Starting a scan while one is already running, or asking for the write mode a library already has, changes nothing: the scan is refused with `409`, and no file is queued for rewriting.

A small library needs no minimum: every song is decided as soon as it is analysed.

## Related pages

- [Getting Started](getting_started.md)
- [Curate](curate.md)
- [Settings](settings.md)
- [Deployment](deployment.md)
- [Troubleshooting](troubleshooting.md)
