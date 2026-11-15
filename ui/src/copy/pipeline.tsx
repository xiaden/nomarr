/**
 * Explanation copy for Home and Pipeline.
 * Drafted from the code and ADRs; awaiting the user's review for accuracy and voice.
 */
import type { ReactNode } from "react";

import type { StageKey } from "@/lib/stage";

export const PIPELINE_OVERVIEW: ReactNode = (
  <>
    <p>
      Nomarr turns audio files into tags in four steps, and each one runs on its own once the last finishes. It{" "}
      <b>reads your files</b> (what's there, what changed, existing tags, an audio fingerprint so moves are
      recognised), <b>listens</b> to each song with machine-learning models, <b>calibrates</b> what the models say
      against your whole collection, and <b>writes</b> the results into your files as <code>nom:</code> tags that any
      player can read.
    </p>
    <p className="mt-2">
      Nothing leaves your machine, and your files are only changed in the last step — and only if you allowed it.
    </p>
  </>
);

export const STAGE_EXPLAINERS: Record<StageKey, ReactNode> = {
  scan: (
    <>
      Nomarr walks your music folder and notes every audio file: its size, when it last changed, and the tags it
      already has. A file counts as changed when its size or modified time differs, so edits are caught even when a
      program keeps the timestamp. Each song also gets an audio fingerprint: if a file disappears and the same audio
      shows up somewhere else, Nomarr treats it as a move instead of losing its analysis.
    </>
  ),
  analyse: (
    <>
      Each song is decoded and fed through two families of neural networks (Discogs EffNet and MusiCNN). Their
      &ldquo;backbones&rdquo; turn the sound into an embedding — a list of numbers that places the song in a space
      where similar-sounding songs sit close together. Small &ldquo;heads&rdquo; read that embedding and score
      specific qualities: is it danceable, happy, aggressive, relaxed, sung or instrumental. This runs on
      your GPU when there is one.
    </>
  ),
  calibrate: (
    <>
      Each head outputs a raw score on its own scale. It isn't a probability or a confidence; it only means something
      next to other scores from the same head, and one head may rarely go above 0.3 while another hovers near 0.9.
      Calibration looks at how every head scores your whole library and places those scores on one common scale, so a
      score from one head can be weighed against a score from another. Songs then land in mood tiers:{" "}
      <b>strict</b> holds the moods with the highest calibrated scores, <b>regular</b> adds the next band, and{" "}
      <b>loose</b> adds the rest that clear the bar. Each wider tier includes the narrower ones, and when two opposite
      moods both qualify (say, aggressive and relaxed) neither is written.
    </>
  ),
  write: (
    <>
      The results are written into the files themselves as <code>nom:</code> tags (for example{" "}
      <code>nom:mood-regular</code>), so they travel with your music to any player. Nomarr writes safely: it checks the
      file hasn't changed since it was scanned, writes a copy, and only then swaps it in.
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

/** Why Full is not offered yet (shown on the disabled choice). */
export const FULL_WRITE_PENDING =
  "Full writes every raw score. It returns once calibration of the classification heads has settled; until then those values still move between calibrations.";

export const WATCH_EXPLAINER: ReactNode = (
  <>
    Watching notices new or changed music without a manual scan. <b>Poll</b> checks every few minutes and works on any
    drive, including network shares. <b>Event</b> reacts instantly but only works on local disks. <b>Off</b> means you
    scan by hand.
  </>
);
