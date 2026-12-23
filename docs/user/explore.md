# Explore

**Browse, search, and find music that sounds alike**

![Explore](../screenshots/explore.png)

Explore has four tabs: **Your music**, **By sound**, **Collection** and **Library map**.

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

## By sound

Describe the music you want in your own words, such as "rainy late-night jazz", and Nomarr lists the songs in your library that sound closest, each with a score (1 for a perfect match, 0 for unrelated).

1. Type a description in **Describe the music** and press **Search**.
2. Press the play button on a row to hear it. **Make a playlist from these** downloads an `.m3u` file (the first 200 songs).

**Results and filters** (Advanced) sets how many songs (25 to 500) and an optional mood filter, so only songs that carry that mood are kept. Changing the words or filters keeps the old results on screen until you press **Search** again, and says so.

**How it works.** One model reads your words, and the same model listened to each song once and kept a short list of numbers for how it sounds ("song vectors"). A song matches when its numbers lie close to those of your words. The match is made on sound alone, not on titles or tags, and it can be wrong: it knows moods and styles better than names, instruments or languages.

**Song vectors.** A vector is made once per song, and a song Nomarr analyses gets its vector during the analysis. Songs analysed before text search existed have none, and the search cannot find a song until it has one.

Nomarr does not make the missing vectors by itself the first time: the work is long and runs in the background, so it starts only when you press **Build**. Until then the card above the search says how many songs are not prepared, also when a few newly analysed songs are already searchable (a search then covers only those).

After your first **Build**, Nomarr keeps the vectors up to date by itself, also after a restart and when the model changes. The card says which state it is in:

- not started (press Build);
- a run is making vectors (with progress);
- a run is waiting for the analysis of songs to finish (it says so, with the vectors made so far, and does nothing until the analysis is done);
- you stopped it (Build continues it);
- a run failed and Nomarr tries again by itself;
- Nomarr gave up retrying (it shows the error and **Try again**);
- no song has been analysed yet, or a run is about to start after a Build.

Songs whose file could not be read are counted apart and are not retried automatically; **Build** under **Advanced - Song vectors** tries them again. That panel also has **Stop**, which ends a run after the song it is on, also while it waits; nothing starts again by itself, even after a restart of Nomarr, until you press **Build**. None of this changes your files or tags.

**What it costs.** Making the vectors of a library takes a few hours on a GPU: 258 songs took 0.19 seconds each on an RTX 2080 Ti, saving included, which makes about 2.5 hours for 46,500 songs. It does not compete with the analysis of songs: while any song is being analysed, the run waits and holds no GPU memory, and it goes on when the analysis is done.

On a GPU (tested on an RTX 2080 Ti):

- The model needs about 0.06 s of GPU time a song and about 700 MB of GPU memory, one song's worth of work at a time.
- Reading the audio takes about 0.7 CPU-seconds a song, on 4 threads at the lowest priority, so other work is not held back.
- If other programs fill the GPU, the run works on the CPU instead and tries the GPU again every 10 minutes.

Without a GPU:

- It works on the CPU with two threads. A song of 3.5 minutes takes about 3.4 CPU-seconds, so 46,500 songs take about a day and a half. This is an estimate from the parts, not a measured run.

The run continues where it left off after a restart, and songs become searchable in steps while it runs, not all at the end. To decide: if you will search by description, press **Build** and let it run; if you will not, leave it, and nothing is lost, because songs analysed from now on still get their vectors and a later **Build** makes only the missing ones.

**The model.** Search by description needs the vibe-embed model, which the Nomarr image downloads when it is built. If it is missing the tab says so. Its licences are listed in **Settings**, under **Licences**.

## Collection

Counts of what is in your library.

- Three tiles: **Songs**, **Hours of music**, **On disk**.
- **Moods across your library**: a bar list of the 15 most common moods. The **Mood tier** switch (strict, regular, loose) changes which tier is counted. It starts on regular. Strict songs are also counted in regular and loose.
- **Genres**: the 15 most common genres.
- **Release years**: a bar chart, shown when there is more than one year. Years before 1001 are left out.

Genres and years come from your files' own tags. Moods come from Nomarr.

## Library map

Every analysed song is a dot. Dots that sit close together sound alike. Scroll to zoom and drag to move; hover a dot for the song, click it to open a card with **Open song** and **Start a mix from here** (a list of the songs that sound most like it).

**Colour by** chooses what the colours show: **Genre family** (the same families genre mixes use; the list is in Settings) or one mood, where a song that carries the mood is brighter the stronger its tier (loose, regular, strict) and the others fade out.

**Distances are approximate.** A flat sheet cannot keep every distance between thousands of songs, so two songs that sound alike can still sit apart, and a crowded area may hide several sounds in one place. The layout uses only the sound; colours come from your tags and moods.

The map is built from the stored embeddings of one backbone, with no models running, and kept in the database. It builds itself when it is missing, places songs analysed later without moving the others, and rebuilds once about a tenth of the library has been added or removed. **Advanced - Library map** chooses the model that listens and offers a rebuild; the defaults suit most libraries.
