# Home

**What Nomarr is doing right now, and the one thing to do next**

![Home](../screenshots/home.png)

## The quick path

Open Home after you start Nomarr. It has one line that tells you what to do, headed **Next step**.

| What the line says | What it means | What to press |
|---|---|---|
| Add your music folder to get started. | No library exists yet. | Home shows the setup form instead (see below). |
| Nomarr is working on *name*. Nothing for you to do; progress is below. | A step is running. | Nothing. |
| *name* hasn't been read yet. | The library has never been scanned. | **Scan *name*** |
| Analysis is done. *N* files have tags waiting to be written. | Tags are ready to go into your files. | **Write tags** |
| Everything is analysed and up to date. Browse your moods or build a playlist. | Nothing is pending. | **Explore your library** (opens [Explore](explore.md)) |
| Checking where your library is up to... | Nomarr has not yet received the library status. | Wait a moment. |

With more than one library, the "tags waiting" line adds "in *name*" so you know which one it means.

### First run

With no libraries, Home is titled **Welcome to Nomarr** ("Point it at your music and it does the rest."). It shows the same three-question setup that Pipeline uses (your music folder, whether Nomarr may write into your files, whether to keep watching), then a card called **What happens next**. See [The Pipeline](pipeline.md) for what each answer does.

### The library cards

Below the next-step line, each library has a card with its name and song count. The card shows one sentence and, while a step runs, a progress bar:

- **Reading your files**
- **Listening to your music**
- **Calibrating moods**
- **Writing tags into your files**
- **Not scanned yet**
- **Analysed - tags ready to write**
- **Up to date** (or **Up to date (tags kept in Nomarr only)** when the library's write mode is off)

If the last scan failed, the card shows "Last scan:" and the error.

The card has no write button of its own. The next-step line carries the action, so there is only one button on the page.

### The calibration note

The first time any library is calibrated, a box appears at the top: **Your moods are calibrated**. Dismiss it with the X. It will not return unless you use **Replay introductions** in [Settings](settings.md).

## What is happening underneath

Home reads the same live status that Pipeline reads, and picks the next step in a fixed order, most urgent first:

1. No library: add one.
2. Any step running: wait.
3. A library never scanned: scan it.
4. Analysed tags not yet in files: write them.
5. Otherwise: explore.

If a library's pipeline status has not arrived yet, Home shows "Checking where your library is up to..." rather than guessing.

Pressing **Scan** from Home starts a full scan. Afterwards, the scan button on Pipeline ("Scan for changes") only checks what changed.

The card **How Nomarr gets from files to tags** (under each library card) explains the four steps: read, analyse, calibrate, write. It stays open once you open it. The same four steps are described in [The Pipeline](pipeline.md).

## Power tools

Home has none. For scan options, write modes, watch modes and per-step control, go to Pipeline. The activity line in the header also links to Pipeline.
