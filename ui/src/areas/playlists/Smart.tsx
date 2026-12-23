import { Download, Plus, Trash2 } from "lucide-react";
import { useState } from "react";

import { NSP, RAW_QUERY, SMART_HOW, SMART_INTRO } from "@/copy/playlists";
import {
  buildQuery,
  download,
  NUMBER_OPS,
  OP_LABELS,
  type Rule,
  STRING_OPS,
  useGenerate,
  usePlaylistTags,
  usePreview,
  useTagValues,
} from "@/lib/playlists";
import { Button } from "@/ui/Button";
import { Card, CardTitle } from "@/ui/Card";
import { Input, Label, Select } from "@/ui/Field";
import { Advanced, Explain } from "@/ui/Layers";
import { PlayButton } from "@/ui/PlayButton";
import { formatCount } from "@/lib/format";
import { Status } from "@/ui/Status";

let nextId = 1;
const newRule = (): Rule => ({ id: nextId++, tag: "nom:mood-regular", op: "contains", value: "" });

function RuleRow({ rule, onChange, onRemove }: { rule: Rule; onChange: (rule: Rule) => void; onRemove: () => void }) {
  const tags = usePlaylistTags();
  const values = useTagValues(rule.tag);
  const numeric = tags.data?.find((tag) => tag.key === rule.tag)?.numeric ?? false;
  const ops = numeric ? NUMBER_OPS : STRING_OPS;
  const listId = `values-${rule.id}`;
  return (
    <div className="grid grid-cols-[1fr_auto] gap-2 sm:grid-cols-[1fr_9rem_1fr_auto]">
      <Select
        className="order-1 sm:order-none"
        aria-label="Tag to match"
        value={rule.tag}
        onChange={(event) => {
          // The operators depend on the tag being picked, not the one being left.
          const pickedNumeric = tags.data?.find((tag) => tag.key === event.target.value)?.numeric ?? false;
          onChange({ ...rule, tag: event.target.value, value: "", op: (pickedNumeric ? NUMBER_OPS : STRING_OPS)[0] });
        }}
      >
        {tags.data?.map((tag) => (
          <option key={tag.key} value={tag.key}>
            {tag.label.charAt(0).toUpperCase() + tag.label.slice(1)}
          </option>
        ))}
      </Select>
      <Select
        className="order-3 col-span-2 sm:order-none sm:col-span-1"
        aria-label="Condition"
        value={rule.op}
        onChange={(event) => onChange({ ...rule, op: event.target.value })}
      >
        {ops.map((op) => (
          <option key={op} value={op}>
            {OP_LABELS[op]}
          </option>
        ))}
      </Select>
      <Input
        className="order-4 col-span-2 sm:order-none sm:col-span-1"
        list={listId}
        aria-label="Value"
        value={rule.value}
        placeholder="Type or pick a value"
        onChange={(event) => onChange({ ...rule, value: event.target.value })}
      />
      <datalist id={listId}>
        {values.data?.slice(0, 200).map((value) => (
          <option key={value} value={value} />
        ))}
      </datalist>
      <Button tone="ghostDanger" className="order-2 sm:order-none" onClick={onRemove} aria-label="Remove rule">
        <Trash2 className="size-4" />
      </Button>
    </div>
  );
}

