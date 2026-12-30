import { useLibraries, useLibraryActions, type WriteAuthority } from "./libraries";
import { useStatus } from "./status";

/**
 * Writing what is waiting into the files, per library: tags from analysis and edits from Curate alike. One hook,
 * so the Write tags step, its "Write now" row and the "when Nomarr and a file disagree" choice all press the same thing.
 */
export function useWriteNow() {
  const libraries = useLibraries().data ?? [];
  const snapshot = useStatus();
  const actions = useLibraryActions();
  const writers = libraries.filter((library) => library.file_write_mode !== "none");
  const files = writers.reduce(
    (sum, library) =>
      sum +
      (snapshot?.libraries.find((entry) => entry.library_uuid === library.library_uuid)?.pipeline
        ?.pending_write_count ?? 0),
    0,
  );
  const pending = actions.writeTags.isPending;
  const error = actions.writeTags.error;

  /** Writes what waits. With a stronger choice than `none` every file of each library is covered. */
  async function run(authority: WriteAuthority = "none") {
    const jobs: Promise<unknown>[] = [];
    for (const library of writers) {
      const waiting =
        snapshot?.libraries.find((entry) => entry.library_uuid === library.library_uuid)?.pipeline
          ?.pending_write_count ?? 0;
      if (waiting > 0 || authority !== "none") jobs.push(actions.writeTags.mutateAsync({ library, authority }));
    }
    await Promise.allSettled(jobs);
  }

  return { files, pending, error, run, canWrite: writers.length > 0 };
}
