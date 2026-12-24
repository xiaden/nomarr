import { AlertDialog } from "radix-ui";

import { WRITE_MODE_CONFIRM, WRITE_MODE_LABELS } from "@/copy/pipeline";
import { Button } from "@/ui/Button";
import { OVERLAY_CLASS } from "@/ui/Sheet";

type WriteMode = keyof typeof WRITE_MODE_CONFIRM;

/**
 * Asks before the write mode changes: it decides what goes into every file in the library.
 * Controlled (open while `mode` is set), because the choice comes from a segmented control, not a button.
 * Local to Pipeline: the shared Confirm is trigger-based only.
 */
export function WriteModeConfirm({
  mode,
  library,
  onConfirm,
  onCancel,
}: {
  mode: WriteMode | undefined;
  library: string;
  onConfirm: (mode: WriteMode) => void;
  onCancel: () => void;
}) {
  return (
    <AlertDialog.Root open={mode !== undefined} onOpenChange={(open) => !open && onCancel()}>
      <AlertDialog.Portal>
        <AlertDialog.Overlay className={OVERLAY_CLASS} />
        <AlertDialog.Content className="motion-pop fixed left-1/2 top-1/2 z-50 w-[min(92vw,28rem)] -translate-x-1/2 -translate-y-1/2 rounded-card bg-surface p-6 shadow-panel">
          <AlertDialog.Title className="text-lg font-semibold">
            {mode ? `Change ${library} to "${WRITE_MODE_LABELS[mode]}"?` : ""}
          </AlertDialog.Title>
          <AlertDialog.Description asChild>
            <div className="mt-2 text-sm text-muted">{mode ? WRITE_MODE_CONFIRM[mode] : null}</div>
          </AlertDialog.Description>
          <div className="mt-6 flex justify-end gap-2">
            <AlertDialog.Cancel asChild>
              <Button tone="ghost">Keep current mode</Button>
            </AlertDialog.Cancel>
            <AlertDialog.Action asChild>
              <Button tone="action" onClick={() => mode && onConfirm(mode)}>
                Change mode
              </Button>
            </AlertDialog.Action>
          </div>
        </AlertDialog.Content>
      </AlertDialog.Portal>
    </AlertDialog.Root>
  );
}