export function SmartPlaylists() {
  const [rules, setRules] = useState<Rule[]>([newRule()]);
  const [match, setMatch] = useState<"all" | "any">("all");
  const [raw, setRaw] = useState<string | null>(null);
  const [name, setName] = useState("My mix");
  const [limit, setLimit] = useState("100");
  const [sort, setSort] = useState("random");
  const query = raw ?? buildQuery(rules, match);
  const preview = usePreview(query);
  const generate = useGenerate();

  async function save() {
    const structure = await generate.mutateAsync({
      query,
      playlist_name: name,
      limit: Number(limit) || undefined,
      sort,
    });
    download(`${name}.nsp`, JSON.stringify(structure, null, 2), "application/json");
  }

  return (
    <>
      <Card>
        <CardTitle>Rules</CardTitle>
        <p className="mb-4 text-sm text-muted">{SMART_INTRO}</p>
        <div className="mb-3 flex items-center gap-2 text-sm">
          Keep songs that match
          <Select
            className="h-8 w-28"
            aria-label="Match all rules or any rule"
            value={match}
            onChange={(event) => setMatch(event.target.value as "all" | "any")}
          >
            <option value="all">all of</option>
            <option value="any">any of</option>
          </Select>
          these rules:
        </div>
        <div className="flex flex-col gap-2">
          {rules.map((rule) => (
            <RuleRow
              key={rule.id}
              rule={rule}
              onChange={(next) => setRules(rules.map((r) => (r.id === rule.id ? next : r)))}
              onRemove={() => setRules(rules.filter((r) => r.id !== rule.id))}
            />
          ))}
        </div>
        <Button className="mt-3" size="sm" onClick={() => setRules([...rules, newRule()])}>
          <Plus className="size-4" /> Add rule
        </Button>
        <Explain id="playlists.smart-how" title="How rules work">
          {SMART_HOW}
        </Explain>
        <Advanced id="playlists.raw-query" title="Query">
          <textarea
            value={query}
            onChange={(event) => setRaw(event.target.value)}
            rows={3}
            className="w-full rounded-lg border border-line bg-bg p-3 font-mono text-xs outline-none focus:border-accent"
          />
          <div className="mt-2 flex items-center justify-between gap-2 text-xs text-muted">
            <span>{RAW_QUERY}</span>
            {raw !== null && (
              <Button size="sm" tone="ghost" onClick={() => setRaw(null)}>
                Back to the builder
              </Button>
            )}
          </div>
        </Advanced>
      </Card>

      <Card>
        <CardTitle
          aside={
            preview.data && <span className="text-sm text-muted">{formatCount(preview.data.total_count)} songs</span>
          }
        >
          What matches
        </CardTitle>
        {!query && <p className="text-sm text-muted">Add a rule with a value to see matching songs.</p>}
        {preview.isError && <Status kind="error">{preview.error.message}</Status>}
        <ul className="flex flex-col gap-1 text-sm">
          {(preview.data?.sample_tracks as Record<string, string>[] | undefined)?.map((track, index) => (
            <li key={track.file_id ?? index} className="flex items-center gap-1">
              {track.file_id && (
                <PlayButton song={{ fileId: track.file_id, title: track.title || track.path, artist: track.artist }} />
              )}
              <span className="truncate">
                {track.title || track.path} <span className="text-muted">· {track.artist}</span>
              </span>
            </li>
          ))}
        </ul>
      </Card>

      <Card>
        <CardTitle>Save for Navidrome</CardTitle>
        <div className="grid gap-3 sm:grid-cols-3">
          <Label text="Name">
            <Input value={name} onChange={(event) => setName(event.target.value)} />
          </Label>
          <Label text="At most">
            <Input type="number" min={1} value={limit} onChange={(event) => setLimit(event.target.value)} />
          </Label>
          <Label text="Order">
            <Select value={sort} onChange={(event) => setSort(event.target.value)}>
              <option value="random">Shuffled</option>
              <option value="title">Title</option>
              <option value="artist">Artist</option>
              <option value="album">Album</option>
            </Select>
          </Label>
        </div>
        <Button className="mt-4" tone="primary" disabled={!query || !name.trim() || generate.isPending} onClick={save}>
          <Download className="size-4" /> Download playlist file
        </Button>
        {generate.isError && (
          <Status kind="error" className="mt-2">
            {generate.error.message}
          </Status>
        )}
        <Explain id="playlists.nsp" title="Where does this file go?">
          {NSP}
        </Explain>
      </Card>
    </>
  );
}
