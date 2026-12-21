import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, unwrap } from "./api";
import type { components } from "./api-schema";

export type Library = components["schemas"]["LibraryResponse"];
export type NewLibrary = components["schemas"]["CreateLibraryRequest"];
export type LibraryChanges = components["schemas"]["UpdateLibraryRequest"];
export type WriteAuthority = "none" | "files" | "database";

const KEY = ["libraries"] as const;

export function useLibraries() {
  return useQuery({
    queryKey: KEY,
    queryFn: async () => unwrap(await api.GET("/api/web/library")).libraries,
  });
}

/** Library actions. Each refreshes the library list; live progress arrives over the event stream. */
export function useLibraryActions() {
  const queryClient = useQueryClient();
  const refresh = () => queryClient.invalidateQueries({ queryKey: KEY });
  const path = (library: Library) => ({ params: { path: { library_name: library.library_id } } });

  return {
    create: useMutation({
      mutationFn: async (body: NewLibrary) => unwrap(await api.POST("/api/web/library", { body })),
      onSuccess: refresh,
    }),
    update: useMutation({
      mutationFn: async ({ library, changes }: { library: Library; changes: LibraryChanges }) =>
        unwrap(await api.PATCH("/api/web/library/{library_name}", { ...path(library), body: changes })),
      onSuccess: refresh,
    }),
    remove: useMutation({
      mutationFn: async (library: Library) =>
        unwrap(await api.DELETE("/api/web/library/{library_name}", path(library))),
      onSuccess: refresh,
    }),
    scan: useMutation({
      mutationFn: async ({ library, full }: { library: Library; full: boolean }) =>
        unwrap(
          full
            ? await api.POST("/api/web/library/{library_name}/scan/full", path(library))
            : await api.POST("/api/web/library/{library_name}/scan/quick", path(library)),
        ),
      onSuccess: refresh,
    }),
    cancelScan: useMutation({
      mutationFn: async (library: Library) =>
        unwrap(await api.POST("/api/web/library/{library_name}/scan/cancel", path(library))),
    }),
    writeTags: useMutation({
      mutationFn: async ({ library, authority = "none" }: { library: Library; authority?: WriteAuthority }) =>
        unwrap(
          await api.POST("/api/web/library/{library_name}/write-tag", {
            ...path(library),
            body: { overwrite: authority },
          }),
        ),
    }),
    repairTags: useMutation({
      mutationFn: async (library: Library) =>
        unwrap(await api.POST("/api/web/library/{library_name}/repair-tags", path(library))),
    }),
  };
}
