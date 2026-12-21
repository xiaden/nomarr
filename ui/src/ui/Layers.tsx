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
      <Collapsible.Trigger className="group mt-3 inline-flex items-center gap-1.5 text-sm text-accent hover:underline">
        <Sparkles className="size-4" />
        {title}
        <ChevronDown className="size-4 transition-transform group-data-[state=open]:rotate-180" />
      </Collapsible.Trigger>
      <Collapsible.Content className="mt-2 rounded-lg border-l-2 border-accent/60 bg-raised/60 px-4 py-3 text-sm leading-relaxed text-muted">
        {children}
      </Collapsible.Content>
    </Collapsible.Root>
  );
}

/**
 * Power-tool layer. Shown in Expert mode; hidden in Simple unless pinned,
 * so a tool you opened on purpose stays where you left it.
 */
export function Advanced({ id, title = "Advanced", children }: { id: string; title?: string; children: ReactNode }) {
  const prefs = usePreferences();
  const pinned = prefs.isLayerOpen(`advanced:${id}`);
  if (prefs.mode === "simple" && !pinned) return null;
  return (
    <div className="mt-4 rounded-lg border border-dashed border-line p-4">
      <div className="mb-3 flex items-center justify-between text-xs uppercase tracking-wide text-faint">
        <span className="inline-flex items-center gap-1.5">
          <Wrench className="size-3.5" />
          {title}
        </span>
        <button
          type="button"
          className="inline-flex items-center gap-1 normal-case tracking-normal hover:text-text"
          onClick={() => prefs.setLayerOpen(`advanced:${id}`, !pinned)}
          title={pinned ? "Stop showing in Simple mode" : "Keep showing in Simple mode"}
        >
          {pinned ? <PinOff className="size-3.5" /> : <Pin className="size-3.5" />}
          {pinned ? "Unpin" : "Pin"}
        </button>
      </div>
      {children}
    </div>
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
    <aside className={cn("relative rounded-card border border-accent/40 bg-accent/10 p-5 pr-12")}>
      <button
        type="button"
        aria-label="Dismiss"
        className="absolute right-3 top-3 rounded p-1 text-muted hover:text-text"
        onClick={() => prefs.markSeen(id)}
      >
        <X className="size-4" />
      </button>
      <h3 className="mb-1 font-semibold text-accent">{title}</h3>
      <div className="text-sm leading-relaxed text-text/90">{children}</div>
    </aside>
  );
}
