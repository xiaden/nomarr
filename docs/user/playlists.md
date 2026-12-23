# Playlists

**Smart playlists from your tags, mood mixes, imports, and the Navidrome connection**

![Playlists](../screenshots/playlists.png)

The **Playlists** area has four tabs: **Smart playlists**, **Mood mix**, **Import** and **Navidrome**. The Navidrome side is covered in more depth in [Navidrome Integration](navidrome.md). Importing a Spotify or Deezer link is covered in [Playlist Import](playlist_import.md).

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

## Mood mix

A mood mix finds songs with the same kind of a mood as your seed: "happy, but the same happy".

### The quick path

1. Type in **Find a seed song** and click a result. The line below shows "Seed: ...".
2. Choose a mood from the **Mood** menu.
3. Press **Make mix**. A card titled **Same kind of *mood*** lists up to 50 songs, best first, with a score.

If no other song carries the mood, the card says "No other songs carry this mood." The button is disabled until you have a seed and the index is ready.

### What is happening underneath

Each mood has its own detector. A mood mix compares which signals drove the score, not the score itself. Only songs that carry the mood in their `mood regular` tags (or stronger) are offered. The seed does not need to carry it.

The mix uses an index. If it is missing, Nomarr builds it by itself and the page shows progress. If songs have changed since, it updates itself.

### Power tools

**Advanced - Mood mix index** shows the index state and a **Rebuild** button (**Build it now** if it was never built, **Try again** if Nomarr gave up retrying after a failure).

## Import

Paste a Spotify or Deezer link under **Bring in a playlist**, optionally choose a library (**All libraries** by default), and download an `.m3u` of the tracks you own. Tracks that did not match are listed under **Not in your library**. The match types (exact, fuzzy, ambiguous, not found) and Spotify setup are described in [Playlist Import](playlist_import.md).

## Navidrome

Four cards.

**Connect to Navidrome.** Enter **Navidrome address**, **User** and **Password**, then press **Save**. Saving also tests the connection. **Test connection** tests without saving. The result is **Connected** or the error text. Leave **Password** empty to keep the saved one. With a connection, Nomarr can trigger a Navidrome rescan after tags are written, and the Navidrome plugin can ask Nomarr for similar tracks and personal mixes.

**Navidrome plugin.** Press **Create enrolment code**. Paste the code into the plugin's Enrolment Code setting and save. The code works once and expires after 15 minutes; the page shows the time. Pressing the button again makes **New enrolment code**. Plugins that have signed in are listed under **Signed-in plugins** with the date. **Sign out** (confirmed first) stops that plugin working until it gets a new code.

**Personal mixes.** A note: personal mixes come from the Navidrome plugin, which knows your listening history. Nomarr finds songs near your favourites and groups them into mixes. Their settings are in [Settings](settings.md) under **Personal mixes**.

**Show Nomarr's tags in Navidrome.** Navidrome only shows tags it has been told about. The card has a `navidrome.toml` snippet that maps Nomarr's `nom:` tags to fields Navidrome can filter and sort on. Add it, restart Navidrome, and rescan. The snippet is under **Advanced - navidrome.toml** with a **Copy** button.
