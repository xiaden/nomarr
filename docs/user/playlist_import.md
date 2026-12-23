# Playlist Import Guide

**Convert Spotify and Deezer playlists to Navidrome-compatible M3U files**

---

## Overview

Nomarr's Playlist Import feature allows you to paste Spotify or Deezer playlist URLs and automatically convert them to M3U playlists by matching tracks against your local library. This bridges the gap between streaming services and your self-hosted music library.

**What this feature provides:**

- **Paste URL** to fetch playlist metadata from Spotify or Deezer
- **Automatic matching** using ISRC codes and fuzzy metadata matching
- **Match quality reporting** with a confidence score for every track and a status per match (exact, fuzzy, ambiguous, not found)
- **M3U export** compatible with Navidrome, Plex, and other music servers
- **Unmatched track list** to identify gaps in your library

---

## How It Works

```
User pastes URL
    ↓
Fetch playlist from API (Spotify/Deezer)
    ↓
Load library tracks from database
    ↓
Match tracks (Recording ID → ISRC → Exact → Fuzzy)
    ↓
Generate M3U file
    ↓
Display results & allow download
```

**Matching Strategy** (each track gets the first rule that applies):

0. **Exact, by MusicBrainz recording ID (confidence 100%)** - the track carries a MusicBrainz recording ID and a library file's tags carry the same one. Spotify and Deezer do not send recording IDs, so this rule applies to sources that do; it is tried first.
1. **Exact, by ISRC (confidence 100%)** - the track's International Standard Recording Code equals a library file's ISRC
2. **Exact, by metadata (confidence 95%)** - title and artist are identical after normalization
3. **Fuzzy (confidence 85% or more)** - title (70%) and artist (30%) are strongly similar. If a second candidate scores within 5 points, the match is reported as ambiguous instead
4. **Ambiguous (confidence 70-85%, or a near tie)** - several songs fit about equally well, or the best one is only moderately similar. Review these by hand
5. **Not found** - nothing scored 70% or better

Only exact and fuzzy matches go into the M3U file. Ambiguous and not-found tracks are left out.

**Normalization:**

- Unicode NFKC normalization
- Lowercase conversion
- Removal of "feat."/"ft." credits, and of bracketed suffixes such as "(Remastered 2011)", "(Live ...)", "(Radio Edit)", "(Mono)", "(Explicit)" and "(Bonus Track)"
- Punctuation removal for comparison

---

## Prerequisites

1. **Nomarr installed and configured** (see [Getting Started](getting_started.md))
2. **At least one library** added and scanned
3. **For Spotify playlists**: Spotify API credentials (see Configuration below)
4. **For Deezer playlists**: No additional configuration needed (public API)

---

## Configuration

### Spotify API Credentials (Required for Spotify Playlists)

To import from Spotify, you need to create a Spotify app and obtain API credentials:

**1. Create Spotify App:**

