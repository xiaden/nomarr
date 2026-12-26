# Explore

**Browse, search, and find music that sounds alike**

![Explore](../screenshots/explore.png)

Explore has three tabs: **Map**, **Find songs** and **Charts**. Map opens first. A link such as `/explore?tab=songs` opens a given tab.

## Map

Every analysed song is a dot. Dots that sit close together sound alike. The three buttons above the map say what a tap or a drag does.

- **Look**: scroll or use **+**, **-** and **Show the whole map** to zoom, drag to move, hover a dot for the song. Tap a dot to open its panel: the song with a play button, **Make a mix like this** (opens [Playlists](playlists.md) with the song filled in and the mix made), **Open song** (the song panel below) and **Sounds closest**, the songs that sound most like it, with **Download playlist**.
- **Area**: drag a box over part of the map (a finger or a mouse). The panel says how many songs the box holds, names a spread of them across the box (25 by default; **Songs in the playlist** offers 25, 50, 100 and 200) and offers **Download playlist**. Where the genre colours are loaded it also says which genre family most of the songs belong to.
- **Line**: drag from one place to another, or tap where the playlist should start and then where it should end. Nomarr marks evenly spaced places along the line and takes the nearest song not yet used to each, so the list runs from the start of the line to its end and no song comes twice. A line through a thin part of the map reaches further for its songs. Like Area, it takes 25 songs by default and up to 200.

**With the keyboard.** The map takes focus. In Look the arrow keys move the map and **+**, **-** and **0** zoom. In Area and Line the arrow keys move a cross (hold Shift for bigger steps), **Enter** sets a corner or an end, and **Escape** clears. **Find songs** and **Charts** give the same information as text.

**Download playlist** is the same for every list in Nomarr: a name and one button that saves an `.m3u` file on your device. Nothing is sent to Navidrome. When a playlist folder is set in Settings, a copy is also saved on the server. A file holds at most 200 songs; a longer list says so and sends the first 200.

**Colour by** chooses what the colours show. The map opens with **Strongest mood**: happy, party-like, aggressive, sad or relaxed, whichever stands out most in a song compared with the rest of your library. **Genre family** uses the same families genre mixes use (the list is in Settings). Pick one mood instead, and a song that carries it is brighter the stronger its tier (loose, regular, strict) while the others fade out. Tap a mood or a family under the map to single it out; every other dot fades back.

**Distances are approximate.** A flat sheet cannot keep every distance between thousands of songs, so two songs that sound alike can still sit apart, and a crowded area may hide several sounds in one place. The layout uses only the sound; colours come from your tags and moods. A box or line picks songs by where their dots are, so it follows the map, not the sound of each song.

The map is drawn from the stored embeddings of one sound model, with no models running, and kept in the database. The layout is UMAP: it looks at the closest songs of every song and keeps them together, starting from a plain projection of the whole library so that the large shapes stay in place. It draws itself when it is missing, places a song analysed later beside the song it sounds most like without moving the others, and is drawn again once about a tenth of the library has been added or removed. If the map was drawn again while you worked, a picked area or line is dropped and you pick it again. **Sound model and counts** (Advanced) chooses which sound model's map you see. How the map is laid out, and rebuilding it, are in [Settings](settings.md#indexes), under Indexes.

On Home, the **Your library** card shows the same songs in space, turning slowly. It is laid out on its own, so its shape differs from the flat map's. Songs that arrive while it is open show as brighter dots without moving the others, and the whole map is drawn again when its layout is rebuilt.

## Find songs

The **Find songs** tab holds two searches side by side (on a phone, By sound comes first): **By name**, which looks at titles, artists and albums, and **By sound**, which takes a description of the music. Both end in lists you can play and, for **By sound**, download.

### By name

#### The quick path

1. Type in **Search songs, artists, albums**. Results appear as you type, 50 to a page, with arrows to move between pages.
2. Press the play button on a row to hear the song in the app's player.
3. Click the row to open the song's panel on the right.
4. In the panel, press **Find similar**. A list of songs that sound like it appears under **Sounds like this**, best first, each with a score.

Each row shows the title (the file name if there is no title), artist and album, and up to three mood chips. Strict-tier moods are highlighted. Negated moods (those starting with "Not") are left out of the chips.

**Search tips** (under the search box) explains the prefixes:

- `a:` narrows to an artist and `al:` to an album.
- `a:ajr al:neotheater` finds that album.
- `a:ajr old` finds AJR songs with "old" in the title.
- An artist or album of several words goes in quotes: `a:"two words"`.

#### The song panel

The panel has three parts:

- **Moods**: the song's moods grouped by tier (strict, regular, loose). Each mood appears once, under its strongest tier. "No moods yet." means the song has not been analysed.
- **Sounds like this**: the similar songs. Under each one, chips list the moods and genres it shares with the song you opened (up to six).
- **Why these moods?** and **What are tiers?**: the explanations described below.

If nothing matches a search, the list says "Nothing matches that."

## What is happening underneath

**Tiers.** A song's moods come in three tiers. A mood in strict is also in regular and loose, so the panel lists it once, at the strictest tier. See [Research](research.md) for the scale the scores are placed on.

**Why these moods?** opens a table with one row per head (a small model that scores one quality of the song). The columns:

| Column | Meaning |
|---|---|
| Quality | The label, and the backbone it came from |
| Raw | The head's own score, on its own scale |
| Calibrated | The score on the scale shared by all heads, set from a broad collection of songs |
| Cut-offs | The label's own loose / regular / strict cut-offs |
| Tier | The tier the song got, or a dash |

