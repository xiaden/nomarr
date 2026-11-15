import { useMutation, useQuery } from "@tanstack/react-query";
import { CheckCircle2, Copy, XCircle } from "lucide-react";
import { useState } from "react";

import { NAVIDROME_INTRO, NAVIDROME_TOML, PERSONAL } from "@/copy/playlists";
import { api, unwrap } from "@/lib/api";
import { useConfig, useSetConfig } from "@/lib/config";
import { Button } from "@/ui/Button";
import { Card, CardTitle } from "@/ui/Card";
import { Input, Label } from "@/ui/Field";
import { Advanced, Explain } from "@/ui/Layers";

const FIELDS = [
  { key: "navidrome_api_url", label: "Navidrome address", placeholder: "http://navidrome:4533", secret: false },
  { key: "navidrome_api_user", label: "User", placeholder: "admin", secret: false },
  { key: "navidrome_api_password", label: "Password", placeholder: "••••••••", secret: true },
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

  async function saveAll() {
    for (const [key, value] of Object.entries(draft)) await save.mutateAsync({ key, value });
    setDraft({});
    ping.mutate();
  }

  return (
    <>
      <Card>
        <CardTitle>Connect to Navidrome</CardTitle>
        <p className="mb-4 text-sm text-muted">{NAVIDROME_INTRO}</p>
        <div className="grid gap-3 sm:grid-cols-3">
          {FIELDS.map((field) => (
            <Label key={field.key} text={field.label}>
              <Input
                type={field.secret ? "password" : "text"}
                placeholder={field.placeholder}
                value={draft[field.key] ?? (field.secret ? "" : String(config.data?.[field.key] ?? ""))}
                onChange={(event) => setDraft({ ...draft, [field.key]: event.target.value })}
              />
            </Label>
          ))}
        </div>
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <Button tone="primary" disabled={Object.keys(draft).length === 0 || save.isPending} onClick={saveAll}>
            Save
          </Button>
          <Button onClick={() => ping.mutate()} disabled={ping.isPending}>
            Test connection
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
        {save.isError && <p className="mt-2 text-sm text-alert">{save.error.message}</p>}
      </Card>
      <Card>
        <CardTitle>Personal mixes</CardTitle>
        <p className="text-sm text-muted">{PERSONAL}</p>
      </Card>
      <Card>
        <CardTitle>Show Nomarr's tags in Navidrome</CardTitle>
        <Explain id="playlists.navidrome-toml" title="Why is this needed?">{NAVIDROME_TOML}</Explain>
        <Advanced id="playlists.navidrome-toml-text" title="navidrome.toml">
          <pre className="max-h-72 overflow-auto rounded-lg bg-bg p-3 text-xs">{toml.data ?? "Loading…"}</pre>
          <Button className="mt-2" size="sm" onClick={() => toml.data && navigator.clipboard.writeText(toml.data)}>
            <Copy className="size-4" /> Copy
          </Button>
        </Advanced>
      </Card>
    </>
  );
}
