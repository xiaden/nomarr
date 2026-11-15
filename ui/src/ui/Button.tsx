import { cva, type VariantProps } from "class-variance-authority";
import type { ButtonHTMLAttributes } from "react";

import { cn } from "@/lib/cn";

const button = cva(
  "inline-flex items-center justify-center gap-2 rounded-lg text-sm font-medium transition-colors " +
    "disabled:pointer-events-none disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-accent",
  {
    variants: {
      tone: {
        primary: "bg-accent text-accent-ink hover:brightness-110",
        quiet: "bg-raised text-text hover:bg-line",
        ghost: "text-muted hover:text-text hover:bg-raised",
        danger: "bg-alert/15 text-alert hover:bg-alert/25",
      },
      size: { sm: "h-8 px-3", md: "h-10 px-4" },
    },
    defaultVariants: { tone: "quiet", size: "md" },
  },
);

export type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & VariantProps<typeof button>;

export function Button({ className, tone, size, ...props }: ButtonProps) {
  return <button className={cn(button({ tone, size }), className)} {...props} />;
}
