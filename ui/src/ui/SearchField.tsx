import { Search } from "lucide-react";
import type { ComponentType, InputHTMLAttributes } from "react";

import { cn } from "@/lib/cn";

/** The one search box: an icon, an input with a real accessible name, a visible edge. */
export function SearchField({
  label,
  icon: Icon = Search,
  className,
  ...props
}: Omit<InputHTMLAttributes<HTMLInputElement>, "aria-label" | "type"> & {
  /** Accessible name; the placeholder is not a label. */
  label: string;
  icon?: ComponentType<{ className?: string }>;
}) {
  return (
    <label
      className={cn(
        "flex items-center gap-2 rounded-lg border border-edge bg-bg px-3 focus-within:border-accent focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-accent",
        className,
      )}
    >
      <Icon className="size-4 shrink-0 text-faint" />
      {/* The box around it shows the focus, so the input does not draw a second ring. */}
      <input aria-label={label} className="h-10 w-full bg-transparent outline-none!" {...props} />
    </label>
  );
}
