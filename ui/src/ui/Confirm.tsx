import { AlertDialog } from "radix-ui";
import type { ReactNode } from "react";

import { Button, IconButton, type ButtonTone } from "./Button";
import { OVERLAY_CLASS } from "./Sheet";

/** A button that asks before doing something hard to undo. */
export function ConfirmButton({
  title,
  body,
  confirmLabel,
  onConfirm,
  children,
  tone = "danger",
  disabled,
  label,
  size = "sm",
}: {
  title: string;
  body: ReactNode;
  confirmLabel: string;
  onConfirm: () => void;
  children: ReactNode;
  tone?: "danger" | "quiet" | "ghostDanger";
  disabled?: boolean;
  /** Makes the trigger an icon-only button with this accessible name (children are the icon). */
  label?: string;
  /** "md" when it stands beside plain buttons of the default size. */
  size?: "sm" | "md";
}) {
  return (
    <AlertDialog.Root>
      <AlertDialog.Trigger asChild>
        {label ? (
          <IconButton label={label} tone={tone as ButtonTone} disabled={disabled}>
            {children}
          </IconButton>
        ) : (
          <Button tone={tone} size={size} disabled={disabled}>
            {children}
          </Button>
        )}
      </AlertDialog.Trigger>
      <AlertDialog.Portal>
        <AlertDialog.Overlay className={OVERLAY_CLASS} />
        <AlertDialog.Content className="motion-pop fixed left-1/2 top-1/2 z-50 w-[min(92vw,28rem)] -translate-x-1/2 -translate-y-1/2 rounded-card bg-surface p-6 shadow-panel">
          <AlertDialog.Title className="text-lg font-semibold">{title}</AlertDialog.Title>
          <AlertDialog.Description asChild>
            <div className="mt-2 text-sm text-muted">{body}</div>
          </AlertDialog.Description>
          <div className="mt-6 flex justify-end gap-2">
            <AlertDialog.Cancel asChild>
              <Button tone="ghost">Cancel</Button>
            </AlertDialog.Cancel>
            <AlertDialog.Action asChild>
              <Button tone={tone === "quiet" ? "primary" : "danger"} onClick={onConfirm}>
                {confirmLabel}
              </Button>
            </AlertDialog.Action>
          </div>
        </AlertDialog.Content>
      </AlertDialog.Portal>
    </AlertDialog.Root>
  );
}
