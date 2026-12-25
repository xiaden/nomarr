/** What an album's row says about sending it, when its songs came to different outcomes. */

export interface SongOutcome {
  outcome: string | null;
  detail: string | null;
}

/** Outcomes of a song Lidarr is still to work on, or is working on. */
const IN_PROGRESS = new Set(["next", "in_line", "scanned", "searching", "queued", "artist_added", "matched"]);

/** Outcomes after which a song can be sent again. */
const SENDABLE = new Set(["failed", "dropped", "no_lossless", "other_edition", "not_in_lidarr", "changed"]);

/** Sent with success. Every other outcome that is not in progress is a failure. */
const DONE = new Set(["grabbed", "arrived"]);

function rank(outcome: string): number {
  if (IN_PROGRESS.has(outcome)) return 0;
  return DONE.has(outcome) ? 2 : 1;
}

/** The outcome that matters to the user: something in progress first, then a failure, then done. None when no song was sent. */
export function albumOutcome(songs: readonly SongOutcome[]): SongOutcome | null {
  let shown: SongOutcome | null = null;
  for (const song of songs) {
    if (song.outcome === null) continue;
    if (shown === null || rank(song.outcome) < rank(shown.outcome!)) shown = song;
  }
  return shown;
}

/**
 * An album can be sent when it never was, or when what its row shows is a failure. Songs that were never
 * sent do not matter while the album is downloading: the download brings them too.
 */
export function albumCanBeSent(shown: SongOutcome | null): boolean {
  return shown === null || SENDABLE.has(shown.outcome!);
}
