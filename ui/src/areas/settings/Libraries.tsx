import { Plus } from "lucide-react";
import { useState } from "react";

import {
  AutoWriteControl,
  FullRescanControl,
  RepairTagsControl,
  ScanControl,
  WatchControl,
  WriteModeControl,
} from "@/areas/home/controls";
import { Setup } from "@/areas/home/Setup";
import { LIBRARY_COPY, LIBRARY_FOLD, SAME_AS_HOME } from "@/copy/settings";
import { formatCount } from "@/lib/format";
import { type Library, useLibraries, useLibraryActions } from "@/lib/libraries";
import { Button } from "@/ui/Button";
import { Card, CardTitle } from "@/ui/Card";
import { ConfirmButton } from "@/ui/Confirm";
import { Control } from "@/ui/Control";
import { Input } from "@/ui/Field";
import { Advanced } from "@/ui/Layers";
import { Sheet } from "@/ui/Sheet";
import { Status } from "@/ui/Status";

function RenameControl({ library }: { library: Library }) {
  const actions = useLibraryActions();
  const [name, setName] = useState(library.name);
  return (
    <Control id="rename" title={LIBRARY_COPY.rename.title} help={LIBRARY_COPY.rename.help}>
      <Input
        aria-label={`Name of ${library.name}`}
        value={name}
        className="h-11 w-48"
        onChange={(event) => setName(event.target.value)}
      />
      <Button
        className="min-h-11"
        disabled={!name.trim() || name.trim() === library.name || actions.update.isPending}
        onClick={() => actions.update.mutate({ library, changes: { name: name.trim() } })}
      >
        Rename
      </Button>
      {actions.update.error && (
        <Status kind="error" className="w-full">
          {actions.update.error.message}
        </Status>
      )}
    </Control>
  );
}

function RemoveControl({ library }: { library: Library }) {
  const actions = useLibraryActions();
  return (
    <Control id="remove" title={LIBRARY_COPY.remove.title} help={LIBRARY_COPY.remove.help}>
      <ConfirmButton
        title={LIBRARY_COPY.remove.confirmTitle(library.name)}
        body={LIBRARY_COPY.remove.confirmBody}
        confirmLabel="Remove library"
        onConfirm={() => actions.remove.mutate(library)}
      >
        Remove…
      </ConfirmButton>
      {actions.remove.error && (
        <Status kind="error" className="w-full">
          {actions.remove.error.message}
        </Status>
      )}
    </Control>
  );
}

/** Each library with all of its controls. The ones Home shows are the same components, not copies. */
export function LibrariesSection() {
  const libraries = useLibraries();
  const [adding, setAdding] = useState(false);
  return (
    <>
      <p className="text-sm text-muted">{SAME_AS_HOME}</p>
      {libraries.isError && <Status kind="error">{libraries.error.message}</Status>}
      {libraries.data?.map((library) => (
        <Card key={library.library_uuid}>
          <CardTitle>{library.name}</CardTitle>
          <p className="-mt-2 mb-2 text-sm text-muted">
            {library.root_path}, {formatCount(library.file_count)} songs
          </p>
          <WriteModeControl library={library} />
          <AutoWriteControl library={library} />
          <WatchControl library={library} />
          <ScanControl library={library} />
          <Advanced id={LIBRARY_FOLD} title="More controls">
            <FullRescanControl library={library} />
            <RepairTagsControl library={library} />
            <RenameControl library={library} />
            <RemoveControl library={library} />
          </Advanced>
        </Card>
      ))}
      <Card>
        <Control id="add" title={LIBRARY_COPY.add.title} help={LIBRARY_COPY.add.help}>
          <Sheet
            open={adding}
            onOpenChange={setAdding}
            title="Add a library"
            trigger={
              <Button tone="primary" className="min-h-11">
                <Plus className="size-4" /> Add library
              </Button>
            }
          >
            <Setup onDone={() => setAdding(false)} />
          </Sheet>
        </Control>
      </Card>
    </>
  );
}
