/**
 * Explanation copy for Home: the pipeline's five steps and the controls inside them.
 * Drafted from the code and ADRs; awaiting the user's review for accuracy and voice.
 */
import type { ReactNode } from "react";

import { formatCount } from "@/lib/format";
import type { StepKey } from "@/lib/pipelineSteps";

export const PIPELINE_OVERVIEW: ReactNode = (
  <>
    <p>
      Nomarr turns audio files into tags in five steps, and each one runs on its own once the last finishes. It{" "}
      <b>reads your files</b> (what's there, what changed, existing tags, an audio fingerprint so moves are recognised),{" "}
      <b>listens</b> to each song with machine-learning models, <b>calibrates</b> what the models say against your whole
      collection, <b>writes</b> the results into your files as <code>nom:</code> tags that any player can read, and{" "}
      <b>prepares search</b> so you can find songs by describing them.
    </p>
    <p className="mt-2">
      Nothing leaves your machine, and your files are only changed in the last step — and only if you allowed it.
    </p>
  </>
);

export const STAGE_EXPLAINERS: Record<StepKey, ReactNode> = {
  scan: (
    <>
      Nomarr walks your music folder and notes every audio file: its size, when it last changed, and the tags it already
      has. A file counts as changed when its size or modified time differs, so edits are caught even when a program
      keeps the timestamp. Each song also gets an audio fingerprint: if a file disappears and the same audio shows up
      somewhere else, Nomarr treats it as a move instead of losing its analysis.
    </>
  ),
  analyse: (
    <>
      Each song is decoded and fed through two families of neural networks (Discogs EffNet and MusiCNN). Their
      &ldquo;backbones&rdquo; turn the sound into an embedding — a list of numbers that places the song in a space where
      similar-sounding songs sit close together. Small &ldquo;heads&rdquo; read that embedding and score specific
      qualities: is it danceable, happy, aggressive, relaxed, sung or instrumental. This runs on your GPU when there is
      one.
    </>
  ),
  calibrate: (
    <>
      Each head outputs a raw score on its own scale. It isn't a probability or a confidence; it only means something
      next to other scores from the same head, and one head may rarely go above 0.3 while another hovers near 0.9.
      Calibration looks at how every head scores your whole library and places those scores on one common scale, so a
      score from one head can be weighed against a score from another. Songs then land in mood tiers: <b>strict</b>{" "}
      holds the moods with the highest calibrated scores, <b>regular</b> adds the next band, and <b>loose</b> adds the
      rest that clear the bar. Each wider tier includes the narrower ones, and when two opposite moods both qualify
      (say, aggressive and relaxed) neither is written.
    </>
  ),
  write: (
    <>
      The results are written into the files themselves as <code>nom:</code> tags (for example{" "}
      <code>nom:mood-regular</code>), so they travel with your music to any player. Nomarr writes safely: it checks the
      file hasn't changed since it was scanned, writes a copy, and only then swaps it in.
    </>
  ),
  search: (
    <>
      Each song needs a short list of numbers for how it sounds, made once, so your words can be compared with it. A
      song Nomarr analyses gets its numbers during the analysis. For songs analysed earlier the work is long and runs in
      the background by itself, and again after a restart. It waits while songs are being analysed. While it works the
      search can only find the songs done so far. Stop ends it after the song it is on, and Continue starts it again. It
      never changes your files or tags.
    </>
  ),
};

export const WRITE_MODES = [
  {
    value: "minimal",
    label: "Yes — mood tags",
    hint: "Writes the mood tiers into each file. Players and smart playlists can use them.",
  },
  {
    value: "none",
    label: "No — keep my files untouched",
    hint: "Results stay inside Nomarr. You can turn writing on later.",
  },
] as const;

/** What each file-write mode does, shown under the mode control for the mode that is set. */
export const WRITE_MODE_HINTS = {
  none: "Files are never touched. Results stay inside Nomarr.",
  minimal: "Writes the mood tiers into each file. Players and smart playlists can use them.",
  full: "Writes every raw score as well as the mood tiers. Raw scores can still move when moods are re-calibrated, so files may be rewritten afterwards.",
} as const;

/** Why Full is greyed out (shown only while Full is not the current mode). */
export const FULL_WRITE_PENDING =
  "Full (every raw score) isn't available yet: those scores still move each time moods are re-calibrated.";

/** Labels for the write-mode control. */
export const WRITE_MODE_LABELS = { none: "Don't write", minimal: "Mood tags", full: "Every score" } as const;

/** Body of the confirmation shown before a write-mode change. */
export const WRITE_MODE_CONFIRM = {
  none: "Nomarr will stop writing tags into this library's files.",
  minimal: "Nomarr will write the mood tiers into every file in this library at the next write.",
  full: "Nomarr will write every raw score into every file in this library at the next write.",
} as const;

export const WATCH_EXPLAINER: ReactNode = (
  <>
    Watching notices new or changed music without a manual scan. <b>Poll</b> checks every few minutes and works on any
    drive, including network shares. <b>Event</b> reacts instantly but only works on local disks. <b>Off</b> means you
    scan by hand. Choose Off if you also edit tags in another app: a scan takes the tags of every file that changed, and
    your Curate edits to those files are lost if they were not written yet.
  </>
);

/** One line under each step's name when it is opened, before its controls. */
export const STEP_WHY: Record<StepKey, string> = {
  scan: "Walks your music folders and notes every song. Moved files keep their analysis.",
  analyse: "Listens to each song and works out how it sounds.",
  calibrate:
    "Puts every model's scores on one scale made from your library, then decides moods. Runs by itself after analysis.",
  write: "The only step that changes your files, and only where you allow it.",
  search: "Lets you find songs by describing them, such as “calm piano at night”. Runs by itself after analysis.",
};

export const STEP_LABELS: Record<StepKey, string> = {
  scan: "Read files",
  analyse: "Analyse",
  calibrate: "Calibrate",
  write: "Write tags",
  search: "Prepare search",
};

export const PIPELINE_CARD_TITLE = "Pipeline";
export const PIPELINE_CARD_HINT = "Runs by itself. Open a step for its controls.";
export const WELCOME_TITLE = "Welcome. Where is your music?";
export const WELCOME_TEXT = "Nomarr listens to every song and works out how it sounds. Nothing leaves this machine.";

/** Home's status line, by what the pipeline is doing. */
export const homeHeadline = {
  upToDate: "Everything is up to date",
  watching: (count: number) =>
    count === 1
      ? "Nomarr is watching your library for new music."
      : `Nomarr is watching ${count} libraries for new music.`,
  notWatching: "Nomarr reads your music when you press Scan now.",
  needs: (count: number) => (count === 1 ? "One thing needs you" : `${count} things need you`),
  restUpToDate: "Everything else is up to date.",
  unfinished: "Not everything is finished",
  unfinishedText: "The step that stopped is marked below. Nomarr goes on by itself when it can.",
  working: {
    scan: "Reading your files",
    analyse: "Listening to your music",
    calibrate: "Calibrating moods",
    write: "Writing tags into your files",
    search: "Preparing search",
  } as Record<StepKey, string>,
  nothingNeedsYou: "Nothing needs you. Finished songs already work in Explore and Playlists.",
};

export const NEEDS_YOU_LABEL = "Needs you";
export const SEE_WHAT_TO_DO = "See what to do";
export const QUICK_LINKS = { mix: "Make a mix", find: "Find a song", check: "Things to check" } as const;

/** Under the folder picker when libraries exist: which folders are taken. */
export const alreadyAdded = (libraries: readonly { name: string; root_path: string }[]): string =>
  `Already added: ${libraries.map((library) => `${library.name} (${library.root_path})`).join(", ")}.`;

/** Where Settings is mentioned from a Home panel. */
export const ADD_LIBRARY_NOTE = "Add, rename or remove a library in";

/** What each library control, step button and setting says, once: Home and Settings read the same words. */
export interface ControlCopy {
  title: string;
  help: string;
  /** Button and option texts, so Settings search finds them. */
  words?: readonly string[];
  /** Shown only in Expert (folded under Advanced in Simple). */
  expert?: boolean;
}

export const CONTROLS = {
  scan: {
    title: "Scan for changes",
    help: "Reads only new, changed and moved files. To read every file again, use Full rescan under More controls.",
    words: ["Scan now", "Cancel scan"],
  },
  watch: {
    title: "Watch for changes",
    help: "Checks for new music by itself.",
    words: ["Poll", "Event", "Off"],
  },
  rescan: {
    title: "Full rescan",
    help: "Reads every file again. Needed only if a scan missed something.",
    words: ["Full rescan…"],
    expert: true,
  },
  repair: {
    title: "Repair tags",
    help: "Reads the tags out of every file again. Edits not yet written are lost.",
    words: ["Repair…"],
    expert: true,
  },
  writeMode: {
    title: "Write tags into files",
    help: "Whether Nomarr may put results into the files.",
    words: ["Don't write", "Mood tags", "Every score"],
  },
  autoWrite: {
    title: "When to write",
    help: "Nomarr can write by itself, or only when you press Write.",
    words: ["By itself, after analysis"],
  },
  writeNow: {
    title: "Write now",
    help: "Writes what is waiting into the files.",
    words: ["Write"],
  },
  authority: {
    title: "When Nomarr and a file disagree",
    help: "Another program changed the file since Nomarr wrote it.",
    words: ["Leave those files alone", "Nomarr's tags win", "The file's tags win", "Write with this choice"],
    expert: true,
  },
  workers: {
    title: "Songs analysed at once",
    help: "Automatic uses as many as your GPU memory, RAM and CPU have room for. A number is the most it may run; a lower one uses less of your graphics card.",
    words: ["Automatic", "Graphics card", "GPU", "Workers"],
  },
  vram: {
    title: "Re-measure GPU memory",
    help: "Nomarr learns how much GPU memory each model needs. That amount only goes up, so it can end up higher than needed. Re-measure forgets it, and Nomarr learns it again the next time the models load. Use it when Nomarr takes more GPU memory than you expect, or after changing GPU or drivers.",
    words: ["Re-measure", "Graphics card"],
    expert: true,
  },
  calibrate: {
    title: "Measure again",
    help: "Looks at every score in your library and puts them on one scale, so a song's moods are judged against your own music.",
    words: ["Measure again", "Calibrate", "Calibration"],
  },
  apply: {
    title: "Apply to songs",
    help: "Decides every song's moods again from the last measurement.",
    words: ["Apply", "Calibrate", "Calibration"],
  },
  thresholds: {
    title: "Cut-offs and score charts",
    help: "Per model, in Research.",
    words: ["Open"],
    expert: true,
  },
  search: {
    title: "Prepare search",
    help: "Makes the numbers that let you find songs by description. New songs are added by themselves.",
    words: ["Stop", "Continue", "Try again"],
  },
} as const satisfies Record<string, ControlCopy>;

export type ControlId = keyof typeof CONTROLS;

/** Dynamic help lines of controls whose help depends on their value. */
export const AUTO_WRITE_HELP = {
  on: "Writes by itself once analysis has finished.",
  off: "Files change only when you press Write.",
} as const;

export const WATCH_HELP = {
  poll: "Checks every few minutes. Works on network drives.",
  event: "Reacts at once. Local disks only.",
  off: "You scan by hand.",
} as const;

export const VRAM_STATUS = {
  done: "Cleared. Measured again the next time the models load.",
  idle: "Measured automatically while songs are analysed.",
} as const;

export const WRITE_NOW_NOTHING = "Nothing is waiting to be written.";
export const writeNowHelp = (files: number, edits: number): string => {
  const parts: string[] = [];
  if (files > 0)
    parts.push(`${formatCount(files)} ${files === 1 ? "file has" : "files have"} tags that are not written yet`);
  if (edits > 0)
    parts.push(
      `${formatCount(edits)} ${edits === 1 ? "song has an edit" : "songs have edits"} from Curate that ${edits === 1 ? "is" : "are"} not in the files yet`,
    );
  return parts.length ? `${parts.join(". ")}.` : WRITE_NOW_NOTHING;
};

/** The write button's label: what it will write, when that is one kind of thing. */
export const writeLabel = (files: number, edits: number): string => {
  if (files > 0 && edits === 0) return `Write ${formatCount(files)} ${files === 1 ? "file" : "files"}`;
  if (edits > 0 && files === 0) return `Write ${formatCount(edits)} ${edits === 1 ? "edit" : "edits"}`;
  return "Write now";
};

export const AUTHORITY_OPTIONS = {
  none: "Leave those files alone",
  files: "Nomarr's tags win",
  database: "The file's tags win",
} as const;

export const AUTHORITY_CONFIRM = {
  files:
    "Nomarr's tags are written over files that changed elsewhere but hold the same audio. The tags those files have now are replaced.",
  database:
    "Nomarr takes the tags of same-audio files that changed elsewhere. Edits to those songs that are not written yet are lost.",
} as const;

export const FULL_RESCAN_CONFIRM = {
  title: "Read every file again?",
  body: "Every file in the library is read again, not only what changed. It can take a long while on a large library.",
  confirm: "Full rescan",
};

export const WRITE_FAILED = {
  title: "Some files could not be written",
  detail: "Check that Nomarr may change files in your music folders, then try again.",
};

/** The Prepare search step, by the state of the song vectors. */
export const searchStep = {
  notInstalled: "Search by description needs a model this install does not include.",
  waiting: "Starts when analysis has finished.",
  waitingForAnalysis: (done: number, total: number) =>
    `Waits for analysis to finish. ${formatCount(done)} of ${formatCount(total)} songs are ready.`,
  running: (done: number, total: number) => `${formatCount(done)} of ${formatCount(total)} songs prepared.`,
  ready: "All songs can be found by description.",
  readyCount: (n: number) => `All ${formatCount(n)} songs can be found by description.`,
  byItself: (missing: number) =>
    `${formatCount(missing)} ${missing === 1 ? "song is" : "songs are"} still to prepare. Nomarr does it by itself.`,
  stopped: (done: number, total: number) => `Stopped at ${formatCount(done)} of ${formatCount(total)} songs.`,
  stoppedDetail: (missing: number) =>
    `You stopped it. Descriptions find only the songs prepared so far, and ${formatCount(missing)} are missing.`,
  failed: (error: string) => `Preparing search failed: ${error}`,
  gaveUp: "Nomarr gave up retrying.",
  retrying: "Nomarr tries again by itself.",
  unreadable: (n: number) =>
    `${formatCount(n)} ${n === 1 ? "song" : "songs"} could not be read. Try again reads ${n === 1 ? "it" : "them"} once more.`,
  partTitle: "Search is only partly ready",
  failedTitle: "Preparing search stopped",
  perLibrary: (name: string, left: number) => `${name}: ${formatCount(left)} left`,
};

export const searchControl = {
  readyByItself: (songs: number) => `All ${formatCount(songs)} songs are ready. New songs are added by themselves.`,
  stoppedHelp: "Stopped. New songs are not added until you continue.",
  notInstalled: "Search by description needs a model this install does not include.",
};

export const SAVED = "Saved";
export const SAVING = "Saving…";
