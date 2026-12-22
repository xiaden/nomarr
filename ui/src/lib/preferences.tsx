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
  // Every change is computed from the latest cached preferences, not from this
  // render's snapshot, so two quick changes (opening two layers) both survive.
  const latest = () => queryClient.getQueryData<Preferences>(KEY) ?? data;
  const save = useMutation({
    mutationKey: KEY,
    mutationFn: async (changes: Partial<Preferences>) =>
      unwrap(await api.PATCH("/api/web/preferences", { body: changes })),
    onSuccess: (saved) => {
      // While other saves are in flight their answers would roll the cache back; the last one settles it.
      if (queryClient.isMutating({ mutationKey: KEY }) <= 1) queryClient.setQueryData(KEY, saved);
    },
  });
  const change = (make: (current: Preferences) => Partial<Preferences>) => {
    const changes = make(latest());
    queryClient.setQueryData(KEY, { ...latest(), ...changes });
    save.mutate(changes);
  };

  const value: PreferencesApi = {
    ...data,
    setMode: (mode) => change(() => ({ mode })),
    isLayerOpen: (id) => data.open_layers.includes(id),
    setLayerOpen: (id, open) =>
      change((current) => ({
        open_layers: open
          ? [...new Set([...current.open_layers, id])]
          : current.open_layers.filter((layer) => layer !== id),
      })),
    hasSeen: (intro) => data.seen_intros.includes(intro),
    markSeen: (intro) => change((current) => ({ seen_intros: [...new Set([...current.seen_intros, intro])] })),
    replayIntros: () => change(() => ({ seen_intros: [] })),
  };
  return <Context.Provider value={value}>{children}</Context.Provider>;
}

export function usePreferences(): PreferencesApi {
  const value = useContext(Context);
  if (!value) throw new Error("usePreferences must be used inside PreferencesProvider");
  return value;
}
