# Settings

**Configuration and maintenance**

Settings has no screenshot. The page runs top to bottom: display mode, configuration groups, API key, Maintenance, Danger zone, Licences.

## The quick path

1. Change the fields you want. Nothing is saved yet.
2. A bar sticks to the bottom of the page: **Save 1 change** (or **Save N changes**) and **Discard**.
3. Press Save. "Saved." appears when every change went through. If one fails, the error shows and the edits that did not save stay in the fields.

The first two groups are always visible.

**Analysis**

- **Analyse new songs automatically**: when a scan finds new or changed files, queue them for the models straight away.
- **Skip these paths**: comma-separated patterns scans pass over, for example `*/Audiobooks/*, *.tmp`.

**Playlists and imports**

- **Save playlist files to**: a folder inside your library where generated `.m3u` files are written. Leave empty to only offer downloads.
- **Navidrome path mapping**: only needed when Navidrome sees your music at a different path. Comma-separated `from:to` pairs, for example `/music:/media/music`.
- **Spotify client ID** and **Spotify client secret**: let playlist import read Spotify links. The secret is stored on the server and is never shown again; the box stays empty, and typing a new value replaces it. See [Playlist Import](playlist_import.md).

Library paths, write modes and watch modes are not here. They are set per library in Pipeline (see [The Pipeline](pipeline.md)).

## How Nomarr shows itself

At the top, the card **How Nomarr shows itself** tells you whether you are in **Simple** or **Expert** mode. The switch is in the header.

- Simple hides power tools such as thresholds, index rebuilds and raw scores.
- Expert shows them.
- Every area is reachable in both modes.

Power tools sit in boxes labelled **Advanced** (with a title). In Simple mode they are collapsed. Open one by hand and it stays open, remembered for your account. In Expert mode they are always open, and **Show in Simple** keeps a section open in Simple mode too.

**Replay introductions** brings back the one-time boxes you dismissed, such as the one on Home. It is disabled when there is nothing to replay.

## What is happening underneath

The page writes each changed field to the server one at a time. Secret fields are shown empty, and the page never displays a stored value.

## Power tools

Each of these is under **Advanced** with its group name.

**Workers**

- **Analysis workers**: how many songs are analysed in parallel (1 to 8). More workers need more GPU memory.

**Similarity search.** These tune the search index behind similar tracks. Changes apply the next time the index is rebuilt.

- **Songs per neighbourhood** (5 to 100): target size of each group in the index. Smaller groups are more precise but rebuild more slowly.
- **Search thoroughness (%)** (1 to 100): share of neighbourhoods checked per search. Higher finds more true neighbours but takes longer.

**Personal mixes.** Built from a Navidrome user's play history: Nomarr finds what they play most and fills playlists with songs that sound like it.

- **Generate personal mixes**: turns generation on.
- **Backbone**: which embedding backbone decides what "sounds like" means.
- **Recency half-life (days)**: a play this many days ago counts half as much as one today.
- **Songs per mix (max)** and **Songs per mix (min)**: a mix with fewer songs than the minimum is not created.
- **Genre mixes (max)**: cap on genre-focused mixes per run.
- **Taste clusters (max)**: how many distinct corners of someone's taste are followed.
- **Replace mixes each run**: off keeps adding to existing mixes instead.
- **Genre families**: which genre tags share a mix. Write it as `Family: keyword, keyword | Family: ...`. A tag joins the first family with a keyword that starts one of its words (Melodic Death Metal joins Metal), so put specific families before broad ones. Tags with no keyword join the family their songs usually also carry. Empty means one mix per tag.
- **Artist spread**: each song already in a mix from an artist pushes that artist's next song this share of the mix further back (0.18 is 9 places in a 50-song mix). Applies to every mix, Instant Mix and mood mixes. 0 turns it off.
- **Mood mix memory (days)**: nightly mood mixes start from what someone played lately in that mood. A play this many days old counts half as much.

**Calibration development**

- **Use development calibration bundles**: for calibration research. It imports versioned `*-calibration-v*.json` bundles instead of the reference ones. Leave it off unless you are doing that research.

## API key

The card **API key** says "A key is set." or "No key yet.". Press **Make a key** (or **New key**) to create one. The key is shown once, with a copy button. Nomarr keeps only a fingerprint, so it cannot show it again. Making a new key stops the old one working at once; you are asked to confirm.

The key lets other programs (scripts, other music tools) use Nomarr's `/api/v1` endpoints (similar tracks and playlist generation). Anyone with it can control Nomarr, so keep it private. For the Navidrome plugin, use an enrolment code instead (see [Playlists](playlists.md)).

## Maintenance

**Clean up old nom: tags.** The card counts leftover tags and songs ("Nothing to clean." when there are none). **Clean up** removes `nom:` tags Nomarr did not produce itself, which were read back from your files. Nomarr's current mood tags stay. The affected songs are queued so their files are rewritten without the leftovers. Nomarr asks first.

## Danger zone

Under **Advanced - Danger zone**. These are rarely needed and hard to take back. Each asks you to confirm.

- **Re-measure GPU memory**: Nomarr measures how much GPU memory each model needs and uses that to decide how many run at once. It measures on first run. **Re-measure** schedules a new measurement for the next time analysis starts. Do this after changing GPU or drivers.
- **Clear library data**: removes every song, tag, vector, scan and the calibration from Nomarr, for a full re-import. Your libraries and settings stay, and so do research votes and Curate's kept results. Nothing is deleted from your music files. Running work stops first. The next scan starts again from scratch. It cannot be undone.
- **Restart Nomarr**: restarts the server. Running jobs stop and resume afterwards. The page reconnects by itself.

## Licences

The **Licences** card lists the licences that apply:

- **Nomarr**: GNU AGPL v3 or later. Anyone who runs Nomarr as a service for others must give those users its complete source.
- **Analysis models**: the Essentia models by the Music Technology Group, Universitat Pompeu Fabra, licensed CC BY-NC-SA 4.0. They may not be used commercially. For a commercial licence, contact the MTG.
- **Modified models**: on the GPU, Nomarr runs adapted versions of these models under the same licence. The full list of changes is in `models/README.md` and in each graph's `pipeline.json`.
- **Essentia library**: audio decoding uses Essentia (AGPL-3.0), built from a fork that fixes a memory leak in its audio loader. Every third-party licence is listed in `NOTICE`.
