import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Copy, KeyRound } from "lucide-react";
import { useState } from "react";

import {
  API_KEY_HOW,
  CLEAN_NOM_HOW,
  CLEAR_LIBRARY_HOW,
  CONNECTIONS_COPY,
  DANGER_FOLD,
  DANGER_ZONE_INTRO,
  MAINTENANCE_COPY,
  RESTART_HOW,
} from "@/copy/settings";
import { CLEAR_RESEARCH_BODY } from "@/copy/research";
import { api, unwrap } from "@/lib/api";
import { Button } from "@/ui/Button";
import { Card, CardTitle } from "@/ui/Card";
import { ConfirmButton } from "@/ui/Confirm";
import { Advanced, Explain } from "@/ui/Layers";
import { Status } from "@/ui/Status";
import { formatCount } from "@/lib/format";

export function ApiKey() {
  const queryClient = useQueryClient();
  const status = useQuery({
    queryKey: ["api-key"],
    queryFn: async () => unwrap(await api.GET("/api/web/api-key")).is_set,
  });
  // The key is only ever sent here, once: Nomarr keeps just its digest.
  const regenerate = useMutation({
    mutationFn: async () => unwrap(await api.POST("/api/web/api-key/regenerate")).api_key,
    onSuccess: () => queryClient.setQueryData(["api-key"], true),
  });
  const made = regenerate.data;
  // "idle" until pressed; "failed" where the browser gives no clipboard (plain http on a LAN address).
  const [copy, setCopy] = useState<"idle" | "copied" | "failed">("idle");
  const copyKey = async (key: string) => {
    try {
      await navigator.clipboard.writeText(key);
      setCopy("copied");
    } catch {
      setCopy("failed");
    }
  };
  const makeLabel = (
    <>
      <KeyRound className="size-4" /> {status.data ? "New key" : "Make a key"}
    </>
  );
  return (
    <Card data-control="apiKey">
      <CardTitle>{CONNECTIONS_COPY.apiKey.title}</CardTitle>
      <div className="flex flex-wrap items-center gap-2">
        {made ? (
          <>
            <code className="min-w-0 flex-1 break-all rounded-lg bg-bg px-3 py-2 text-sm">{made}</code>
            <Button size="sm" tone="ghost" aria-label="Copy key" onClick={() => void copyKey(made)}>
              {copy === "copied" ? <Check className="size-4" /> : <Copy className="size-4" />}
            </Button>
          </>
        ) : (
          <span className="min-w-0 flex-1 text-sm text-muted">
            {status.isPending ? "Checking…" : status.isError ? "" : status.data ? "A key is set." : "No key yet."}
          </span>
        )}
        {status.data ? (
          <ConfirmButton
            title="Make a new API key?"
            body="The current key stops working straight away. Anything using it needs the new one."
            confirmLabel="Make new key"
            onConfirm={() => regenerate.mutate()}
            disabled={regenerate.isPending}
          >
            {makeLabel}
          </ConfirmButton>
        ) : (
          // Only when the check said there is no key: a failed check must not offer to replace one.
          !status.isError && (
            <Button
              tone="action"
              disabled={regenerate.isPending || status.isPending}
              onClick={() => regenerate.mutate()}
            >
              {makeLabel}
            </Button>
          )
        )}
      </div>
      {made && (
        <p className="mt-2 text-sm text-muted">
          Copy it now. Nomarr keeps only a fingerprint of the key, so it can't show it again.
          {copy === "copied" && " Copied."}
          {copy === "failed" && " Your browser blocked copying here: select the key and copy it by hand."}
        </p>
      )}
      {(status.isError || regenerate.isError) && (
        <Status kind="error" className="mt-2">
          {(status.error ?? regenerate.error)?.message}
        </Status>
      )}
      <Explain id="settings.api-key" title="What is it for?">
        {API_KEY_HOW}
      </Explain>
    </Card>
  );
}

/** Deletes every experiment's votes and history (Compare, Duels, Moods); library data is untouched. */
function ClearResearch() {
  const queryClient = useQueryClient();
  const clear = useMutation({
    mutationFn: async () => {
      // 204 has no body, so check the status rather than unwrap the data.
      const result = await api.POST("/api/web/research/clear");
      if (!result.response.ok) throw new Error(`Clearing research failed (${result.response.status})`);
    },
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["research"] }),
  });
  return (
    <section className="py-3" data-control="research">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="font-medium">{MAINTENANCE_COPY.research.title}</h3>
          <p className="text-sm text-muted">{clear.isSuccess ? "Research cleared." : MAINTENANCE_COPY.research.help}</p>
        </div>
        <ConfirmButton
          title="Clear all research?"
          body={CLEAR_RESEARCH_BODY}
          confirmLabel="Clear research"
          disabled={clear.isPending}
          onConfirm={() => clear.mutate()}
        >
          Clear research data
        </ConfirmButton>
      </div>
      {clear.error && <Status kind="error">{clear.error.message}</Status>}
    </section>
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
  const restart = useMutation({ mutationFn: async () => unwrap(await api.POST("/api/web/admin/restart")) });
  const clearLibrary = useMutation({
    mutationFn: async () => unwrap(await api.POST("/api/web/library/clear-data")),
    onSuccess: () => void queryClient.invalidateQueries(),
  });
  const leftovers = preview.data?.assignments ?? 0;

  return (
    <>
      <Card>
        <CardTitle>Maintenance</CardTitle>
        <div className="divide-y divide-line">
          <section className="py-3" data-control="clean">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h3 className="font-medium">{MAINTENANCE_COPY.clean.title}</h3>
                {preview.isPending ? (
                  <Status kind="loading">Checking for leftover tags…</Status>
                ) : (
                  <p className="text-sm text-muted">
                    {clean.data
                      ? `Removed ${formatCount(clean.data.removed_song_tags)} tags from ${formatCount(clean.data.changed_songs)} songs; their files will be rewritten.`
                      : leftovers
                        ? `${formatCount(leftovers)} leftover tags on ${formatCount(preview.data?.songs)} songs.`
                        : MAINTENANCE_COPY.clean.help}
                  </p>
                )}
              </div>
              <ConfirmButton
                title="Remove leftover nom: tags?"
                body={`${formatCount(leftovers)} tags on ${formatCount(preview.data?.songs)} songs will be removed, and those files rewritten on the next tag write.`}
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
            {clean.isError && <Status kind="error">{clean.error.message}</Status>}
          </section>
        </div>
      </Card>
      {/* Clearing, restarting and re-measuring are never in Simple's way: they sit behind Advanced. */}
      <Advanced id={DANGER_FOLD} title="Danger zone">
        <p className="mb-2 text-sm text-muted">{DANGER_ZONE_INTRO}</p>
        <div className="divide-y divide-line rounded-lg border border-alert/40 px-4">
          <section className="py-3" data-control="clear">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h3 className="font-medium">{MAINTENANCE_COPY.clear.title}</h3>
                {clearLibrary.isSuccess ? (
                  <Status kind="done">Cleared. Scan your libraries to import them again.</Status>
                ) : (
                  <p className="text-sm text-muted">{MAINTENANCE_COPY.clear.help}</p>
                )}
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
            {clearLibrary.isError && <Status kind="error">{clearLibrary.error.message}</Status>}
          </section>
          <ClearResearch />
          <section className="py-3" data-control="restart">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h3 className="font-medium">{MAINTENANCE_COPY.restart.title}</h3>
                <p className="text-sm text-muted">
                  {restart.data ? restart.data.message : MAINTENANCE_COPY.restart.help}
                </p>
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
      </Advanced>
    </>
  );
}
