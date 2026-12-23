# Navidrome Integration Guide

**Generate Smart Playlists for Navidrome Using Nomarr Tags**

---

## Overview

Nomarr connects to [Navidrome](https://www.navidrome.org/) in two ways:

- **From the web UI** (this page): build smart playlists from Nomarr's tags and download them as `.nsp` files, get the `navidrome.toml` snippet that makes Navidrome show Nomarr's tags, and let Nomarr trigger a Navidrome rescan after it writes tags.
- **Through the Navidrome plugin** (see [nomarr-navidrome-plugin](https://github.com/xiaden/nomarr-navidrome-plugin)): Instant Mix from audio similarity, scheduled personal playlists built from your listening, and one mood mix per mood. The plugin is the part that talks to Navidrome's playlists; Nomarr only returns portable track descriptors (title, artist, album, duration), so Nomarr and Navidrome only need to hold the same songs.

The web UI parts live in the **Playlists** area, in six tabs: **Smart playlists**, **Mood mix**, **Song path**, **Song alchemy**, **Import** (see [Playlist Import](playlist_import.md)) and **Navidrome**.

---

## Prerequisites

1. **Nomarr installed and running** (see [Getting Started](getting_started.md))
2. **Music library processed** (at least some tracks analyzed)
3. **Navidrome installed** and accessible over the network

**Navidrome requirements:**

- Navidrome with the Subsonic API enabled (enabled by default)
- A Navidrome user account
- Network connectivity between Nomarr and Navidrome containers (or hosts)
- For the plugin: Navidrome 0.64.2 or newer (see the plugin README)

---

## Connecting Nomarr to Navidrome

Connecting lets Nomarr trigger a Navidrome rescan after tags are written.

1. Open **Playlists**, then the **Navidrome** tab.
2. Under **Connect to Navidrome**, fill in:
    - **Navidrome address** - the base URL, with scheme and port (e.g., `http://navidrome:4533` or `https://music.example.org`)
    - **User** - your Navidrome username
    - **Password** - your Navidrome password
3. Click **Save**. Nomarr tests the connection right away.
4. Click **Test connection** at any time. A green "Connected" means Nomarr can reach Navidrome; otherwise the error is shown next to the button.

!!! tip
    If Navidrome and Nomarr both run in Docker, use the Navidrome container name and internal port (e.g., `http://navidrome:4533`). They must share a Docker network.

These three fields are stored as the settings `navidrome_api_url`, `navidrome_api_user` and `navidrome_api_password`.

If Navidrome sees your music at a different path than Nomarr does, set **Navidrome path mapping** (`navidrome_path_prefix_map`, comma-separated `from:to` pairs such as `/music:/media/music`) under **Settings**, in the **Playlists and imports** group.

### Show Nomarr's tags in Navidrome

Navidrome only shows tags it has been told about. On the **Navidrome** tab, open **Show Nomarr's tags in Navidrome**, then the `navidrome.toml` section, and click **Copy**. Add that snippet to Navidrome's `navidrome.toml`, restart Navidrome, and rescan. It maps Nomarr's `nom:` tags to fields Navidrome can filter and sort on, and smart playlists depend on it.

---

## Generating Smart Playlists

A smart playlist is a set of rules, not a fixed list: Navidrome re-evaluates it as your library changes, so new songs that match join it on their own. Build the rules on the **Smart playlists** tab, check what matches, then save the playlist file into Navidrome's playlists folder.

### Using the Rule Builder

1. Under **Rules**, choose whether to keep songs matching **all** or **any** of the rules.
2. Each rule is a tag, an operator and a value. Text tags use *contains*, *doesn't contain*, *is*, *isn't*; numbers (year, BPM) use *is*, *isn't*, *above*, *below*. Mood rules use Nomarr's tiers: `mood strict` holds only each song's strongest moods, `mood loose` the widest set. Click **Add rule** for more.
3. **What matches** shows the number of matching songs and a sample you can play.
4. Under **Save for Navidrome**, set the playlist **Name**, **At most** (the song limit, default 100) and **Order** (Shuffled, Title, Artist or Album).
5. Click **Download playlist file** to get `<name>.nsp`.

Navidrome reads smart playlists from `.nsp` files (JSON rules) in its playlists folder. Drop the file there; Navidrome picks it up on its next scan.

### Writing the query directly

The rules become a query such as:

```
tag:nom:mood-regular contains Relaxed AND tag:year > 2010
```

Open **Query** (under **Rules**) to edit it directly, for things the builder cannot express. The operators are `>`, `<`, `=`, `!=`, `contains` and `notcontains`. Groups go in parentheses and can nest up to 5 levels deep. Within one level, use either AND or OR, not both; use parentheses to combine them:

```
(tag:genre contains rock OR tag:genre contains metal) AND tag:nom:mood-strict contains Aggressive
```

Click **Back to the builder** to return to the rule builder (this discards the hand-edited query).

### Mood mix

On the **Mood mix** tab, find a seed song, pick a mood, and Nomarr lists songs tagged with that mood whose *kind* of that mood is closest to the seed's ("happy, but the same happy"), best first. Only songs that carry the mood in their `mood regular` tags (or stronger) are offered. Songs analysed after the last index build join at the next build (Research, then Moods).

### Song path

On the **Song path** tab, pick a start song and an end song and press **Make path**. Nomarr draws a line between the two songs' sound fingerprints, takes evenly spaced points along it, and picks the nearest unused song to each point, then evens out the steps so no hop is much bigger than the others. No song (or library copy of one) repeats, and each artist's next song is pushed down the list like in every Nomarr mix. **Advanced** sets the length (3 to 200, default 25), which sound model to walk through (the models listed on the page; the default is the one set by `pp_backbone_id`, `effnet` unless you changed it) and **Seasonal songs** (see below). Use **Download playlist** to get an `.m3u` file.

### Song alchemy

On the **Song alchemy** tab, pick songs for **More like these** and, optionally, **Less like these**, then press **Make mix**. The target is the sum of the songs to add minus the songs to subtract; the mix is the songs nearest to it, never the songs you picked. Each side takes up to 20 songs. **Advanced** sets a weight (0.1 to 10, default 1) per song, how many songs (1 to 200, default 50), the sound model and **Seasonal songs**.

**Seasonal songs.** Songs you confirmed as seasonal in Curate (Seasonal tab) are left out of a path or mix by default. The exception: if the start or end song of a path, or any song you add to a mix, is itself a confirmed seasonal song, the path or mix may contain seasonal songs anyway. A song you subtract does not count. Choose **include** to allow them every time.

#### Asking for the same lists from a client

The plugin API has the same two lists, but the Navidrome plugin does not call them yet; they are there for your own scripts and for later plugin versions. Both need the plugin credential (or the API key) as a bearer token and answer like `similar-track`: `{"songs": [{"title", "artist", "album", "album_artist", "duration_ms", "track_number", "disc_number", "year", "nomarr_file_key", "score"}]}`, best first, `score` being the similarity to the previous song (path) or to the target (alchemy).

`POST /api/v1/navidrome/song-path`:

| Field | Type | Description |
| ------- | ------ | ------------- |
| `start`, `end` | track descriptor | The first and last song, each a bare descriptor: `artist` is required; `title`, `album`, `album_artist`, `duration_ms`, `track_number`, `disc_number`, `year` and `nomarr_file_key` are optional. Start and end must be different songs |
| `length` | int | Songs in the path, 3 to 200, default 25 |
| `backbone_id` | string or null | Sound model; `null` uses `pp_backbone_id` |
| `seasonal_songs` | `"exclude"` or `"include"` | Default `"exclude"`; see the exception above |

`POST /api/v1/navidrome/song-alchemy`:

| Field | Type | Description |
| ------- | ------ | ------------- |
| `add` | object[] | 1 to 20 entries of the form `{"track": {<descriptor>}, "weight": 1.0}`; the weight is 0.1 to 10 and defaults to 1 |
| `subtract` | object[] | 0 to 20 entries in the same form |
| `count` | int | Songs in the mix, 1 to 200, default 50 |
| `backbone_id` | string or null | Sound model; `null` uses `pp_backbone_id` |
| `seasonal_songs` | `"exclude"` or `"include"` | Default `"exclude"`; see the exception above |

Here the songs are wrapped in `track` because each carries a weight; in `song-path` they are not. A song that is not analysed or not found answers HTTP 404, a missing sound index 503, and any other refused request (for example start and end the same song, or add and subtract cancelling out) 400. `similar-track` takes `count` (1 to 500, default 50), `backbone_id` (default `effnet`) and `seasonal_songs` the same way; `mood-mix` takes `count` (1 to 100) and `seasonal_songs`.

### Templates, static playlists and plugin pushes

These exist as API endpoints only; the web UI has no panel for them. See [API Integration](#api-integration).

---

## Plugin and personal playlists

For Instant Mix, personal playlists and mood-mix playlists inside Navidrome, install the Navidrome plugin. Its [README](https://github.com/xiaden/nomarr-navidrome-plugin) covers building it for your hostnames, installing it, enrolling it with Nomarr, and its settings.

To enrol the plugin, open **Playlists**, then the **Navidrome** tab, and click **Create enrolment code** under **Navidrome plugin**. The code works once and expires after 15 minutes; give it to the plugin, which trades it for its own credential. Plugins already signed in are listed there, and you can sign one out.

Personal playlists are built from a *taste profile*: genre-scoped clusters derived from your most-played tracks, for each Navidrome user the plugin is configured for.

| Type | Description |
| ------ | ------------- |
| `familiar` | Songs you have played frequently that match your taste profile |
| `discovery` | Unheard songs that are similar to your favourites |
| `hidden_gems` | Rarely-played songs that match your taste profile |
| `genre` | One playlist per top genre family (up to `pp_max_genre_playlists`) |
| `universal` | A broad mix blending all taste dimensions |
| `seasonal` | A season's own mix, built from your taste restricted to songs you confirmed for that season; `GET /api/v1/navidrome/seasons` lists each season's dates and whether it is in season now |

### Settings

Personal mix settings are under **Settings**, in the **Personal mixes** group (an Advanced section: in Simple mode, pin it or switch to Expert). Turn on **Generate personal mixes** (`pp_enabled`) first. The plugin must also have personal playlists enabled in its own settings.

| Setting | Default | Description |
| --------- | --------- | ------------- |
| `pp_enabled` | `false` | Enable personal playlist generation |
| `pp_backbone_id` | `effnet` | Embedding backbone used for similarity calculations |
| `pp_half_life_days` | `30` | Half-life in days for time-decay weighting of play history |
| `pp_max_songs` | `50` | Maximum songs per generated playlist |
| `pp_min_songs` | `10` | Minimum songs required for a playlist to be kept |
| `pp_max_genre_playlists` | `5` | Maximum number of genre-focused playlists per run (max: 25) |
| `pp_max_clusters` | `10` | Maximum number of genre clusters per taste profile. Caps ANN query count to clusters x 4 builders. |
| `pp_overwrite_playlists` | `true` | Replace existing playlists instead of appending |
| `pp_artist_repeat_step` | `0.18` | How far each song already taken from an artist pushes that artist's next song back, as a share of the playlist length; `0` keeps pure similarity order |
| `pp_genre_families` | built-in list | How genre mixes are grouped: `Family: keyword, keyword | Family: ...`; empty means one mix per genre tag |

### API usage

The plugin generates personal playlists with a direct API call. It authenticates with its own enrolled credential (or Nomarr's API key from **Settings**, sent as a bearer token):

```
POST /api/v1/navidrome/playlist/generate
```

Request body:

 | Field | Type | Description |
 | ------- | ------ | ------------- |
 | `user_id` | string | Navidrome user identifier (logged only) |
 | `playlist_type` | string | Exactly one of `familiar`, `discovery`, `hidden_gems`, `universal`, `genre`, `seasonal` (required) |
 | `plays` | object[] | Up to 200 plays, most played first (required). Each has `track` (`title` and `artist` required; `album`, `album_artist`, `duration_ms`, `track_number`, `disc_number` optional), `playcount` (int >= 3) and `last_played` (Unix seconds). Nomarr resolves each track to a song; plays that match no song are counted in `missing_songs` |
 | `max_songs` | int or null | Override max songs per playlist; `null` uses config |
 | `min_songs` | int or null | Override min songs per playlist; `null` uses config |
 | `season` | string | `christmas` or `halloween`; required with `playlist_type` `seasonal` and refused (HTTP 422) with any other type |
 | `seasonal_songs` | `"exclude"` or `"include"` | Default `"exclude"`: confirmed seasonal songs stay out of the playlist and out of the taste profile |
 | `max_genre_playlists` | int or null | Override max genre playlists (1-25); only with `playlist_type` `genre`, else HTTP 422; `null` uses config |

Returns `status: "ok"` with a list of generated playlists and `missing_songs`, the number of plays that matched no song (0 when all matched), or `status: "no_data"` when there is insufficient play history. Returns HTTP 422 with `status: "misconfigured"` when the Navidrome API user (`navidrome_api_user`) is not configured.

---

## Tag Vocabulary Reference

Nomarr's own tags are written with the `nom:` prefix, for example `nom:mood-strict`, `nom:mood-regular` and `nom:mood-loose`. The tag list in the rule builder is the authoritative list for your library: it offers the standard tags (artist, album, genre, year, ...) and every `nom:` tag found in your files.

If you've enabled **calibration**, mood tiers are placed on one common scale across your library, which is what makes the tiers comparable between moods.

---

## Troubleshooting

### Cannot Connect to Navidrome

**Symptoms:** **Test connection** fails, "connection refused" or timeout errors.

**Solutions:**

1. **Check the URL** - Ensure the Navidrome address is correct and includes the port (e.g., `http://navidrome:4533`)
2. **Docker networking** - If both run in Docker, they must share a network. Add Navidrome to a shared network with Nomarr.
3. **Firewall** - Ensure the Navidrome port is accessible from the Nomarr container
4. **Credentials** - Verify username and password are correct

### Plugin problems

See the plugin README's troubleshooting table: it lists each log message and its cause.

### Empty Playlist Results

**Symptoms:** **What matches** shows no songs.

**Solutions:**

1. **Check processing** - Ensure tracks have been analyzed (see **Pipeline**)
2. **Loosen the rules** - Try `mood loose` instead of `mood strict`, or use *any* instead of *all*
3. **Check calibration** - Mood tiers are only written after calibration has completed
4. **Check the tag names** - Open the tag menu in a rule to see which tags have data in your library

---

## API Integration

For programmatic access, Nomarr provides a REST API. Visit `http://localhost:8356/docs` for interactive API documentation. The `/api/web/...` endpoints need a session token (`POST /api/web/authentication/login` with the admin password).

**Key endpoints:**

 | Endpoint | Method | Description |
 | ---------- | -------- | ------------- |
 | `/api/web/navidrome/preview` | GET | Tag statistics for your library |
 | `/api/web/navidrome/tag-value` | GET | Distinct values for a specific tag |
 | `/api/web/navidrome/config` | GET | Generate `navidrome.toml` text |
 | `/api/web/navidrome/playlist/preview` | POST | Preview playlist query results |
 | `/api/web/navidrome/playlist/generate` | POST | Generate `.nsp` playlist structure |
 | `/api/web/navidrome/playlist/static` | POST | Generate static M3U playlist from `nom1` song tokens |
 | `/api/web/navidrome/playlist/push` | POST | Resolve opaque `nom1` SongLocator tokens (request `file_ids`) to portable track descriptors (the plugin pushes to Navidrome) |
 | `/api/web/navidrome/template` | GET | List available templates |
 | `/api/web/navidrome/template` | POST | Batch generate from templates |
 | `/api/web/navidrome/ping` | POST | Test Navidrome connectivity |
 | `/api/web/navidrome/status` | GET | Check if Navidrome is configured |
 | `/api/web/song-mix/path` | POST | Song path from two songs |
 | `/api/web/song-mix/alchemy` | POST | Song alchemy from songs to add and subtract |
 | `/api/web/song-mix/backbones` | GET | Sound models a path or mix can use, with their song counts |
 | `/api/web/text-search` | POST | Find songs from a description (By sound tab) |
 | `/api/web/text-search/status` | GET | Whether text search is installed and ready, and what is left to prepare |
 | `/api/web/text-search/backfill` | POST | Start making the song vectors (`/backfill/stop` stops it) |
 | `/api/web/library-map/points` | GET | The library map's points (`/status`, `/build`, `/songs`, `/colours/genre`, `/colours/mood` and `/moods` serve the rest of the tab) |
 | `/api/v1/navidrome/similar-track` | POST | Plugin: tracks similar to a seed descriptor |
 | `/api/v1/navidrome/mood-mix` | POST | Plugin: songs carrying a mood, seeded from a song or play history |
 | `/api/v1/navidrome/song-path` | POST | A path from one descriptor to another (see Song path) |
 | `/api/v1/navidrome/song-alchemy` | POST | A mix from weighted songs to add and subtract (see Song alchemy) |
 | `/api/v1/navidrome/playlist/generate` | POST | Plugin: personal playlists (see above) |
 | `/api/v1/navidrome/seasons` | GET | Plugin: each season's dates, whether it is in season now, and its song count |
 | `/api/v1/navidrome/enroll` | POST | Plugin: trade a one-time enrolment code for a credential |

---

## Example Workflow

### First-Time Setup

1. **Process your music** - Add and scan your library in Nomarr (see [Getting Started](getting_started.md) and [Pipeline Automation](pipeline.md))
2. **Connect Navidrome** - Playlists, then Navidrome, then enter address, user and password, then Save
3. **Add the tag mapping** - Copy the `navidrome.toml` snippet into Navidrome's config, restart Navidrome and rescan
4. **Install the plugin** (optional) - follow the plugin README for Instant Mix and personal playlists

### Creating Playlists

1. **Build rules** - Smart playlists tab
2. **Check what matches** before committing
3. **Download the `.nsp` file** and drop it in Navidrome's playlists folder

### Ongoing Use

- After processing new music, Nomarr triggers a Navidrome rescan once it has written every pending file
- Smart playlists update themselves in Navidrome as tags change

---

## FAQ

**Q: Do I need to set up shared volumes between Nomarr and Navidrome?**

A: No. The plugin pushes playlists into Navidrome over the network. No shared filesystem is needed for playlist delivery. However, both must be able to access the same music files at some path.

**Q: What's an .nsp file?**

A: It's a Navidrome Smart Playlist file containing a query expression. You download it from the Smart playlists tab and put it in Navidrome's playlists folder.

**Q: Do playlists update when calibration changes?**

A: Smart playlists are re-evaluated by Navidrome as tags change. After a recalibration, rewrite tags so the files carry the new mood tiers.

---

## See Also

- [Getting Started](getting_started.md) - Initial setup
- [Navidrome plugin](https://github.com/xiaden/nomarr-navidrome-plugin) - Build, install and configure the plugin
- [Playlist Import](playlist_import.md) - Import Spotify/Deezer playlists
- [Troubleshooting](troubleshooting.md) - Common issues and solutions
- Interactive API docs at `http://localhost:8356/docs`

**Navidrome resources:**

- [Navidrome Documentation](https://www.navidrome.org/docs/)
- [Smart Playlists](https://www.navidrome.org/docs/usage/playlists/)
