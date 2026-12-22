import { Menu, Moon, Settings as SettingsIcon, Sun } from "lucide-react";
import { Suspense, useState } from "react";
import { NavLink, Outlet } from "react-router";

import { AREAS } from "@/copy/areas";
import { cn } from "@/lib/cn";
import { usePlayer } from "@/lib/player";
import { useLibraries } from "@/lib/libraries";
import { usePreferences } from "@/lib/preferences";
import { useConnection, useStatus, useStatusStream } from "@/lib/status";
import { THEMES, useTheme } from "@/lib/theme";
import { NomarrMark } from "@/ui/NomarrMark";
import { Segmented } from "@/ui/Segmented";
import { Sheet } from "@/ui/Sheet";
import { Status } from "@/ui/Status";

import { describeActivity } from "./activity";
import { PlayerBar } from "./PlayerBar";

/** The six working areas as text tabs in the top bar; Settings is the gear beside them. */
function AreaTabs() {
  return (
    <nav aria-label="Areas" className="hidden items-stretch md:flex">
      {AREAS.filter((a) => a.key !== "settings").map(({ path, label }) => (
        <NavLink
          key={path}
          to={path}
          end={path === "/"}
          className={({ isActive }) =>
            cn(
              "relative flex items-center px-2.5 text-sm font-medium transition-colors duration-fast ease-enter hover:text-text lg:px-3.5",
              isActive
                ? "text-text after:absolute after:inset-x-2.5 after:bottom-0 after:h-0.5 after:rounded-full after:bg-accent after:animate-[fade-in_var(--motion-base)_var(--motion-ease-enter)] lg:after:inset-x-3.5"
                : "text-muted",
            )
          }
        >
          {label}
        </NavLink>
      ))}
    </nav>
  );
}

/** All seven areas, for the phone menu. */
function MenuItems({ onNavigate }: { onNavigate: () => void }) {
  return (
    <nav aria-label="Areas" className="flex flex-col gap-1">
      {AREAS.map(({ path, label, icon: Icon }) => (
        <NavLink
          key={path}
          to={path}
          end={path === "/"}
          onClick={onNavigate}
          className={({ isActive }) =>
            cn(
              "flex items-center gap-3 rounded-lg px-3 py-2 text-sm text-muted hover:bg-raised hover:text-text",
              isActive && "bg-raised font-semibold text-text",
            )
          }
        >
          <Icon className="size-4" />
          {label}
        </NavLink>
      ))}
    </nav>
  );
}

function Brand() {
  return (
    <NavLink to="/" className="flex shrink-0 items-center gap-2 rounded-lg text-lg font-semibold tracking-tight">
      <NomarrMark className="size-7 text-accent" />
      <span className="md:max-lg:hidden">Nomarr</span>
    </NavLink>
  );
}

function ModeControl() {
  const prefs = usePreferences();
  return (
    <Segmented
      label="Mode"
      value={prefs.mode}
      options={["simple", "expert"] as const}
      labels={{ simple: "Simple", expert: "Expert" }}
      onChange={prefs.setMode}
    />
  );
}

function ThemeToggle() {
  // Per-device convenience, so it lives in the browser rather than with the account.
  // Cycles through the themes in lib/theme.ts.
  const [theme, setTheme] = useTheme();
  const index = THEMES.findIndex((t) => t.id === theme);
  const next = THEMES[(index + 1) % THEMES.length];
  return (
    <button
      type="button"
      onClick={() => setTheme(next.id)}
      className="grid size-10 place-items-center rounded-lg text-muted hover:bg-raised hover:text-text"
      aria-label={`Use ${next.label.toLowerCase()} theme`}
    >
      {theme === "light" ? <Moon className="size-4" /> : <Sun className="size-4" />}
    </button>
  );
}

/**
 * What Nomarr is doing now (or, when idle, whether the live stream is up), linking to Pipeline.
 * Below xl only the dot shows; the words stay for screen readers.
 */
function ActivityLine() {
  const connection = useConnection();
  const snapshot = useStatus();
  const libraries = useLibraries();
  const activity = connection === "live" ? describeActivity(libraries.data, snapshot) : null;
  const text =
    activity ??
    (connection === "live"
      ? "Live"
      : connection === "reconnecting"
        ? "Reconnecting: status may be out of date"
        : "Connecting");
  return (
    <NavLink
      to="/pipeline"
      title={text}
      className="inline-flex min-w-0 items-center gap-2 rounded-lg px-1 py-2 text-xs text-muted hover:text-text"
    >
      <span
        aria-hidden="true"
        className={cn(
          "size-2 shrink-0 rounded-full",
          connection === "live" && (activity ? "bg-accent" : "bg-calm"),
          connection === "reconnecting" && "bg-alert",
          connection === "connecting" && "bg-edge",
        )}
      />
      <span role="status" aria-live="polite" className="sr-only max-w-72 truncate tabular-nums xl:not-sr-only">
        {text}
      </span>
    </NavLink>
  );
}

/** App frame: one top bar (areas, activity, mode, theme, Settings), the page, and the live status stream. */
export function Shell() {
  useStatusStream();
  const player = usePlayer();
  const [menuOpen, setMenuOpen] = useState(false);
  return (
    <div className="flex min-h-full flex-col">
      <a
        href="#content"
        className="sr-only z-50 rounded-lg bg-surface px-3 py-2 text-sm focus:not-sr-only focus:fixed focus:left-2 focus:top-2"
      >
        Skip to content
      </a>
      <header className="sticky top-0 z-10 flex h-14 items-stretch gap-2 bg-surface px-4 md:gap-4 md:px-6">
        <div className="flex shrink-0 items-center">
          <Brand />
        </div>
        <AreaTabs />
        <div className="ml-auto flex min-w-0 items-center gap-1 md:gap-3">
          <ActivityLine />
          <div className="max-md:hidden">
            <ModeControl />
          </div>
          <ThemeToggle />
          <NavLink
            to="/settings"
            aria-label="Settings"
            title="Settings"
            className={({ isActive }) =>
              cn(
                "grid size-10 place-items-center rounded-lg hover:bg-raised hover:text-text max-md:hidden",
                isActive ? "bg-raised text-text" : "text-muted",
              )
            }
          >
            <SettingsIcon className="size-4" />
          </NavLink>
          <Sheet
            open={menuOpen}
            onOpenChange={setMenuOpen}
            side="left"
            title="Menu"
            trigger={
              <button
                type="button"
                className="grid size-10 place-items-center rounded-lg text-muted hover:bg-raised md:hidden"
                aria-label="Open menu"
              >
                <Menu className="size-5" />
              </button>
            }
          >
            <div className="flex flex-col gap-6">
              <MenuItems onNavigate={() => setMenuOpen(false)} />
              <ModeControl />
            </div>
          </Sheet>
        </div>
      </header>
      <main
        id="content"
        tabIndex={-1}
        className={cn(
          "mx-auto w-full max-w-7xl flex-1 px-4 py-6 outline-none md:px-8 md:py-8",
          player.song && "pb-24 md:pb-24",
        )}
      >
        <Suspense
          fallback={
            <div className="p-8">
              <Status kind="loading">Loading…</Status>
            </div>
          }
        >
          <Outlet />
        </Suspense>
      </main>
      <PlayerBar />
    </div>
  );
}
