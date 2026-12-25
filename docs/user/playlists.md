# Playlists

**Mixes, smart playlists from your tags, and imports**

![Playlists](../screenshots/playlists.png)

The **Playlists** area has three tabs: **Make a mix** (first), **Smart playlists** and **Import**. The Navidrome side is in Settings and is covered in [Navidrome Integration](navidrome.md). Importing a Spotify or Deezer link is covered in [Playlist Import](playlist_import.md).

## Make a mix

One screen makes every kind of mix. Choose where the mix **starts** and the list appears under the form.

- **A song** (alone): the songs that sound most like it. With **Keep to one mood** chosen it becomes a mood mix: songs that carry that mood the same way the start song does ("happy, but the same happy"), up to 100, best first. The start song does not need to carry the mood.
- **A song, then another**: a path that moves from one song to the other in small, even steps of sound. Both songs must be analysed and must be different. Choose 3 to 200 songs (25 by default).
- **A blend**: songs to add under **More like these** and songs to steer away from under **Less like these** (up to 20 each). The songs you picked never appear in the mix. If what you add and subtract cancel out exactly, there is no direction to search and Nomarr says so. Choose 1 to 200 songs (50 by default).

**Quick path.** Pick a start, search and click the songs it asks for, press **Make mix**. Each song in the list shows how close it is to the target (a similarity score, not a probability).

**Download playlist.** Under every list: a name and one button that saves an `.m3u` file on your device. Nothing is sent to Navidrome. A file holds at most 200 songs; a longer list says so and sends the first 200. See [Navidrome Integration](navidrome.md) for where to put the file.

**Links fill the form.** The choices live in the address, so a link can prefill the screen: `start`, `song`, `end`, `plus`, `minus`, `mood`, `len`, `seasonal` and `model`. A link that also carries `auto=1` makes the mix once on arrival. **Make a mix like this** in the Explore song panel is such a link.

**Why there is no mood-only start.** A mood mix needs a seed song, and the playlist preview used by Smart playlists returns the first matches in storage order, not the best. Nomarr cannot rank a mood without a song to compare with, so it does not offer one. To get every song with a mood, use a rule in **Smart playlists**.

**The mood index.** A mix with a mood uses an index that Nomarr builds by itself. While it is not ready the screen says so and links to Settings, where every index is shown and can be rebuilt (**Settings - Indexes**). A mix with a mood takes at most 100 songs and takes neither a model nor the seasonal choice.

**Spoken recordings.** Songs that are mostly spoken, such as skits, voicemails and interviews, are left out of every mix, path and blend, unless the song you start from is one; a skit with music in it can still get through. This needs the text search model (see [Explore](explore.md)); without it nothing is taken for talk.

**Advanced.** A weight per song in a blend (0.1 to 10, default 1; a higher weight pulls harder), the sound model, and **Seasonal songs**: songs of the holidays you keep out of everyday mixes (in Curate) stay out by default, unless the start song is itself one (for a blend, unless a song you add is). Choose to include them to allow them every time.

**How it works.** Every analysed song has a fingerprint of its sound. A path draws a straight line between two fingerprints, marks evenly spaced points on it, one per song, and takes the songs closest to each point, tidied so no step is much bigger than the others. A blend adds the songs to add, subtracts the songs to subtract, and lists the songs closest to the result. A song is used once and each artist's next song is pushed further down, as in every Nomarr mix.

## Smart playlists

A smart playlist is a set of rules, not a fixed list. Navidrome re-evaluates it as your library changes, so new songs that match join it on their own.

### The quick path

1. Under **Rules**, pick a tag, a condition and a value. The value box suggests values that exist in your library.
2. Press **Add rule** for more rules. The trash button removes one.
3. Choose **all of** or **any of** next to "Keep songs that match". All keeps songs that pass every rule. Any keeps songs that pass at least one.
4. Check **What matches**. It shows the number of songs and a sample of up to 10, each with a play button.
5. Under **Save for Navidrome**, set **Name**, **At most** (default 100) and **Order** (**Shuffled**, **Title**, **Artist** or **Album**).
6. Press **Download playlist file**. You get `<name>.nsp`.

Put the file in Navidrome's playlists folder. Navidrome picks it up on its next scan. The page reminds you that Navidrome has to be able to read Nomarr's tags; the **Navidrome** tab covers that.

A new rule starts as **Mood regular** **contains** an empty value. The list of tags holds the standard tags (artist, album, genre, year, BPM, title and a few more) and every Nomarr `nom:` tag.

### What is happening underneath

Each rule tests one tag. Text tags use **contains**, **doesn't contain**, **is** or **isn't**. Numeric tags (year, date, BPM, and any tag Nomarr reports as a number) use **is**, **isn't**, **above** or **below**.

Nomarr turns the rules into one query string, for example:

`tag:nom:mood-regular contains Relaxed AND tag:year > 2010`

Rules with no value are left out. The preview and the downloaded file both come from that query. The **Name**, **At most** and **Order** settings go to the server together with it, and the server builds the `.nsp` structure that is downloaded.

Mood rules use tiers. **Mood strict** holds each song's strongest moods. **Mood loose** holds the widest set. Pick the tier that suits how picky the playlist should be.

### Power tools

**Advanced - Query** shows the query as editable text. Edit it for things the builder cannot express, such as groups in parentheses:

`(tag:genre contains rock OR tag:genre contains metal) AND tag:nom:mood-strict contains Aggressive`

Once you edit the text, the builder no longer drives the query. Press **Back to the builder** to return to it.

## Import

Paste a Spotify or Deezer link under **Bring in a playlist**, optionally choose a library (**All libraries** by default), and download an `.m3u` of the tracks you own. Tracks that did not match are listed under **Not in your library**. The match types (exact, fuzzy, ambiguous, not found) and Spotify setup are described in [Playlist Import](playlist_import.md).

## Navidrome

The Navidrome connection, the plugin enrolment code, personal mixes and the `navidrome.toml` snippet are in **Settings - Navidrome**. See [Navidrome Integration](navidrome.md).
