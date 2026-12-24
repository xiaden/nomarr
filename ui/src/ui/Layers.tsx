import { ChevronDown, Pin, PinOff, Sparkles, Wrench, X } from "lucide-react";
import { Collapsible } from "radix-ui";
import type { ReactNode } from "react";

import { cn } from "@/lib/cn";
import { usePreferences } from "@/lib/preferences";

/**
 * "How this works" layer. Always available; closed until opened, and stays
 * open (server-side, per account) once you open it.
 */
export function Explain({
  id,
  title = "How this works",
  children,
}: {
  id: string;
  title?: string;
  children: ReactNode;
}) {
  const prefs = usePreferences();
  const open = prefs.isLayerOpen(`explain:${id}`);
  return (
    <Collapsible.Root open={open} onOpenChange={(next) => prefs.setLayerOpen(`explain:${id}`, next)}>
      <Collapsible.Trigger className="group mt-3 inline-flex min-h-8 pointer-coarse:min-h-11 items-center gap-1.5 rounded-lg text-sm text-muted transition-colors duration-fast ease-enter hover:text-text">
        <Sparkles className="size-4 text-accent" />
        {title}
        <ChevronDown className="size-4 transition-transform duration-base ease-enter group-data-[state=open]:rotate-180" />
      </Collapsible.Trigger>
      <Collapsible.Content className="motion-collapse mt-2 rounded-lg bg-raised px-4 py-3 text-sm leading-relaxed text-muted">
        {children}
      </Collapsible.Content>
    </Collapsible.Root>
  );
}

/**
 * Power-tool layer. In Simple it is a collapsed "Advanced" row that owns its
 * container (callers never wrap it in a Card, so there is no empty box).
 * Opening it by hand is remembered per account and keeps it open in either
 * mode. In Expert it is always open; "Show in Simple" keeps it open in Simple too.
 */
export function Advanced({ id, title = "Advanced", children }: { id: string; title?: string; children: ReactNode }) {
  const prefs = usePreferences();
  const layer = `advanced:${id}`;
  const remembered = prefs.isLayerOpen(layer);
  const label = title === "Advanced" ? "Advanced" : `Advanced · ${title}`;
  const frame = "mt-4 rounded-lg border border-dashed border-edge";
  if (prefs.mode === "expert") {
    return (
      <div className={cn(frame, "p-4")}>
        <div className="mb-3 flex items-center justify-between gap-2 text-sm text-muted">
          <span className="inline-flex items-center gap-1.5">
            <Wrench className="size-4" />
            {title}
          </span>
          <button
            type="button"
            aria-pressed={remembered}
            className="inline-flex min-h-8 items-center gap-1 rounded-lg px-2 pointer-coarse:min-h-11 hover:bg-raised hover:text-text"
            onClick={() => prefs.setLayerOpen(layer, !remembered)}
            title={remembered ? "This section is open in Simple mode too" : "Keep this section open in Simple mode"}
          >
            {remembered ? <PinOff className="size-4" /> : <Pin className="size-4" />}
            {remembered ? "Shown in Simple" : "Show in Simple"}
          </button>
        </div>
        {children}
      </div>
    );
  }
  return (
    <Collapsible.Root open={remembered} onOpenChange={(next) => prefs.setLayerOpen(layer, next)} className={frame}>
      <Collapsible.Trigger className="group flex min-h-10 w-full pointer-coarse:min-h-11 items-center gap-2 px-4 text-left text-sm text-muted hover:text-text">
        <Wrench className="size-4" />
        {label}
        <ChevronDown className="ml-auto size-4 transition-transform duration-base ease-enter group-data-[state=open]:rotate-180" />
      </Collapsible.Trigger>
      <Collapsible.Content className="motion-collapse px-4 pb-4 pt-1">{children}</Collapsible.Content>
    </Collapsible.Root>
  );
}

/** One-time introduction shown the first time `when` becomes true. */
export function Intro({
  id,
  when,
  title,
  children,
}: {
  id: string;
  when: boolean;
  title: string;
  children: ReactNode;
}) {
  const prefs = usePreferences();
  if (!when || prefs.hasSeen(id)) return null;
  return (
    <aside className={cn("relative rounded-card bg-accent/10 p-5 pr-12")}>
      <button
        type="button"
        aria-label="Dismiss"
        className="absolute right-2 top-2 grid size-8 place-items-center pointer-coarse:size-11 rounded-lg text-muted hover:text-text"
        onClick={() => prefs.markSeen(id)}
      >
        <X className="size-4" />
      </button>
      <h3 className="mb-1 font-semibold text-accent">{title}</h3>
      <div className="text-sm leading-relaxed text-text/90">{children}</div>
    </aside>
  );
}
