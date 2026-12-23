# Pipeline Automation

Nomarr can automate the path from a fresh library scan to calibrated tags and optional file writeback. This page explains what the pipeline does, what the **auto-write** setting controls, and how to read the pipeline progress shown in the **Pipeline** area of the web UI.

## What pipeline automation does

After you add or rescan a library, Nomarr moves through four steps, in order, on its own. They are the four steps shown on each library card in the Pipeline area (click a step to read what it does):

1. **Read files** - scan the music folder: what is there, what changed, existing tags, and an audio fingerprint so moved files are recognised
2. **Analyse** - run the ML models on every song that still needs tags
3. **Calibrate** - place each model's scores on one common scale across your whole library. Calibration starts by itself once a library has at least 100 tagged files; a smaller library stops after Analyse until you add more music and rescan
4. **Write tags** - write the results into the audio files as `nom:` tags, if the library allows it

The first three steps work on Nomarr's database. Only the last step changes files on disk. Add a library with **Add library** at the top of the Pipeline area: a three-step dialog asks for the folder ("Your music"), whether Nomarr may write into your files ("Your files"), and whether to watch for changes ("Keep watching"), then starts the first scan.

## Auto-write setting

Each library has two settings that control file writeback. Both are under **Library controls** on the library's card (an expandable section; in Simple mode it may need to be opened or pinned):

