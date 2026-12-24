import { useMutation, useQueryClient } from "@tanstack/react-query";

import { api, unwrap } from "./api";
import { useLibraries, useLibraryActions, type WriteAuthority } from "./libraries";
import { useCurateWaiting } from "./pipeline";
import { useStatus } from "./status";

/**
 * Writing what is waiting into the files, in the two ways Nomarr has: tags from analysis, per library, and the
 * edits made in Curate, for all libraries. One hook, so the Write tags step, its "Write now" row and the
 * "when Nomarr and a file disagree" choice all press the same thing.
 */
export function useWriteNow() {
  const queryClient = useQueryClient();
  const libraries = useLibraries().data ?? [];
  const snapshot = useStatus();
  const actions = useLibraryActions();
  const curate = useCurateWaiting();
  const commit = useMutation({
    mutationFn: async (overwrite: WriteAuthority) =>
      unwrap(await api.POST("/api/web/tag-curation/commit", { body: { overwrite } })),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["curate"] }),
  });
  const writers = libraries.filter((library) => library.file_write_mode !== "none");
  const files = writers.reduce(
    (sum, library) =>
      sum +
      (snapshot?.libraries.find((entry) => entry.library_uuid === library.library_uuid)?.pipeline
        ?.pending_write_count ?? 0),
    0,
  );
  const edits = curate.data?.count ?? 0;
  const pending = actions.writeTags.isPending || commit.isPending;
  const error = actions.writeTags.error ?? commit.error;

  /** Writes what waits. With a stronger choice than `none` every file of each library is covered. */
  async function run(authority: WriteAuthority = "none") {
    const jobs: Promise<unknown>[] = [];
    for (const library of writers) {
      const waiting =
        snapshot?.libraries.find((entry) => entry.library_uuid === library.library_uuid)?.pipeline
          ?.pending_write_count ?? 0;
      if (waiting > 0 || authority !== "none") jobs.push(actions.writeTags.mutateAsync({ library, authority }));
    }
    if (edits > 0 || authority !== "none") jobs.push(commit.mutateAsync(authority));
    await Promise.allSettled(jobs);
  }

  return { files, edits, pending, error, run, canWrite: writers.length > 0 };
}
