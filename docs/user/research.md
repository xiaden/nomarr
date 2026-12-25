# Research

**The workbench behind the moods**

![Research](../screenshots/research.png)

Research is for finding better models and better ways of searching: blind experiments you vote in, and the numbers behind the moods. You do not need it to use Nomarr, and nothing you need for listening lives only here.

The first page lists two groups. **Experiments** has **Compare**, **Duels** and **Moods**. **Under the hood** has **Score charts**, **Cut-offs** (Expert only), **Models** and **Inspect a song**. A link such as `/research?tab=compare` opens one of them.

What you may be looking for elsewhere: the grids of moods and tags are in [Explore](explore.md), under Charts; updating moods by hand is on [Home](home.md), under Analyse; building an index and clearing the research data are in [Settings](settings.md).

## Score charts

### The quick path

Read it. The top card says which release of the shipped values this is and how many songs they were measured on. Two more cards follow:

- **What the last mood update changed**: for each mood and tier, the count of songs before and after the last update, largest change first.
- **Score spread per head**: click a head to see one chart per label.

### What is happening underneath

Each head gives a raw score per label. Raw scores are not confidences, and every head spreads them differently, so a 0.6 from one head cannot be compared with a 0.6 from another. Nomarr ships a 5th and a 95th percentile for every label, measured once on a broad collection of songs, and maps scores onto a common scale. The 5th percentile (p5) becomes 0 and the 95th (p95) becomes 1. Each label's mood tier is decided on that scale.

Each chart is the spread of one label's raw scores across the collection the values were measured on. The shaded band runs from p5 to p95. A label with no counted songs has an empty chart.

When moods are updated, every song's moods are decided again from its stored scores. **What the last mood update changed** compares how many songs held each mood before and after.

Nomarr starts a mood update on its own after a release with new values and after a change of cut-offs. To start one by hand, use **Update moods** on Home, under Analyse. Heads you add yourself get no moods and no scores, because Nomarr ships values only for its own heads.

## Cut-offs

Shown in Expert mode. Heads are listed with their two labels; click a label to edit its cut-offs. **Loose from**, **Regular from** and **Strict from** are the calibrated score the label needs to reach each tier: at or above the value counts, and nothing else limits it (how much the score varies along the song does not matter). Values must be above 0 and at most 1 and must rise (loose, regular, strict); the page checks this before you save. The shipped cut-offs are found from the songs whose calibrated score is 0.5 or more: strict is the top of the scale, regular is the middle of the scores between 0.5 and strict, and loose is the middle of those below regular. Each head decides by itself, so a song may carry two different moods, such as Happy and Sad; only when both labels of one head reach a tier is the stronger one kept. **Save and re-apply** re-decides every song's moods from the stored analysis, with no rescan, and files are rewritten if the library writes tags automatically. **Reset to shipped** appears for labels you changed and returns them to the shipped cut-offs, which are shown under the fields. Each label shows "shipped" or "custom".

## Compare, Duels and Moods

These three tabs are blind experiments. You judge songs without knowing which method picked them, and a tally stays hidden until you reach the number of votes you chose. Revealing early ("Reveal now") shows the tally but ends the experiment. Skipped items do not count. Finished experiments are kept under **Earlier experiments**. **Advanced - New experiment** lets you set the number of votes (and, for Compare, the songs per playlist) and start over; starting a new one ends the current one.

All three compare the whole-song embedding Nomarr uses today against **sections**: each song's embedding stream is cut into sections, and a patch starts a new section when it is further than a threshold from the section so far. Sections are not used by Nomarr's tags; the experiments measure whether they should be.

### Compare

Title: **Playlists with and without sections**.

1. It needs the **Song sections** index, which Nomarr builds and keeps current by itself. When it is missing the page says so and links to Settings, under Indexes.
2. A seed song and two playlists, A and B, appear. Both are built the same way, the seed left out, each recording once, the same length. One ranks by the whole-song embedding and the other by sections. Which is A is random.
3. Listen, then press **A fits better**, **B fits better**, **About the same** or **Skip this pair**.

The default length and the vote limits are set under **New experiment** (**Votes before the result**: 10 to 200, **Songs per playlist**: 5 to 100). The result gives a sentence ("Sections won N of M decided votes.") and counts, overall and per backbone.

### Duels

Title: **Head to head: where the methods disagree**. Each duel starts from a random seed. Both methods rank the whole library against it and each contributes a song the other does not rate. You answer two questions with **A**, **B**, **Both fit** or **Neither fits**:

- **Which sounds closer to the seed?**
- **Which would you rather hear next?**

Both must be answered before **Next duel** is enabled. **Skip this duel** skips. **Duels before the result** runs from 20 to 500.

### Moods

Title: **Moods: by section or over the whole song**. Two kinds of duel, shown as **Mood alone** and **Mood from a seed**. One asks which song fits a playlist of that mood better. The other gives a song in that mood and asks which fits a playlist of that mood built from it. Answer **A**, **B**, **Both fit** or **Neither fits**, then **Next duel**. Results split **By kind of duel**, **By mood** and **By kind of pick**.

It needs the **Mood subspaces** index (made from each song's stored mood streams; nothing is analysed again). When it is missing the page links to Settings, under Indexes.

## Models

Lists models by backbone. A model is a backbone (which listens to the audio and produces embeddings) plus heads (small classifiers that read an embedding and score labels). Each row shows head type, output count and whether it is "configured" (all its outputs have labels Nomarr knows) or "needs labels". Click a row for its outputs. In Expert mode you can rename an output label and press **Save**, and use **Mark as configured** or **Mark as needing labels**.

## Inspect a song

Search for a song under **Find a song to inspect**, click it, and see every tag Nomarr holds for it exactly as stored. Tags starting `nom:` are Nomarr's own; the rest came from your files and any Curate edits.