- **Write tags into files** - `none`, `minimal` or `full`. `none` keeps results inside Nomarr and the Write tags step shows as skipped. `minimal` writes the mood tiers. `full` (also each head's score as a `nom:<label>` tag) cannot be chosen in the UI yet, because those scores still move each time moods are re-calibrated.
- **automatically after analysis** (`library_auto_write`) - decides what happens once analysis and calibration finish.

With auto-write:

- **Enabled:** Nomarr starts file writeback by itself when the library has tags waiting to be written
- **Disabled:** Nomarr stops with the card reading "Analysed - tags ready to write" and a **Write tags** button; nothing is written until you click it

This setting lets you choose between a fully automatic flow and a review-first flow.

### When to enable it

Enable auto-write when:

- You trust the current calibration and tagging behavior for that library
- You want newly processed files written automatically without another click
- You prefer a hands-off workflow after the initial setup

Leave it disabled when:

- You want to review database tags before they are written into files
- You are still validating how a new library behaves
- You use Nomarr mainly for curation and reporting, not immediate file writeback

### How to enable or disable it

1. Open **Pipeline** in the web UI
2. On the library's card, open **Library controls**
3. Tick or untick **automatically after analysis**; the change is saved immediately

If you enable auto-write while the library has tags waiting to be written (its write step is `not_written`), Nomarr starts writing immediately. If you disable it while a write is running, Nomarr asks the write to stop gracefully; unwritten files stay pending and resumable.

## Pipeline states

Each library tracks four independent states, one per step. Any of them can move backwards: new files or a changed setting put a step back to its first state, and the pipeline picks the work up again.

| Step | States |
| --- | --- |
| Read files (`scan_state`) | `not_scanned`, `scanning`, `scanned` |
| Analyse (`ml_state`) | `not_ML_processed`, `ML_processing`, `ML_processed` |
| Calibrate (`calibration_state`) | `not_calibrated`, `calibrating`, `calibrated` |
| Write tags (`tag_write_state`) | `not_written`, `writing`, `written` |

The card summarises these in one line: "Not scanned yet", "Reading your files", "Listening to your music", "Calibrating moods", "Writing tags into your files", "Analysed - tags ready to write", or "Up to date". When **Write tags into files** is `none`, the write step shows as skipped and the card says "Up to date (tags kept in Nomarr only)".

The work-status API also reports one combined `state` key per library, derived from the four states (first step that still needs work): `scanning`, `scan_ready`, `ml_ready`, `ml_running`, `awaiting_calibration`, `calibrating`, `write_ready`, `writing`, `done`, or `idle` when nothing is recorded. `write_ready` means everything before file writeback is done and the write step has not completed, either because it has not started or because a previous run ended with files still pending.

## The two-phase tag model

Nomarr treats tag work as two separate phases:

### Phase 1: Database curation

Nomarr analyzes your music, stores model outputs, and curates the resulting tags inside the database. Calibration also belongs to this phase.

This phase is where Nomarr decides **what the tags should be**.

### Phase 2: File writeback

Only after database curation is complete does Nomarr write those curated tags back into your audio files. It checks that the file has not changed since it was scanned, writes a copy, and only then swaps it in.

This phase is where Nomarr decides **whether to copy the curated tags into the files on disk**.

Keeping these phases separate gives you control:

- You can inspect and work with curated tags in Nomarr before writing anything to disk
- You can disable auto-write for libraries where you want manual approval
- You can still benefit from database-side tagging even if you do not want automatic file changes

## Other library controls

Under **Library controls** you will also find:

- **Full rescan** and **Cancel scan**. The **Scan for changes** button on the card runs a quick scan that re-reads only files whose size or modified time differ.
- **Repair tags** - marks every song for tag re-extraction and runs a full scan. Use it when tags read from files look wrong, or to read what a newer version of Nomarr reads from files (such as MusicBrainz recording IDs). ML results are kept. Edits made in Curate that are not written to the files yet are lost, so write them first.
- **Watch for changes** - `off`, `poll` or `event`. Poll checks every 5 minutes and works on any drive, including network shares. Event reacts instantly but only works on local disks. Off means you scan by hand.
- **Rename**, **Root path** and **Remove**. Removing forgets the library and its analysis; your music files are not touched. A large library is removed in batches; if that is interrupted, remove it again and it carries on. A name cannot be blank. Changing the root path (and a write-mode change while a write runs) is refused with `409` while a scan or tag write runs, and nothing else in the request is applied; after the change the next scan walks every folder again so the songs move to the new root.

A scan removes a song from Nomarr only when it proves the file is gone. A folder that lists as completely empty (an unmounted share, a mount that came back empty) proves nothing, so its songs are kept; the same holds for a library root holding only Nomarr's own `.ignore` folder. Empty a folder for real by removing it, or leave other files in it. Reconcile with `delete_invalid` never removes songs of a disabled library.

## Partial writes

A tag-write run does not always finish every file. If Nomarr cannot write some files - for example because they were changed outside Nomarr, or because of a transient filesystem problem - the run ends with those files still pending instead of failing outright.

When this happens:

- The library's write step returns to `not_written` (the combined `state` reads `write_ready`), so the pending files remain resumable. The card shows "Analysed - tags ready to write" with the count of files still waiting.
- The Navidrome rescan is deliberately skipped until a later run writes every pending file.

To resume, click **Write tags** again. Nomarr attempts to write each pending file at most 3 times per run, and a new run starts with a fresh retry budget, so files still pending after one run are picked up again on the next.

Files changed by another app (a tag editor, a Lidarr retag) are skipped by a normal write. The Curate area counts them and offers to resolve them; see [Curate](curate.md#files-another-app-changed). In **Library controls**, **Write now, with authority** offers the same choice per library: **Normal** (skip files changed outside Nomarr), **Trust Nomarr** (write Nomarr's tags over same-audio files that changed elsewhere) and **Trust files** (take the tags of same-audio files that changed elsewhere; unwritten edits to those songs are lost). The last two ask before they run.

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

For a typical library with auto-write disabled, the card moves through:

```text
Reading your files -> Listening to your music -> Calibrating moods -> Analysed - tags ready to write
```

and waits there until you click **Write tags**. With auto-write enabled, it continues:

```text
... -> Calibrating moods -> Writing tags into your files -> Up to date
```

A library counts as calibrated only when none of its songs is still waiting for calibration. If a calibration run stops with an error or leaves songs behind, the library goes back to `not_calibrated` and the next run (or the next start) resumes it. A library whose analysis finishes while a run is going gets its own run when that one ends. Starting a scan while one is already running, or asking for the write mode a library already has, changes nothing: the scan is refused with `409`, and no file is queued for rewriting.

For a library below the 100-file calibration minimum, the pipeline stops after the analyse step; the Calibrate and Write tags steps stay waiting. Once you add more music and rescan, the pipeline continues from there.

## Related pages

- [Getting Started](getting_started.md)
- [Curate](curate.md)
- [Deployment](deployment.md)
- [Troubleshooting](troubleshooting.md)
