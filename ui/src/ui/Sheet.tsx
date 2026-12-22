import { X } from "lucide-react";
import { Dialog } from "radix-ui";
import type { ReactNode } from "react";

import { cn } from "@/lib/cn";

/** The one overlay backdrop, shared with the confirm dialog. */
export const OVERLAY_CLASS = "motion-overlay fixed inset-0 z-40 bg-scrim";

const SIDES = {
  center:
    "motion-pop left-1/2 top-1/2 max-h-[90vh] w-[min(94vw,36rem)] -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-card shadow-panel",
  // A side panel on desktop; a bottom sheet below 640 px.
  right:
    "motion-slide-right inset-y-0 right-0 w-[min(100vw,30rem)] overflow-y-auto rounded-l-panel shadow-panel " +
    "max-sm:inset-x-0 max-sm:top-auto max-sm:max-h-[88dvh] max-sm:w-full max-sm:rounded-l-none max-sm:rounded-t-panel",
  left: "motion-slide-left inset-y-0 left-0 w-64",
} as const;

/**
 * The one dialog / drawer shell: overlay, panel, title, close button.
 * `title` is the accessible name (visually hidden with `hideTitle`).
 */
export function Sheet({
  open,
  onOpenChange,
  title,
  titleAdornment,
  description,
  hideTitle,
  side = "center",
  trigger,
  children,
}: {
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
  title: ReactNode;
  titleAdornment?: ReactNode;
  description?: ReactNode;
  hideTitle?: boolean;
  side?: keyof typeof SIDES;
  /** A trigger element (rendered with asChild). */
  trigger?: ReactNode;
  children: ReactNode;
}) {
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      {trigger && <Dialog.Trigger asChild>{trigger}</Dialog.Trigger>}
      <Dialog.Portal>
        <Dialog.Overlay className={OVERLAY_CLASS} />
        <Dialog.Content className={cn("fixed z-50 bg-surface p-6", SIDES[side])}>
          <div className={cn("flex items-start justify-between gap-3", hideTitle && "sr-only")}>
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                {titleAdornment}
                <Dialog.Title className="text-lg font-semibold">{title}</Dialog.Title>
              </div>
              {description ? (
                <Dialog.Description className="text-muted">{description}</Dialog.Description>
              ) : (
                <Dialog.Description className="sr-only">{title}</Dialog.Description>
              )}
            </div>
          </div>
          <Dialog.Close
            aria-label="Close"
            className="absolute right-3 top-3 grid size-8 place-items-center rounded-lg text-muted transition-colors duration-fast ease-enter hover:bg-raised hover:text-text"
          >
            <X className="size-5" />
          </Dialog.Close>
          <div className={hideTitle ? "" : "mt-4"}>{children}</div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
