import { Check, LoaderCircle } from "lucide-react";
import type { ReactNode } from "react";

import { cn } from "@/lib/cn";

export type StatusKind = "loading" | "empty" | "error" | "done";

/**
 * Waiting and failure are always visible: one component for loading, empty,
 * error and done. Errors use the alert tone and say what to do next.
 * Announced to screen readers (role=status / alert).
 */
export function Status({
  kind,
  children,
  next,
  className,
}: {
  kind: StatusKind;
  children: ReactNode;
  /** For errors: what the person can do about it. */
  next?: ReactNode;
  className?: string;
}) {
  if (kind === "error") {
    return (
      <div role="alert" className={cn("text-sm", className)}>
        <p className="text-alert">{children}</p>
        <p className="text-muted">{next ?? "Try again in a moment."}</p>
      </div>
    );
  }
  return (
    <p
      role="status"
      aria-live="polite"
      className={cn(
        "flex items-center gap-2 text-sm",
        kind === "done" ? "text-calm" : "text-muted",
        kind === "empty" && "py-1",
        className,
      )}
    >
      {kind === "loading" && <LoaderCircle className="size-4 shrink-0 animate-spin motion-reduce:animate-none" />}
      {kind === "done" && <Check className="size-4 shrink-0" />}
      {children}
    </p>
  );
}
