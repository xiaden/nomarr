import { ArrowLeft, ArrowRight, Play } from "lucide-react";
import { useState } from "react";

import { STAGE_EXPLAINERS, WATCH_EXPLAINER, WRITE_MODES, alreadyAdded } from "@/copy/pipeline";
import { cn } from "@/lib/cn";
import { useLibraries, useLibraryActions, type Library } from "@/lib/libraries";
import { Button } from "@/ui/Button";
import { Advanced, Explain } from "@/ui/Layers";
import { FolderPicker } from "@/ui/FolderPicker";
import { Status } from "@/ui/Status";
import { Segmented } from "@/ui/Segmented";
import { Checkbox } from "@/ui/Checkbox";
import { Input, Label } from "@/ui/Field";

type WriteMode = (typeof WRITE_MODES)[number]["value"];
type WatchMode = "poll" | "event" | "off";

/** Add a library and start analysing it: the happy path in three questions. */
export function Setup({ onDone }: { onDone?: () => void }) {
  const actions = useLibraryActions();
  const libraries = useLibraries();
  const [step, setStep] = useState(0);
  const [folder, setFolder] = useState("");
  const [name, setName] = useState("");
  const [writeMode, setWriteMode] = useState<WriteMode>("minimal");
  const [watch, setWatch] = useState<WatchMode>("poll");
  const [error, setError] = useState<string | null>(null);
  // Kept so a retry after a failed first scan scans this library instead of adding it a second time.
  const [created, setCreated] = useState<Library>();
  const defaultName = folder ? folder.split("/").pop()! : "Music";

  async function start() {
    setError(null);
    try {
      const library =
        created ??
        (await actions.create.mutateAsync({
          name: name.trim() || defaultName,
          root_path: folder,
          file_write_mode: writeMode,
          library_auto_write: writeMode !== "none",
          watch_mode: watch,
          is_enabled: true,
        }));
      setCreated(library);
      await actions.scan.mutateAsync({ library, full: true });
      onDone?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not add the library");
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <ol className="flex gap-2 text-xs text-muted">
        {["Your music", "Your files", "Keep watching"].map((label, index) => (
          <li
            key={label}
            className={cn("rounded-full px-2.5 py-1", index === step ? "bg-accent text-accent-ink" : "bg-raised")}
          >
            {index + 1}. {label}
          </li>
        ))}
      </ol>

      {step === 0 && (
        <div className="flex flex-col gap-3">
          <p>Which folder holds the music you want Nomarr to analyse?</p>
          {libraries.data && libraries.data.length > 0 && (
            <p className="text-sm text-muted">{alreadyAdded(libraries.data)}</p>
          )}
          <FolderPicker value={folder} onChange={setFolder} />
          <Label text="Call it">
            <Input value={name} placeholder={defaultName} onChange={(event) => setName(event.target.value)} />
          </Label>
        </div>
      )}

      {step === 1 && (
        <div className="flex flex-col gap-3">
          <p>When Nomarr finishes analysing, may it write the results into your music files?</p>
          {WRITE_MODES.map((mode) => (
            <label
              key={mode.value}
              className={cn(
                "flex cursor-pointer gap-3 rounded-lg border p-3",
                writeMode === mode.value ? "border-accent bg-accent/10" : "border-transparent bg-raised hover:bg-hover",
              )}
            >
              <input
                type="radio"
                name="write-mode"
                className="mt-1 size-5 accent-[var(--accent)]"
                checked={writeMode === mode.value}
                onChange={() => setWriteMode(mode.value)}
              />
              <span>
                <span className="block font-medium">{mode.label}</span>
                <span className="text-sm text-muted">{mode.hint}</span>
              </span>
            </label>
          ))}
          <Explain id="setup.write">{STAGE_EXPLAINERS.write}</Explain>
        </div>
      )}

      {step === 2 && (
        <div className="flex flex-col gap-3">
          <Checkbox
            label="Keep watching this folder and pick up new music on its own"
            checked={watch !== "off"}
            onChange={(event) => setWatch(event.target.checked ? "poll" : "off")}
          />
          <Explain id="setup.watch">{WATCH_EXPLAINER}</Explain>
          <Advanced id="setup.watch-mode" title="How to watch">
            <Segmented
              label="How to watch"
              value={watch}
              options={["poll", "event", "off"] as const}
              labels={{ poll: "Poll", event: "Event", off: "Off" }}
              onChange={setWatch}
            />
          </Advanced>
        </div>
      )}

      {error && <Status kind="error">{error}</Status>}
      <div className="flex justify-between">
        <Button tone="ghost" onClick={() => setStep(step - 1)} disabled={step === 0}>
          <ArrowLeft className="size-4" /> Back
        </Button>
        {step < 2 ? (
          <Button tone="primary" onClick={() => setStep(step + 1)}>
            Next <ArrowRight className="size-4" />
          </Button>
        ) : (
          <Button tone="primary" onClick={start} disabled={actions.create.isPending || actions.scan.isPending}>
            <Play className="size-4" /> Start
          </Button>
        )}
      </div>
    </div>
  );
}
