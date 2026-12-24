# Settings

**Every setting and all maintenance, in one place**

Settings opens from the gear in the top bar. It has seven sections: **Libraries**, **Analysis**, **Playlists and Navidrome**, **Connections**, **Indexes**, **App** and **Maintenance**. On a phone the sections are a menu at the top.

## The quick path

1. Type a word into **Search settings**, such as "write", "map" or "rebuild". It looks at section names, titles, help texts and button texts. A result opens the place where the setting is, also when it is folded.
2. Change it. Switches and menus take effect at once. Text fields wait: a bar at the bottom shows **Save 1 change** (or **Save N changes**) and **Discard**. If one change fails, the error shows and the edits that did not save stay in the fields.

The address names the section (`/settings?section=indexes`), so you can bookmark one.

The controls of the pipeline (libraries, analysis, calibration, Prepare search) are the same ones as on [Home](home.md). Change them in either place.

## Libraries

For each library: whether Nomarr may write tags into its files, when it writes, how it watches for changes, and **Scan now**. Under **More controls**: full rescan, repair tags, rename and **Remove this library** (forgets the songs and their analysis; your files stay). **Add library** adds another music folder. [Home](home.md) explains what each one does.

## Analysis

- **Songs analysed at once**: **Automatic** runs as many as your GPU memory, RAM and CPU have room for. A number (1 to 8) is the most it may run.
- **Measure again** and **Apply to songs**: calibration by hand. Nomarr does both on its own once a library finishes analysis.
- **Prepare search**: progress of the vectors that let you search by description, with **Stop** and **Continue**.

Under **More controls**:

- **Cut-offs and score charts** opens [Research](research.md).

**Calibration development** (Advanced) has **Use development calibration bundles**, for calibration research. It imports versioned `*-calibration-v*.json` bundles instead of the reference ones. Leave it off unless you are doing that research.

## Playlists and Navidrome

- **Connect to Navidrome**, the **plugin** and its enrolment codes, and **Show Nomarr's tags in Navidrome**: see [Navidrome Integration](navidrome.md).
- **Save playlist files to**: a folder inside your library where generated `.m3u` files are written. Leave it empty to only offer downloads.

**Personal mixes** (Advanced). Built from a Navidrome user's play history: Nomarr finds what they play most and fills playlists with songs that sound like it.

- **Backbone**: which embedding backbone decides what "sounds like" means.
- **Recency half-life (days)**: a play this many days ago counts half as much as one today.
- **Songs per mix (max)** and **Songs per mix (min)**: a mix with fewer songs than the minimum is not created.
- **Genre mixes (max)**: cap on genre-focused mixes per run.
- **Taste clusters (max)**: how many distinct corners of someone's taste are followed.
- **Genre families**: which genre tags share a mix. Write it as `Family: keyword, keyword | Family: ...`. A tag joins the first family with a keyword that starts one of its words (Melodic Death Metal joins Metal), so put specific families before broad ones. Tags with no keyword join the family their songs usually also carry. Empty means one mix per tag.
- **Season dates**: when each season's mix is built. Write it as `season: MM-DD to MM-DD | season: ...`. The seasons are new_year, valentines, mardi_gras, st_patricks, fourth_of_july, oktoberfest, halloween and christmas; one you leave out keeps its default, the dates radio uses, so the setting can stay empty. An end before the start runs into the next year (12-20 to 01-05), and `easter-47` is the day 47 days before Easter. Whether a season's songs also play the rest of the year is set in Curate, under **Seasonal**.
- **Artist spread**: each song already in a mix from an artist pushes that artist's next song this share of the mix further back (0.18 is 9 places in a 50-song mix). Applies to every mix, Instant Mix and mood mixes. 0 turns it off.
- **Mood mix memory (days)**: nightly mood mixes start from what someone played lately in that mood. A play this many days old counts half as much.

## Connections

- **Spotify client ID** and **Spotify client secret**: let playlist import read Spotify links. Nomarr never shows a stored secret again; the box stays empty, and typing a new value replaces it. See [Playlist Import](playlist_import.md).
- **Lidarr**: off by default. See [Lidarr](lidarr.md).
- **API key**: press **Make a key** (or **New key**). The key is shown once, with a copy button. Nomarr keeps only a fingerprint, so it cannot show it again. A new key stops the old one working at once; you are asked to confirm. The key lets other programs (scripts, other music tools) use Nomarr's `/api/v1` endpoints. Anyone with it can control Nomarr, so keep it private. For the Navidrome plugin, use an enrolment code instead.

## Indexes

Lookup tables that make search and mixes fast. Nomarr builds and updates them by itself, and each row says whether its index is current, being built, not built or failed. Press **Rebuild** only if the results look wrong.

| Index | Used by |
| --- | --- |
| Library map | The map on Home and in Explore |
| Mood mixes | Mixes that start from a song and a mood |
| Sounds like its genre | The genre check in Curate |
| Song sections | Compare in Research |
| Mood subspaces | The mood experiments in Research |
| Similar songs | Find similar, song to song and blend |
| Song descriptions | Search by description |

Under **More controls**:

- **Move new vectors into the index**: normally happens by itself.
- **Library map layout**: the **Sound model** the map is drawn from and the **Edge clip** (0 to 0.2: how much of the outermost songs is pulled in to the edge). **Rebuild with these settings** draws the whole map again.

## App

- **Simple or Expert**: the same switch as in the top bar. Simple folds away controls for rare or expert use. Open a fold by hand and it stays open, remembered for your account. In Expert mode they are always open, and **Show in Simple** keeps one open in Simple mode too. Every area is reachable in both modes.
- **Replay introductions** brings back the one-time boxes you dismissed.
- **Licences** lists the licences that apply:
  - **Nomarr**: GNU AGPL v3 or later. Anyone who runs Nomarr as a service for others must give those users its complete source.
  - **Analysis models**: the Essentia models by the Music Technology Group, Universitat Pompeu Fabra, licensed CC BY-NC-SA 4.0. They may not be used commercially. For a commercial licence, contact the MTG.
  - **Modified models**: on the GPU, Nomarr runs adapted versions of these models under the same licence. The full list of changes is in `models/README.md` and in each graph's `pipeline.json`.
  - **Text search model**: the model behind search by description.
  - **Holiday song list**: built from Wikipedia (CC BY-SA 4.0), with radio staples added by hand. The list is under the same licence.
  - **Essentia library**: audio decoding uses Essentia (AGPL-3.0), built from a fork that fixes a memory leak in its audio loader. Every third-party licence is listed in `NOTICE`.

## Maintenance

**Clean up old nom: tags.** The card counts leftover tags and songs ("Nothing to clean." when there are none). **Clean up** removes `nom:` tags Nomarr did not produce itself, which were read back from your files. Nomarr's current mood tags stay. The affected songs are queued so their files are rewritten without the leftovers. Nomarr asks first.

**Danger zone** (folded). These are rarely needed and hard to take back. Each asks you to confirm.

- **Restart Nomarr**: restarts the server. Running jobs stop and resume afterwards. The page reconnects by itself.
- **Clear library data**: removes every song, tag, vector, scan and the calibration from Nomarr, for a full re-import. Your libraries and settings stay, and so do research votes and the genres you chose to keep in Curate. Season marks, duplicates you kept and re-acquire flags go with the songs. Nothing is deleted from your music files. Running work stops first. The next scan starts again from scratch. It cannot be undone.
- **Clear research data**: deletes every Compare, Duels and Moods experiment: votes, results and history. Your library, its tags and Curate's kept results are not touched. It cannot be undone.
