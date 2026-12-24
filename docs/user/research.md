# Research

**The workbench behind the moods**

![Research](../screenshots/research.png)

Research is for finding better models and better ways of searching: blind experiments you vote in, and the numbers behind the moods. You do not need it to use Nomarr, and nothing you need for listening lives only here.

The first page lists two groups. **Experiments** has **Compare**, **Duels** and **Moods**. **Under the hood** has **Score charts**, **Cut-offs** (Expert only), **Models** and **Inspect a song**. A link such as `/research?tab=compare` opens one of them.

What you may be looking for elsewhere: the grids of moods and tags are in [Explore](explore.md), under Charts; calibrating by hand is on [Home](home.md), under Calibrate; building an index and clearing the research data are in [Settings](settings.md).

## Score charts

### The quick path

Read it. The top card says when calibration was last generated ("Calibration hasn't been generated yet." if never) and, per library, how many songs use the current calibration. Two more cards follow:

- **What calibration changed**: for each mood and tier, the count of songs before and after the last apply, largest change first.
- **Score spread per head**: click a head to see one chart per label.

If some labels had no song scores, a line in the top card says those labels are left unscaled. If none did, it says calibration currently changes nothing.

### What is happening underneath

Each head gives a raw score per label. Raw scores are not confidences, and every head spreads them differently, so a 0.6 from one head cannot be compared with a 0.6 from another. Calibration looks at how a head's scores spread across your library and maps them onto a common scale. The 5th percentile (p5) becomes 0 and the 95th (p95) becomes 1. Mood tiers are decided on that scale.

Each chart is the spread of one label's raw scores across your songs. The shaded band runs from p5 to p95. `n` is the number of songs counted. A label with no counted songs has p5 0 and p95 1, so calibrated equals raw.

When calibration is applied, every song's moods are re-decided on the new scale. **What calibration changed** compares how many songs held each mood before and after.

Nomarr regenerates and applies calibration on its own once a library finishes analysis. To do it by hand, use **Measure again** and **Apply to songs** on Home, under Calibrate.

## Cut-offs

Shown in Expert mode. Click a head to edit its cut-offs. **Loose from**, **Regular from** and **Strict from** are the calibrated score a label needs to reach each tier. **Strict needs variation below**, **Regular needs variation below** and **Any tier needs variation below** cap how much a score may vary across the song's sections; a song that varies more cannot reach that tier. Values must be above 0 and at most 1, cut-offs must rise (loose, regular, strict) and caps must rise (strict, regular, any). The page checks this before you save. **Save and re-apply** re-decides every song's moods from the stored analysis, with no rescan, and files are rewritten if the library writes tags automatically. **Reset to defaults** appears for heads you changed. Each head shows "defaults" or "custom".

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
