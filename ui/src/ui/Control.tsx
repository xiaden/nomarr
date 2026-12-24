import type { ReactNode } from "react";

import { cn } from "@/lib/cn";

/**
 * One row of a settings-like list: what the control is called, one line of help, and the control itself.
 * On a phone the control wraps under the words. `data-control` lets Settings search scroll to the row.
 */
export function Control({
  id,
  title,
  help,
  children,
  className,
}: {
  id: string;
  title: ReactNode;
  help?: ReactNode;
  children?: ReactNode;
  className?: string;
}) {
  return (
    <div
      data-control={id}
      className={cn(
        "flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-t border-line py-3 first:border-t-0 data-[hit=true]:rounded-lg data-[hit=true]:bg-raised data-[hit=true]:px-3",
        className,
      )}
    >
      <div className="min-w-0 flex-1 basis-56">
        <p className="font-medium">{title}</p>
        {help && <p className="text-sm text-muted">{help}</p>}
      </div>
      {children && <div className="flex flex-wrap items-center gap-2">{children}</div>}
    </div>
  );
}

/** The small name above a library's controls when several libraries share a list. */
export function ControlGroupTitle({ name, detail }: { name: string; detail?: string }) {
  return (
    <p className="pt-4 text-sm text-muted first:pt-0">
      <b className="font-semibold text-text">{name}</b>
      {detail && <span className="ml-2">{detail}</span>}
    </p>
  );
}