1. Go to [Spotify Developer Dashboard](https://developer.spotify.com/dashboard)
2. Log in with your Spotify account
3. Click "Create app"
4. Fill in:
   - **App Name**: "Nomarr Playlist Import" (or any name)
   - **App Description**: "Import playlists to Nomarr"
   - **Redirect URI**: `http://localhost` (not used but required)
5. Accept terms and click "Save"
6. Click "Settings" to view your credentials
7. Copy **Client ID** and **Client Secret**

**2. Add to Nomarr:**

In the web UI, open **Settings**, find the **Playlists and imports** group, and fill in **Spotify client ID** and **Spotify client secret** (these are the settings `spotify_client_id` and `spotify_client_secret`). The secret is stored on the server and never shown again. No restart is needed; credentials are read each time you match a playlist.

### Deezer (No Configuration Needed)

Deezer playlists work out of the box using their public API. No credentials required.

---

## Usage

### Web UI

1. **Open Playlists, then the Import tab**
   - Open the Nomarr web UI at `http://localhost:8356` and click **Playlists** in the navigation

2. **Paste playlist URL**
   - Copy a playlist URL from Spotify or Deezer:
     - Spotify: `https://open.spotify.com/playlist/<playlist-id>`
     - Deezer: `https://www.deezer.com/playlist/<playlist-id>`
     - Deezer short link: `https://link.deezer.com/s/<code>`
   - Paste it into the URL field

3. **Optionally pick one library**
   - By default every library is searched. Open **Search one library only** to restrict it to one

4. **Click "Match tracks"**
   - Nomarr fetches the playlist and matches tracks; the button reads "Matching..." while it works

5. **Review results**
   - A line such as "42 of 44 tracks found in your library" with a progress bar, then counts: exact, fuzzy, ambiguous, not found
   - **Not in your library** lists the tracks that were not found
   - **Every match** (an expandable section, shown in Expert mode or when pinned) lists each track with its status, the matched file's path, and a confidence from 0 to 1, with a play button to check the match by ear

6. **Download .m3u**
   - Click **Download .m3u** to save the playlist file, named `<playlist name>.m3u`. The button is disabled when nothing matched

### API

See the interactive API docs at `http://localhost:8356/docs` for programmatic usage (`POST /api/web/playlist-import/convert`, with `playlist_url` and an optional `library_id`).

---

## Supported URL Formats

### Spotify

- **Web URL**: `https://open.spotify.com/playlist/<playlist-id>`
- **URI**: `spotify:playlist:<playlist-id>`

### Deezer

- **Web URL**: `https://www.deezer.com/playlist/<playlist-id>` (a language segment such as `/en/` is accepted)
- **Short link**: `https://link.deezer.com/s/<code>` (auto-resolves to full URL)

---

## Match Quality

### Understanding Confidence Scores

- **100% (exact, ISRC)**: Perfect match via ISRC code - safe to include
- **95% (exact, metadata)**: Perfect title and artist match - safe to include
- **85%+ (fuzzy)**: Strong similarity - usually correct
- **70-85% (ambiguous)**: Moderate similarity, or a near tie between candidates - review by hand; not included in the M3U
- **Not found**: Nothing scored 70% or better

### Tips for Better Matching

1. **Ensure metadata quality**: Accurate tags improve fuzzy matching
2. **Check ISRC tags**: ISRC codes provide perfect matching when present
3. **Review ambiguous matches**: They are left out of the M3U; find the right file under **Every match** and add it by hand
4. **Import missing tracks**: Use unmatched tracks list to identify library gaps

---

## M3U File Format

Generated M3U files follow the extended M3U format, with a short header and one entry per matched track:

```m3u
#EXTM3U
#PLAYLIST:Playlist Name
# Source: https://open.spotify.com/playlist/<playlist-id>
# Converted from spotify

#EXTINF:234,Artist Name - Track Title
/path/to/music/library/Artist/Album/Track.mp3
```

Paths are the file paths as Nomarr sees them (inside the container).

**Compatible with:**

- Navidrome
- Plex
- VLC Media Player
- Most music servers and players supporting M3U

---

## Troubleshooting

### Spotify Playlists Not Working

**Problem**: "Spotify credentials not configured"

**Solution**:

1. Check that **Spotify client ID** and **Spotify client secret** are both filled in under **Settings**, **Playlists and imports**
2. Check logs for authentication errors: `docker logs nomarr`

**Problem**: "Playlist not found ... Make sure the playlist is public."

**Solution**: Only public playlists can be fetched. Make the playlist public, or copy its tracks into a new public playlist.

**Problem**: "Cannot access playlist ... 'Made For You' and personalized playlists (IDs starting with 37i9dQZF1) cannot be fetched with app credentials"

**Solution**: Spotify's own editorial and personalized playlists are not available to app credentials. Copy the tracks into a playlist of your own and import that.

**Problem**: "Failed to convert playlist" error

**Possible causes**:

- Invalid client ID or secret
- Network connectivity issues

**Solution**:

1. Verify the credentials in the Spotify Developer Dashboard
2. Check network connectivity to `api.spotify.com`

### Low Match Rates

**Problem**: Many tracks not matched or low confidence

**Solutions**:

1. **Check metadata quality**:
   - Ensure library files have accurate artist/title tags
   - Run metadata cleanup if needed

2. **Check ISRC availability**:
   - ISRC tags provide best matching
   - Consider tools like MusicBrainz Picard for ISRC tagging

3. **Library gaps**:
   - Use unmatched tracks list to identify missing albums
   - Import missing tracks to improve match rate

### Deezer Short Links Not Resolving

**Problem**: Deezer short links (`link.deezer.com`) fail to convert

**Solution**:

- Ensure Nomarr can access external URLs
- Try using the full Deezer URL instead:
  1. Open short link in browser
  2. Copy full URL from address bar
  3. Use that URL in Nomarr

---

## Limitations

1. **Spotify API Rate Limits**: Spotify enforces rate limits on API calls. Large playlists may take time to fetch.
2. **Fuzzy Matching Accuracy**: Metadata variations can cause false positives or negatives. Review fuzzy and ambiguous matches.
3. **Path Format**: Generated M3U files use absolute paths from your Nomarr library. Ensure your music server uses the same path mounting.
4. **Public Playlists Only**: Private playlists, and Spotify's own personalized playlists, are not supported.

---

## Example Workflow

### Converting a Spotify Playlist

1. **Find a public playlist on Spotify** and copy its link.

2. **Match it in Nomarr**:
   - Open **Playlists**, then **Import**
   - Paste the link and click **Match tracks**

3. **Review results**, for example "42 of 44 tracks found in your library", with the two others listed under **Not in your library**.

4. **Download the M3U**:
   - Click **Download .m3u**

5. **Import to Navidrome**:
   - Copy the M3U to Navidrome's playlists folder
   - Rescan in Navidrome
   - The playlist appears with the 42 matched tracks

---

## See Also

- Interactive API docs at `http://localhost:8356/docs` for programmatic usage
- [Navidrome Integration](navidrome.md) - Smart playlists using Nomarr tags and the plugin
- [Getting Started](getting_started.md) - Initial setup and configuration
