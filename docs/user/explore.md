# Explore

**Browse, search, and find music that sounds alike**

![Explore](../screenshots/explore.png)

Explore has two tabs: **Your music** and **Collection**.

## Your music

### The quick path

1. Type in **Search songs, artists, albums**. Results appear as you type, 50 to a page, with arrows to move between pages.
2. Press the play button on a row to hear the song in the app's player.
3. Click the row to open the song's panel on the right.
4. In the panel, press **Find similar**. A list of songs that sound like it appears under **Sounds like this**, best first, each with a score.

Each row shows the title (the file name if there is no title), artist and album, and up to three mood chips. Strict-tier moods are highlighted. Negated moods (those starting with "Not") are left out of the chips.

**Search tips** (under the search box) explains the prefixes:

- `a:` narrows to an artist and `al:` to an album.
- `a:ajr al:neotheater` finds that album.
- `a:ajr old` finds AJR songs with "old" in the title.

### The song panel

The panel has three parts:

- **Moods**: the song's moods grouped by tier (strict, regular, loose). Each mood appears once, under its strongest tier. "No moods yet." means the song has not been analysed.
- **Sounds like this**: the similar songs. Under each one, chips list the moods and genres it shares with the song you opened (up to six).
- **Why these moods?** and **What are tiers?**: the explanations described below.

If nothing matches a search, the list says "Nothing matches that."

## What is happening underneath

**Tiers.** A song's moods come in three tiers. A mood in strict is also in regular and loose, so the panel lists it once, at the strictest tier. See [The Pipeline](pipeline.md) for how calibration decides tiers.

**Why these moods?** opens a table with one row per head (a small model that scores one quality of the song). The columns:

| Column | Meaning |
|---|---|
| Quality | The label, and the backbone it came from |
| Raw | The head's own score, on its own scale |
| Calibrated | The score on the scale shared by all heads, built from your library |
| Cut-offs | The head's loose / regular / strict thresholds |
| Tier | The tier the song got, or a dash |

A row can pass a cut-off and still show no tier. It then says "held back by variation cap or opposite mood". If calibration has not moved any score yet, the panel says so, and raw and calibrated match.

**What makes songs similar?** Every song has an embedding, a list of numbers produced from the sound. Songs whose embeddings point in nearly the same direction are similar. The score is the cosine similarity: 1 for identical, 0 for unrelated. The chips are a hint only. Similarity comes from the sound, not from the tags.

The list holds up to 12 songs, not counting the song you started from.

## Power tools

These are behind **Advanced** in Simple mode and always open in Expert mode (see [Settings](settings.md)).

- **Which model listens**: choose the backbone used for the similar-songs search. The names come from the server; the page describes two. **effnet** (Discogs EffNet) was trained on a large catalogue of releases and styles. **musicnn** (MusiCNN) was trained on listener tags from the Million Song Dataset. Comparing the two on the same song shows what each listens for. Once you have pressed **Find similar**, changing the model runs the search again.
- **Everything Nomarr knows**: the file's path and every tag Nomarr holds for it. Tags that start `nom:` are Nomarr's own and are drawn in the accent colour.

## Collection

Counts of what is in your library.

- Three tiles: **Songs**, **Hours of music**, **On disk**.
- **Moods across your library**: a bar list of the 15 most common moods. The **Mood tier** switch (strict, regular, loose) changes which tier is counted. It starts on regular. Strict songs are also counted in regular and loose.
- **Genres**: the 15 most common genres.
- **Release years**: a bar chart, shown when there is more than one year. Years before 1001 are left out.

Genres and years come from your files' own tags. Moods come from Nomarr.
