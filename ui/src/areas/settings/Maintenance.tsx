import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Eye, EyeOff, KeyRound } from "lucide-react";
import { useState } from "react";

import { API_KEY_HOW, CLEAN_NOM_HOW, CLEAR_LIBRARY_HOW, RESTART_HOW, VRAM_HOW } from "@/copy/settings";
import { api, unwrap } from "@/lib/api";
import { Button } from "@/ui/Button";
import { Card, CardTitle } from "@/ui/Card";
import { ConfirmButton } from "@/ui/Confirm";
import { Explain } from "@/ui/Layers";

export function ApiKey() {
  const [shown, setShown] = useState(false);
  const queryClient = useQueryClient();
  const key = useQuery({
    queryKey: ["api-key"],
    enabled: shown,
    queryFn: async () => unwrap(await api.GET("/api/web/api-key")).api_key,
  });
  const regenerate = useMutation({
    mutationFn: async () => unwrap(await api.POST("/api/web/api-key/regenerate")).api_key,
    onSuccess: (value) => {
      queryClient.setQueryData(["api-key"], value);
      setShown(true);
    },
  });
  return (
    <Card>
      <CardTitle>API key</CardTitle>
      <div className="flex flex-wrap items-center gap-2">
        <code className="min-w-0 flex-1 truncate rounded-lg bg-bg px-3 py-2 text-sm">
          {shown ? (key.data ?? "…") : "••••••••••••••••••••••••"}
        </code>
        <Button size="sm" tone="ghost" onClick={() => setShown(!shown)} aria-label={shown ? "Hide key" : "Show key"}>
          {shown ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
        </Button>
        <ConfirmButton
          title="Make a new API key?"
          body="The current key stops working straight away. Anything using it needs the new one."
          confirmLabel="Make new key"
          onConfirm={() => regenerate.mutate()}
          disabled={regenerate.isPending}
        >
          <KeyRound className="size-4" /> New key
        </ConfirmButton>
      </div>
      <Explain id="settings.api-key" title="What is it for?">
        {API_KEY_HOW}
      </Explain>
    </Card>
  );
}

export function Maintenance() {
  const queryClient = useQueryClient();
  const preview = useQuery({
    queryKey: ["clean-nom"],
    queryFn: async () => unwrap(await api.GET("/api/web/admin/clean-nom-tags")),
  });
  const clean = useMutation({
    mutationFn: async () => unwrap(await api.POST("/api/web/admin/clean-nom-tags")),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["clean-nom"] }),
  });
  const probe = useMutation({ mutationFn: async () => unwrap(await api.POST("/api/web/machine-learning/vram-probe")) });
  const restart = useMutation({ mutationFn: async () => unwrap(await api.POST("/api/web/admin/restart")) });
  const clearLibrary = useMutation({
    mutationFn: async () => unwrap(await api.POST("/api/web/library/clear-data")),
    onSuccess: () => void queryClient.invalidateQueries(),
  });
  const leftovers = preview.data?.assignments ?? 0;

  return (
    <Card>
      <CardTitle>Maintenance</CardTitle>
      <div className="divide-y divide-line">
        <section className="py-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h3 className="font-medium">Clean up old nom: tags</h3>
              <p className="text-sm text-muted">
                {clean.data
                  ? `Removed ${clean.data.assignments_removed} tags from ${clean.data.songs_affected} songs; their files will be rewritten.`
                  : leftovers
                    ? `${leftovers} leftover tags on ${preview.data?.songs} songs.`
                    : "Nothing to clean."}
              </p>
            </div>
            <ConfirmButton
              title="Remove leftover nom: tags?"
              body={`${leftovers} tags on ${preview.data?.songs ?? 0} songs will be removed, and those files rewritten on the next tag write.`}
              confirmLabel="Clean up"
              disabled={!leftovers || clean.isPending}
              onConfirm={() => clean.mutate()}
            >
              Clean up
            </ConfirmButton>
          </div>
          <Explain id="settings.clean-nom" title="Which tags go?">
            {CLEAN_NOM_HOW}
          </Explain>
          {clean.isError && <p className="text-sm text-alert">{clean.error.message}</p>}
        </section>
        <section className="py-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h3 className="font-medium">Re-measure GPU memory</h3>
              <p className="text-sm text-muted">
                {probe.data ? "Scheduled — it runs when analysis next starts." : "Measured automatically on first run."}
              </p>
            </div>
            <Button size="sm" tone="quiet" disabled={probe.isPending || !!probe.data} onClick={() => probe.mutate()}>
              Re-measure
            </Button>
          </div>
          <Explain id="settings.vram" title="Why measure?">
            {VRAM_HOW}
          </Explain>
        </section>
        <section className="py-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h3 className="font-medium">Clear library data</h3>
              <p className="text-sm text-muted">
                {clearLibrary.isSuccess
                  ? "Cleared. Scan your libraries to import them again."
                  : "For a full re-import."}
              </p>
            </div>
            <ConfirmButton
              title="Clear all library data?"
              body={CLEAR_LIBRARY_HOW}
              confirmLabel="Clear library data"
              disabled={clearLibrary.isPending}
              onConfirm={() => clearLibrary.mutate()}
            >
              {clearLibrary.isPending ? "Clearing…" : "Clear"}
            </ConfirmButton>
          </div>
          {clearLibrary.isError && <p className="text-sm text-alert">{clearLibrary.error.message}</p>}
        </section>
        <section className="py-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h3 className="font-medium">Restart Nomarr</h3>
              <p className="text-sm text-muted">{restart.data ? restart.data.message : "Rarely needed."}</p>
            </div>
            <ConfirmButton
              title="Restart Nomarr?"
              body={RESTART_HOW}
              confirmLabel="Restart"
              disabled={restart.isPending}
              onConfirm={() => restart.mutate()}
            >
              Restart
            </ConfirmButton>
          </div>
        </section>
      </div>
    </Card>
  );
}
