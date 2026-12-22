import type { InputHTMLAttributes, ReactNode } from "react";

import { cn } from "@/lib/cn";

/**
 * The one checkbox. The label is required (it is the accessible name); with
 * `hideLabel` it is read by screen readers but not shown, for list rows.
 * The hit area is the whole label row, at least 32 px tall.
 */
export function Checkbox({
  label,
  hint,
  hideLabel,
  className,
  ...props
}: Omit<InputHTMLAttributes<HTMLInputElement>, "type" | "aria-label"> & {
  label: string;
  hint?: ReactNode;
  hideLabel?: boolean;
}) {
  return (
    <label className={cn("flex min-h-8 cursor-pointer items-start gap-3 py-1", className)}>
      <input type="checkbox" className="mt-0.5 size-5 shrink-0 cursor-pointer accent-[var(--accent)]" {...props} />
      {hideLabel ? (
        <span className="sr-only">{label}</span>
      ) : (
        <span>
          <span className="block">{label}</span>
          {hint && <span className="block text-sm text-muted">{hint}</span>}
        </span>
      )}
    </label>
  );
}
