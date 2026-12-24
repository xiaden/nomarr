import { cn } from "@/lib/cn";

/** The one segmented control: a group of toggle buttons, one pressed. */
export function Segmented<T extends string>({
  value,
  options,
  onChange,
  label,
  labels,
  disabled = [],
  className,
}: {
  value: T;
  options: readonly T[];
  onChange: (value: T) => void;
  /** Accessible name for the group. */
  label: string;
  labels?: Partial<Record<T, string>>;
  disabled?: readonly T[];
  className?: string;
}) {
  return (
    <div role="group" aria-label={label} className={cn("inline-flex gap-1 rounded-lg bg-raised p-1", className)}>
      {options.map((option) => (
        <button
          key={option}
          type="button"
          aria-pressed={value === option}
          disabled={disabled.includes(option)}
          onClick={() => onChange(option)}
          className={cn(
            "min-h-7 pointer-coarse:min-h-9 rounded-md px-3 text-sm transition-colors duration-fast ease-enter motion-safe:active:scale-[0.97] disabled:cursor-not-allowed disabled:opacity-40",
            value === option ? "bg-surface text-text shadow-[0_1px_2px_rgb(0_0_0/0.25)]" : "text-muted hover:text-text",
          )}
        >
          {labels?.[option] ?? option}
        </button>
      ))}
    </div>
  );
}
