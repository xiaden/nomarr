import { Tabs as RadixTabs } from "radix-ui";
import { useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { useSearchParams } from "react-router";

/** More than this many tabs become a select on a phone. */
const PHONE_MAX_TABS = 4;

/** The one underline that slides to the current tab (transform only: it is a 1 px bar scaled to the tab's width). */
function useIndicator(value: string) {
  const list = useRef<HTMLDivElement>(null);
  const [box, setBox] = useState<{ x: number; width: number } | null>(null);
  useLayoutEffect(() => {
    const measure = () => {
      const active = list.current?.querySelector<HTMLElement>('[role="tab"][data-state="active"]');
      if (active) setBox({ x: active.offsetLeft, width: active.offsetWidth });
    };
    measure();
    if (typeof ResizeObserver === "undefined" || !list.current) return;
    const observer = new ResizeObserver(measure);
    observer.observe(list.current);
    list.current.querySelectorAll('[role="tab"]').forEach((tab) => observer.observe(tab));
    return () => observer.disconnect();
  }, [value]);
  return { list, box };
}

/**
 * Underline tabs. The current tab lives in the URL (`?tab=`), so it survives
 * reload, back and links. On a phone (<640 px) more than four tabs become a select.
 */
export function Tabs({
  tabs,
  defaultValue,
  param = "tab",
}: {
  tabs: { value: string; label: string; content: ReactNode }[];
  defaultValue?: string;
  /** Query parameter name; give nested tab sets different ones. */
  param?: string;
}) {
  const [params, setParams] = useSearchParams();
  const fallback = defaultValue ?? tabs[0]?.value;
  const wanted = params.get(param);
  const value = tabs.some((tab) => tab.value === wanted) ? wanted! : fallback;
  const select = (next: string) => {
    setParams(
      (current) => {
        const copy = new URLSearchParams(current);
        if (next === fallback) copy.delete(param);
        else copy.set(param, next);
        return copy;
      },
      { preventScrollReset: true },
    );
  };
  const collapses = tabs.length > PHONE_MAX_TABS;
  const { list, box } = useIndicator(value);
  return (
    <RadixTabs.Root value={value} onValueChange={select} className="flex min-w-0 flex-col gap-5">
      {collapses && (
        <select
          aria-label="Section"
          value={value}
          onChange={(event) => select(event.target.value)}
          className="h-10 w-full rounded-lg border border-edge bg-bg px-3 text-text sm:hidden"
        >
          {tabs.map((tab) => (
            <option key={tab.value} value={tab.value}>
              {tab.label}
            </option>
          ))}
        </select>
      )}
      <RadixTabs.List
        ref={list}
        className={`${collapses ? "hidden sm:flex" : "flex"} relative gap-1 overflow-x-auto border-b border-line [scrollbar-width:none]`}
      >
        {tabs.map((tab) => (
          <RadixTabs.Trigger
            key={tab.value}
            value={tab.value}
            className="min-h-10 shrink-0 whitespace-nowrap px-3 py-2 text-sm font-medium text-muted transition-colors duration-fast ease-enter hover:text-text focus-visible:-outline-offset-2! data-[state=active]:text-text"
          >
            {tab.label}
          </RadixTabs.Trigger>
        ))}
        {box && (
          <span
            aria-hidden="true"
            data-indicator
            className="pointer-events-none absolute bottom-0 left-0 h-0.5 w-px origin-left bg-accent transition-transform duration-tab ease-enter"
            style={{ transform: `translateX(${box.x}px) scaleX(${box.width})` }}
          />
        )}
      </RadixTabs.List>
      {tabs.map((tab) => (
        <RadixTabs.Content
          key={tab.value}
          value={tab.value}
          tabIndex={-1}
          className="motion-tab flex flex-col gap-5 outline-none"
        >
          {tab.content}
        </RadixTabs.Content>
      ))}
    </RadixTabs.Root>
  );
}
