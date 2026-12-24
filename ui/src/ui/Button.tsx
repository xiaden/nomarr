import { cva, type VariantProps } from "class-variance-authority";
import type { ButtonHTMLAttributes, ReactNode } from "react";

import { cn } from "@/lib/cn";

/**
 * Tones carry the accent budget (docs/dev/ui-design.md, Visual rules):
 * - primary: solid accent, one per view.
 * - action: accent outline, for a real action that isn't the view's main one.
 * - quiet: neutral, the default.
 * - ghost: borderless, for secondary and icon-only buttons.
 * - danger: tinted red, for confirming something destructive.
 * - ghostDanger: a ghost that turns red on hover or focus, for per-row removal.
 * Focus rings come from the global :focus-visible rule (offset, so they show on filled buttons too).
 */
const button = cva(
  "inline-flex items-center justify-center gap-2 rounded-lg text-sm font-medium " +
    "transition-[color,background-color,border-color,scale] duration-fast ease-enter " +
    "motion-safe:active:scale-[0.97] disabled:pointer-events-none disabled:opacity-50",
  {
    variants: {
      tone: {
        primary: "bg-accent text-accent-ink hover:bg-accent-hover",
        action: "border border-accent text-accent hover:bg-accent/10",
        quiet: "bg-raised text-text hover:bg-hover",
        ghost: "text-muted hover:bg-raised hover:text-text",
        danger: "bg-alert/10 text-alert hover:bg-alert/20",
        ghostDanger: "text-muted hover:bg-alert/10 hover:text-alert focus-visible:bg-alert/10 focus-visible:text-alert",
      },
      size: { sm: "h-8 px-3 pointer-coarse:h-11", md: "h-10 px-4 pointer-coarse:h-11" },
    },
    defaultVariants: { tone: "quiet", size: "md" },
  },
);

export type ButtonTone = NonNullable<VariantProps<typeof button>["tone"]>;
export type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & VariantProps<typeof button>;

/** A button. Defaults to type="button" so it never submits a form by accident. */
export function Button({ className, tone, size, type = "button", ...props }: ButtonProps) {
  return <button type={type} className={cn(button({ tone, size }), className)} {...props} />;
}

/** An icon-only button. The accessible name is required, so it can't be forgotten. */
export function IconButton({
  label,
  tone = "ghost",
  className,
  children,
  type = "button",
  ...props
}: Omit<ButtonHTMLAttributes<HTMLButtonElement>, "aria-label" | "children"> & {
  label: string;
  tone?: ButtonTone;
  children: ReactNode;
}) {
  return (
    <button
      type={type}
      aria-label={label}
      title={label}
      className={cn(button({ tone }), "size-8 shrink-0 px-0 pointer-coarse:size-11", className)}
      {...props}
    >
      {children}
    </button>
  );
}
