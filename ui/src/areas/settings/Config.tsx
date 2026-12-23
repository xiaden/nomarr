import { useState } from "react";

import { SETTING_GROUPS, type SettingField, type SettingGroup } from "@/copy/settings";
import { useConfig, useSetConfig } from "@/lib/config";
import { Button } from "@/ui/Button";
import { Card, CardTitle } from "@/ui/Card";
import { Input } from "@/ui/Field";
import { Advanced } from "@/ui/Layers";
import { Status } from "@/ui/Status";
import { Checkbox } from "@/ui/Checkbox";
import { LidarrStatus } from "./LidarrStatus";

function FieldRow({
  field,
  value,
  draft,
  onDraft,
}: {
  field: SettingField;
  value: unknown;
  draft?: string;
  onDraft: (value: string) => void;
}) {
  const id = `setting-${field.key}`;
  if (field.kind === "boolean") {
    const checked = draft !== undefined ? draft === "true" : value === true;
    return (
      <Checkbox
        id={id}
        label={field.label}
        hint={field.help}
        checked={checked}
        onChange={(event) => onDraft(String(event.target.checked))}
      />
    );
  }
  const shown = draft ?? (field.kind === "secret" || value == null ? "" : String(value));
  return (
    <div className="grid gap-1 py-2 sm:grid-cols-[16rem_1fr] sm:gap-4">
      <label htmlFor={id} className="pt-2">
        {field.label}
      </label>
      <div>
        <Input
          id={id}
          type={field.kind === "secret" ? "password" : field.kind === "number" ? "number" : "text"}
          placeholder={field.kind === "secret" ? "Hidden — type a new one to replace it" : field.placeholder}
          value={shown}
          onChange={(event) => onDraft(event.target.value)}
        />
        <p className="mt-1 text-sm text-muted">{field.help}</p>
      </div>
    </div>
  );
}

type Drafts = Record<string, string>;

function Group({
  group,
  draft,
  onDraft,
}: {
  group: SettingGroup;
  draft: Drafts;
  onDraft: (key: string, value: string) => void;
}) {
  const config = useConfig();
  const body = (
    <>
      {group.intro && <p className="mb-2 text-sm text-muted">{group.intro}</p>}
      {config.isPending && <Status kind="loading">Loading settings…</Status>}
      {config.isError && <Status kind="error">{config.error.message}</Status>}
      <div className="divide-y divide-line">
        {group.fields.map((field) => (
          <FieldRow
            key={field.key}
            field={field}
            value={config.data?.[field.key]}
            draft={draft[field.key]}
            onDraft={(value) => onDraft(field.key, value)}
          />
        ))}
      </div>
      {group.id === "lidarr" && <LidarrStatus />}
    </>
  );

  // Advanced owns its own container, so it is never wrapped in a Card (that left empty boxes in Simple).
  if (group.advanced) {
    return (
      <Advanced id={`settings.${group.id}`} title={group.title}>
        {body}
      </Advanced>
    );
  }
  return (
    <Card>
      <CardTitle>{group.title}</CardTitle>
      {body}
    </Card>
  );
}

/** Every settings group, with one Save for all edits so the page never has two primary buttons. */
export function ConfigGroups() {
  const save = useSetConfig();
  const [draft, setDraft] = useState<Drafts>({});
  const [saved, setSaved] = useState(false);
  const dirty = Object.keys(draft).length;

  async function saveAll() {
    setSaved(false);
    try {
      for (const [key, value] of Object.entries(draft)) {
        await save.mutateAsync({ key, value });
        // Drop each saved key at once, so a later failure keeps only what is still unsaved.
        setDraft((current) => Object.fromEntries(Object.entries(current).filter(([k]) => k !== key)));
      }
      setSaved(true);
    } catch {
      // The error shows in the save bar (save.isError); unsaved edits are kept so nothing typed is lost.
    }
  }
  const edit = (key: string, value: string) => {
    setSaved(false);
    setDraft((current) => ({ ...current, [key]: value }));
  };

  return (
    <>
      {SETTING_GROUPS.map((group) => (
        <Group key={group.id} group={group} draft={draft} onDraft={edit} />
      ))}
      {(dirty > 0 || save.isError) && (
        <div className="sticky bottom-0 z-10 flex flex-wrap items-center gap-2 border-t border-line bg-surface px-4 py-3">
          {dirty > 0 && (
            <>
              <Button tone="primary" size="sm" disabled={save.isPending} onClick={saveAll}>
                {save.isPending ? "Saving…" : dirty === 1 ? "Save 1 change" : `Save ${dirty} changes`}
              </Button>
              <Button tone="ghost" size="sm" disabled={save.isPending} onClick={() => setDraft({})}>
                Discard
              </Button>
            </>
          )}
          {save.isError && <Status kind="error">{save.error.message}</Status>}
        </div>
      )}
      {saved && dirty === 0 && <Status kind="done">Saved.</Status>}
    </>
  );
}
