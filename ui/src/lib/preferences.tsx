import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, useContext, type ReactNode } from "react";

import { api, unwrap } from "./api";

export type Mode = "simple" | "expert";

interface Preferences {
  mode: Mode;
  seen_intros: string[];
  open_layers: string[];
}

interface PreferencesApi extends Preferences {
  setMode: (mode: Mode) => void;
  isLayerOpen: (id: string) => boolean;
  setLayerOpen: (id: string, open: boolean) => void;
  hasSeen: (intro: string) => boolean;
  markSeen: (intro: string) => void;
  replayIntros: () => void;
}

const DEFAULTS: Preferences = { mode: "simple", seen_intros: [], open_layers: [] };
const KEY = ["preferences"] as const;
const Context = createContext<PreferencesApi | null>(null);

/** Server-side UI preferences: Simple/Expert mode, seen intros, layers left open. */
export function PreferencesProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const { data = DEFAULTS } = useQuery({
    queryKey: KEY,
    queryFn: async () => unwrap(await api.GET("/api/web/preferences")),
  });
  const save = useMutation({
    mutationFn: async (changes: Partial<Preferences>) =>
      unwrap(await api.PATCH("/api/web/preferences", { body: changes })),
    onMutate: (changes) => queryClient.setQueryData(KEY, { ...data, ...changes }),
    onSuccess: (saved) => queryClient.setQueryData(KEY, saved),
  });

  const value: PreferencesApi = {
    ...data,
    setMode: (mode) => save.mutate({ mode }),
    isLayerOpen: (id) => data.open_layers.includes(id),
    setLayerOpen: (id, open) =>
      save.mutate({
        open_layers: open ? [...data.open_layers, id] : data.open_layers.filter((layer) => layer !== id),
      }),
    hasSeen: (intro) => data.seen_intros.includes(intro),
    markSeen: (intro) => save.mutate({ seen_intros: [...data.seen_intros, intro] }),
    replayIntros: () => save.mutate({ seen_intros: [] }),
  };
  return <Context.Provider value={value}>{children}</Context.Provider>;
}

export function usePreferences(): PreferencesApi {
  const value = useContext(Context);
  if (!value) throw new Error("usePreferences must be used inside PreferencesProvider");
  return value;
}
