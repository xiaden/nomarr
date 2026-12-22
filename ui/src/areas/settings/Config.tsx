import { useState } from "react";

import { SETTING_GROUPS, type SettingField, type SettingGroup } from "@/copy/settings";
import { useConfig, useSetConfig } from "@/lib/config";
import { Button } from "@/ui/Button";
import { Card, CardTitle } from "@/ui/Card";
import { Input } from "@/ui/Field";
import { Advanced } from "@/ui/Layers";
import { Status } from "@/ui/Status";
import { Checkbox } from "@/ui/Checkbox";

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

function Group({ group }: { group: SettingGroup }) {
  const config = useConfig();
  const save = useSetConfig();
  const [draft, setDraft] = useState<Record<string, string>>({});
  const [saved, setSaved] = useState(false);
  const dirty = Object.keys(draft).length > 0;

  async function saveAll() {
    setSaved(false);
    try {
      for (const [key, value] of Object.entries(draft)) await save.mutateAsync({ key, value });
      setDraft({});
      setSaved(true);
    } catch {
      // The error shows under the buttons (save.isError); the draft is kept so nothing typed is lost.
    }
  }
  const edit = (key: string, value: string) => {
    setSaved(false);
    setDraft({ ...draft, [key]: value });
  };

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
            onDraft={(value) => edit(field.key, value)}
          />
        ))}
      </div>
      {dirty && (
        <div className="mt-3 flex items-center gap-2">
          <Button tone="primary" size="sm" disabled={save.isPending} onClick={saveAll}>
            {save.isPending ? "Saving…" : "Save"}
          </Button>
          <Button tone="ghost" size="sm" disabled={save.isPending} onClick={() => setDraft({})}>
            Discard
          </Button>
        </div>
      )}
      {saved && !dirty && (
        <Status kind="done" className="mt-3">
          Saved.
        </Status>
      )}
      {save.isError && (
        <Status kind="error" className="mt-2">
          {save.error.message}
        </Status>
      )}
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

export function ConfigGroups() {
  return (
    <>
      {SETTING_GROUPS.map((group) => (
        <Group key={group.id} group={group} />
      ))}
    </>
  );
}
