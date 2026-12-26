import { Undo2, X } from "lucide-react";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";

import { Button } from "@/ui/Button";
import { Status } from "@/ui/Status";

/** How long a removal, merge, split or move can be undone before the request is sent. */
export const UNDO_WINDOW_MS = 8000;

interface Waiting {
  id: number;
  keys: string[];
  label: string;
  run: () => Promise<unknown>;
  forget: boolean;
}
interface Failed {
  id: number;
  label: string;
  message: string;
}

interface UndoApi {
  /**
   * Hide the row(s) under `keys` now, say `label`, and send the request when the undo window closes. With `forget`,
   * the keys are released once `run` has resolved, so `run` must wait for the lists to be refreshed: a row that
   * comes back later (a rejected song sent back to review) is then shown again.
   */
  schedule: (keys: string | string[], label: string, run: () => Promise<unknown>, forget?: boolean) => void;
  /** True while `key` waits out its window or has been sent: the row is not shown. */
  isGone: (key: string) => boolean;
}

const Context = createContext<UndoApi | null>(null);

/**
 * Curate's one undo rule: a destructive edit (remove, merge, split, move) hides
 * its row at once and shows "Undo" for a few seconds. The request is only sent
 * when that window closes (or when you leave Curate), so undo never needs a
 * reverse request, and no edit asks for a confirmation first.
 */
export function UndoProvider({ children }: { children: ReactNode }) {
  const [waiting, setWaiting] = useState<Waiting[]>([]);
  const [sent, setSent] = useState<Set<string>>(new Set());
  const [failed, setFailed] = useState<Failed[]>([]);
  const timers = useRef(new Map<number, ReturnType<typeof setTimeout>>());
  const queue = useRef(new Map<number, Waiting>());
  const next = useRef(0);

  const send = useCallback((item: Waiting) => {
    const timer = timers.current.get(item.id);
    if (timer) clearTimeout(timer);
    timers.current.delete(item.id);
    if (!queue.current.delete(item.id)) return;
    setWaiting((current) => current.filter((entry) => entry.id !== item.id));
    setSent((current) => new Set([...current, ...item.keys]));
    const release = () =>
      setSent((current) => {
        const copy = new Set(current);
        for (const key of item.keys) copy.delete(key);
        return copy;
      });
    item.run().then(
      () => {
        if (item.forget) release();
      },
      (error: unknown) => {
        release();
        setFailed((current) => [
          ...current,
          { id: item.id, label: item.label, message: error instanceof Error ? error.message : "The request failed." },
        ]);
      },
    );
  }, []);

  const schedule = useCallback(
    (keys: string | string[], label: string, run: () => Promise<unknown>, forget = false) => {
      const item: Waiting = { id: next.current++, keys: [keys].flat(), label, run, forget };
      queue.current.set(item.id, item);
      setWaiting((current) => [...current, item]);
      timers.current.set(
        item.id,
        setTimeout(() => send(item), UNDO_WINDOW_MS),
      );
    },
    [send],
  );

  const undo = (item: Waiting) => {
    const timer = timers.current.get(item.id);
    if (timer) clearTimeout(timer);
    timers.current.delete(item.id);
    queue.current.delete(item.id);
    setWaiting((current) => current.filter((entry) => entry.id !== item.id));
  };

  // Leaving Curate sends what is still waiting; nothing is silently dropped.
  useEffect(() => {
    const pending = queue.current;
    const clocks = timers.current;
    return () => {
      for (const item of [...pending.values()]) {
        const timer = clocks.get(item.id);
        if (timer) clearTimeout(timer);
        pending.delete(item.id);
        void item.run().catch(() => undefined);
      }
    };
  }, []);

  // Closing or reloading the tab inside the window: send what is waiting and let the browser ask first.
  useEffect(() => {
    const flush = (event: BeforeUnloadEvent) => {
      const pending = [...queue.current.values()];
      if (pending.length === 0) return;
      pending.forEach(send);
      event.preventDefault();
    };
    window.addEventListener("beforeunload", flush);
    return () => window.removeEventListener("beforeunload", flush);
  }, [send]);

  const api = useMemo<UndoApi>(
    () => ({
      schedule,
      isGone: (key) => sent.has(key) || waiting.some((item) => item.keys.includes(key)),
    }),
    [schedule, sent, waiting],
  );

  return (
    <Context.Provider value={api}>
      {children}
      <div className="pointer-events-none fixed inset-x-4 bottom-24 z-40 flex flex-col items-center gap-2 md:left-60">
        {waiting.map((item) => (
          <div
            key={item.id}
            role="status"
            className="pointer-events-auto flex max-w-full items-center gap-2 rounded-lg bg-surface py-1 pl-4 pr-1 text-sm shadow-pop"
          >
            <span className="min-w-0 truncate">{item.label}</span>
            <Button size="sm" tone="action" onClick={() => undo(item)}>
              <Undo2 className="size-4" /> Undo
            </Button>
          </div>
        ))}
        {failed.map((item) => (
          <div
            key={item.id}
            className="pointer-events-auto flex max-w-full items-start gap-2 rounded-lg border border-alert bg-surface py-2 pl-4 pr-2 shadow-pop"
          >
            <Status kind="error" next="The row is back in the list.">
              {item.label} failed: {item.message}
            </Status>
            <button
              type="button"
              aria-label="Dismiss"
              className="grid size-6 shrink-0 place-items-center rounded-lg text-muted hover:text-text"
              onClick={() => setFailed((current) => current.filter((entry) => entry.id !== item.id))}
            >
              <X className="size-4" />
            </button>
          </div>
        ))}
      </div>
    </Context.Provider>
  );
}

export function useUndo(): UndoApi {
  const value = useContext(Context);
  if (!value) throw new Error("useUndo needs an UndoProvider");
  return value;
}