A row can pass a cut-off and still show no tier. It then says "held back: the other label of this head is stronger", because a head keeps only the stronger of its two labels. Each head decides by itself, so a song can carry two different moods, such as Happy and Sad.

**What makes songs similar?** Every song has an embedding, a list of numbers produced from the sound. Songs whose embeddings point in nearly the same direction are similar. The score is the cosine similarity: 1 for identical, 0 for unrelated. The chips are a hint only. Similarity comes from the sound, not from the tags.

The list holds up to 12 songs, not counting the song you started from.

## Power tools

These are behind **Advanced** in Simple mode and always open in Expert mode (see [Settings](settings.md)).

- **Which model listens**: choose the backbone used for the similar-songs search. The names come from the server; the page describes two. **effnet** (Discogs EffNet) was trained on a large catalogue of releases and styles. **musicnn** (MusiCNN) was trained on listener tags from the Million Song Dataset. Comparing the two on the same song shows what each listens for. Once you have pressed **Find similar**, changing the model runs the search again.
- **Everything Nomarr knows**: the file's path and every tag Nomarr holds for it. Tags that start `nom:` are Nomarr's own and are drawn in the accent colour.

### By sound

Describe the music you want in your own words, such as "rainy late-night jazz", and Nomarr lists the songs in your library that sound closest, each with a score (1 for a perfect match, 0 for unrelated).

1. Type a description in **Describe the music** and press **Search**.
2. Press the play button on a row to hear it. **Download playlist** saves the list as an `.m3u` file.

Two menus set how many songs (25 to 500) and an optional mood, so only songs that carry that mood are kept. Changing the words or filters keeps the old results on screen until you press **Search** again, and says so.

**Spoken recordings.** Songs that are mostly spoken, such as skits, voicemails and interviews, are left out of the results, and a skit with music in it can still get through. Words that ask for them, such as skit, spoken word, stand-up, voicemail or interview, bring them back. The words you type decide this, not how close a song is.

**How it works.** One model reads your words, and the same model listened to each song once and kept a short list of numbers for how it sounds ("song vectors"). A song matches when its numbers lie close to those of your words. The match is made on sound alone, not on titles or tags, and it can be wrong: it knows moods and styles better than names, instruments or languages.

**Song vectors.** A vector is made once per song, and a song Nomarr analyses gets its vector during the analysis. Songs analysed before text search existed have none, and the search cannot find a song until it has one.

Nomarr makes the missing vectors by itself, in the background, also after a restart and when the model changes. This is the last step of the pipeline, **Prepare search**, on [Home](home.md): it shows how far each library is, says when it waits for the analysis of songs, and has **Stop** and **Continue**. **Stop** ends the work after the song it is on, and nothing starts again by itself, even after a restart of Nomarr, until you press **Continue**. Until every song is ready the search covers those that are, and says so. When a run fails Nomarr tries again by itself; if it gives up, Home shows the error and **Try again**.

Songs whose file could not be read are counted apart and are tried again after a day. None of this changes your files or tags.

**What it costs.** Making the vectors of a library takes a few hours on a GPU: 258 songs took 0.19 seconds each on an RTX 2080 Ti, saving included, which makes about 2.5 hours for 46,500 songs. It does not compete with the analysis of songs: while any song is being analysed, the run waits and holds no GPU memory, and it goes on when the analysis is done.

On a GPU (tested on an RTX 2080 Ti):

- The model needs about 0.06 s of GPU time a song and about 700 MB of GPU memory, one song's worth of work at a time.
- Reading the audio takes about 0.7 CPU-seconds a song, on 4 threads at the lowest priority, so other work is not held back.
- If other programs fill the GPU, the run works on the CPU instead and tries the GPU again every 10 minutes.

Without a GPU:

- It works on the CPU with two threads. A song of 3.5 minutes takes about 3.4 CPU-seconds, so 46,500 songs take about a day and a half. This is an estimate from the parts, not a measured run.

The run continues where it left off after a restart, and songs become searchable in steps while it runs, not all at the end. If you will never search by description you can stop it, and nothing is lost: songs analysed from then on still get their vectors, and **Continue** makes only the missing ones.

**The model.** Search by description needs the vibe-embed model, which the Nomarr image downloads when it is built. If it is missing the tab says so. Its licences are listed in **Settings**, under **Licences**.

## Charts

![Charts: how many songs have each mood, its opposite, or neither](../screenshots/charts.png)

Counts of what is in your library, and how its moods and genres fit together.

- Three tiles: **Songs**, **Hours of music**, **On disk**.
- **Moods across your library**: one row per pair of opposites (Not happy and Happy), by name. Each row is as wide as your library: the share with the "not" mood on the left, songs with neither in the middle, the share with the mood on the right, with the song counts. The **Mood tier** switch (strict, regular, loose) changes which tier is counted. It starts on regular. Strict songs are also counted in regular and loose.
- **Genres**: the 15 most common genres.
- **Years**: a bar chart of the year each song first came out, shown when there is more than one year.

Genres and years come from your files' own tags. Moods come from Nomarr.
- **Moods by tag**: a grid of how many songs carry each mood and each of the ten most used values of a tag (genre, artist, album or year); choose the mood tier and the tag. It can take up to 15 seconds on a large library. This grid moved here from Research, where it was called Relations.
- **Moods that travel together**: for each mood, the share of its songs that also carry each other mood. Read across a row; it is not symmetric.

Both grids scroll sideways inside their own box on a narrow screen.
