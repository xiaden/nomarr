import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Copy, KeyRound, XCircle } from "lucide-react";
import { useState } from "react";

import { NAVIDROME_INTRO, NAVIDROME_TOML, PLUGIN_ENROL } from "@/copy/playlists";
import { api, unwrap } from "@/lib/api";
import { withoutSaved } from "@/lib/drafts";
import { timeOfDay } from "@/lib/format";
import { useExpired } from "@/lib/expiry";
import { useConfig, useSetConfig } from "@/lib/config";
import { Button } from "@/ui/Button";
import { Card, CardTitle } from "@/ui/Card";
import { ConfirmButton } from "@/ui/Confirm";
import { Input, Label } from "@/ui/Field";
import { Advanced, Explain } from "@/ui/Layers";
import { NAVIDROME_COPY } from "@/copy/settings";
import { Status } from "@/ui/Status";

const FIELDS = [
  { key: "navidrome_api_url", label: "Navidrome address", placeholder: "e.g. http://navidrome:4533", secret: false },
  { key: "navidrome_api_key", label: "API key", placeholder: "Leave empty to keep the saved one", secret: true },
] as const;

export function NavidromeConnection() {
  const config = useConfig();
  const save = useSetConfig();
  const [draft, setDraft] = useState<Record<string, string>>({});
  const ping = useMutation({ mutationFn: async () => unwrap(await api.POST("/api/web/navidrome/ping")) });
  const toml = useQuery({
    queryKey: ["navidrome", "toml"],
    queryFn: async () => unwrap(await api.GET("/api/web/navidrome/config")).config,
  });

  // An empty secret field keeps the saved value, also after something was typed and removed again.
  const pending = Object.entries(draft).filter(
    ([key, value]) => value.trim() !== "" || !FIELDS.some((field) => field.secret && field.key === key),
  );

  async function saveAll() {
    for (const [key, value] of pending) {
      await save.mutateAsync({ key, value });
      setDraft((current) => withoutSaved(current, key, value));
    }
    ping.mutate();
  }

  return (
    <>
      <Card data-control="navidrome">
        <CardTitle>{NAVIDROME_COPY.connection.title}</CardTitle>
        <p className="mb-4 text-sm text-muted">{NAVIDROME_INTRO}</p>
        <div className="grid gap-3 sm:grid-cols-2">
          {FIELDS.map((field) => (
            <Label key={field.key} text={field.label}>
              <Input
                type={field.secret ? "password" : "text"}
                autoComplete="off"
                placeholder={field.placeholder}
                value={draft[field.key] ?? (field.secret ? "" : String(config.data?.[field.key] ?? ""))}
                onChange={(event) => setDraft({ ...draft, [field.key]: event.target.value })}
              />
            </Label>
          ))}
        </div>
        <Explain id="settings.navidrome-key" title="Where do I get an API key?">
          {NAVIDROME_COPY.connection.key}
        </Explain>
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <Button tone="primary" disabled={pending.length === 0 || save.isPending} onClick={saveAll}>
            Save
          </Button>
          <Button onClick={() => ping.mutate()} disabled={ping.isPending}>
            {ping.isPending ? "Testing…" : "Test connection"}
          </Button>
          {ping.data &&
            (ping.data.ok ? (
              <span className="inline-flex items-center gap-1 text-sm text-calm">
                <CheckCircle2 className="size-4" /> Connected
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 text-sm text-alert">
                <XCircle className="size-4" /> {String(ping.data.error ?? "Not reachable")}
              </span>
            ))}
        </div>
        {ping.isError && (
          <Status kind="error" className="mt-2">
            {ping.error.message}
          </Status>
        )}
        {save.isError && (
          <Status kind="error" className="mt-2">
            {save.error.message}
          </Status>
        )}
      </Card>
      <PluginEnrolment />
      <Card data-control="toml">
        <CardTitle>{NAVIDROME_COPY.toml.title}</CardTitle>
        <p className="mb-3 text-sm text-muted">{NAVIDROME_COPY.toml.help}</p>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            size="sm"
            className="min-h-11"
            disabled={!toml.data}
            onClick={() => toml.data && navigator.clipboard.writeText(toml.data)}
          >
            <Copy className="size-4" /> Copy
          </Button>
        </div>
        <Explain id="playlists.navidrome-toml" title="Why is this needed?">
          {NAVIDROME_TOML}
        </Explain>
        <Advanced id="playlists.navidrome-toml-text" title="navidrome.toml">
          {toml.isLoading ? (
            <Status kind="loading">Loading navidrome.toml…</Status>
          ) : toml.isError ? (
            <Status kind="error">{toml.error.message}</Status>
          ) : (
            <pre className="max-h-72 overflow-auto rounded-lg bg-bg p-3 text-xs">{toml.data}</pre>
          )}
        </Advanced>
      </Card>
    </>
  );
}
/** One-time enrolment codes for the Navidrome plugin, and the plugins already signed in. */
function PluginEnrolment() {
  const queryClient = useQueryClient();
  const clients = useQuery({
    queryKey: ["navidrome", "clients"],
    queryFn: async () => unwrap(await api.GET("/api/web/api-key/navidrome-clients")),
  });
  const create = useMutation({
    mutationFn: async () => unwrap(await api.POST("/api/web/api-key/navidrome-enrolment-code")),
  });
  const revoke = useMutation({
    mutationFn: async (clientId: string) => {
      // 204 has no body, so check the status rather than unwrap the data.
      const result = await api.DELETE("/api/web/api-key/navidrome-clients/{client_id}", {
        params: { path: { client_id: clientId } },
      });
      if (!result.response.ok) throw new Error(`Sign out failed (${result.response.status})`);
    },
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["navidrome", "clients"] }),
  });
  const code = create.data;
  const expired = useExpired(code?.expires_at);

  return (
    <Card data-control="plugin">
      <CardTitle>{NAVIDROME_COPY.plugin.title}</CardTitle>
      <div className="flex flex-wrap items-center gap-2">
        <Button tone="action" disabled={create.isPending} onClick={() => create.mutate()}>
          <KeyRound className="size-4" /> {code ? "New enrolment code" : "Create enrolment code"}
        </Button>
        {code && (
          <>
            <code className="rounded-lg bg-bg px-3 py-2 text-sm">{code.code}</code>
            <Button
              size="sm"
              tone="ghost"
              aria-label="Copy code"
              onClick={() => navigator.clipboard.writeText(code.code)}
            >
              <Copy className="size-4" />
            </Button>
            <span className="text-sm text-muted">
              {expired ? "Expired; make a new one." : `Works once, until ${timeOfDay(code.expires_at)}.`}
            </span>
          </>
        )}
      </div>
      {create.isError && (
        <Status kind="error" className="mt-2">
          {create.error.message}
        </Status>
      )}
      <Explain id="playlists.plugin-enrol" title="How does it sign in?">
        {PLUGIN_ENROL}
      </Explain>
      <h3 className="mt-4 font-medium">Signed-in plugins</h3>
      {clients.data && clients.data.length > 0 ? (
        <ul className="divide-y divide-line">
          {clients.data.map((client) => (
            <li key={client.client_id} className="flex flex-wrap items-center justify-between gap-3 py-2">
              <div>
                <p className="text-sm">{client.name}</p>
                <p className="text-xs text-muted">Since {new Date(client.created_at * 1000).toLocaleDateString()}</p>
              </div>
              <ConfirmButton
                title={`Sign out ${client.name}?`}
                body="The plugin stops working with Nomarr straight away. It needs a new enrolment code to sign in again."
                confirmLabel="Sign out"
                disabled={revoke.isPending}
                onConfirm={() => revoke.mutate(client.client_id)}
              >
                Sign out
              </ConfirmButton>
            </li>
          ))}
        </ul>
      ) : clients.isLoading ? (
        <Status kind="loading">Loading signed-in plugins…</Status>
      ) : (
        <Status kind="empty">None yet.</Status>
      )}
      {revoke.isError && (
        <Status kind="error" className="mt-2">
          {revoke.error.message}
        </Status>
      )}
    </Card>
  );
}
