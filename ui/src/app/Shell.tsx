import { FlaskConical, Home, ListMusic, Menu, Moon, Settings, Sun, Tags, Telescope, Workflow } from "lucide-react";
import { Dialog } from "radix-ui";
import { Suspense, useEffect, useState } from "react";
import { NavLink, Outlet } from "react-router";

import { cn } from "@/lib/cn";
import { usePlayer } from "@/lib/player";
import { useStatusStream } from "@/lib/status";
import { ModeSwitch } from "@/ui/ModeSwitch";
import { NomarrMark } from "@/ui/NomarrMark";

import { PlayerBar } from "./PlayerBar";

export const AREAS = [
  { path: "/", label: "Home", icon: Home, blurb: "What's happening, and what to do next" },
  { path: "/pipeline", label: "Pipeline", icon: Workflow, blurb: "Libraries, scans, analysis, tag writing" },
  { path: "/explore", label: "Explore", icon: Telescope, blurb: "Browse, search, find similar tracks" },
  { path: "/playlists", label: "Playlists", icon: ListMusic, blurb: "Smart and personal playlists, imports" },
  { path: "/curate", label: "Curate", icon: Tags, blurb: "Check genres by sound; rename, merge and edit tags" },
  { path: "/research", label: "Research", icon: FlaskConical, blurb: "How the models and calibration work" },
  { path: "/settings", label: "Settings", icon: Settings, blurb: "Configuration and maintenance" },
] as const;

function NavItems({ onNavigate }: { onNavigate?: () => void }) {
  return (
    <nav className="flex flex-col gap-1">
      {AREAS.map(({ path, label, icon: Icon }) => (
        <NavLink
          key={path}
          to={path}
          end={path === "/"}
          onClick={onNavigate}
          className={({ isActive }) =>
            cn(
              "flex items-center gap-3 rounded-lg px-3 py-2 text-sm text-muted hover:bg-raised hover:text-text",
              isActive && "bg-raised text-text",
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

function Brand({ compact = false }: { compact?: boolean }) {
  // The sidebar and drawer carry the mark at full size; the mobile top bar has
  // a single row of controls, so it gets the compact lockup.
  return compact ? (
    <div className="flex items-center gap-2 text-lg font-semibold tracking-tight">
      <NomarrMark className="size-7 text-accent" />
      Nomarr
    </div>
  ) : (
    <div className="flex items-center gap-3 px-2 pb-1 text-xl font-semibold tracking-tight">
      <NomarrMark className="size-10 shrink-0 text-accent" />
      Nomarr
    </div>
  );
}

function ThemeToggle() {
  // Per-device convenience, so it lives in the browser rather than with the account.
  const [light, setLight] = useState(() => localStorage.getItem("nomarr_theme") === "light");
  useEffect(() => {
    document.documentElement.dataset.theme = light ? "light" : "dark";
    try {
      localStorage.setItem("nomarr_theme", light ? "light" : "dark");
    } catch {
      /* storage unavailable: theme just isn't remembered */
    }
  }, [light]);
  return (
    <button
      type="button"
      onClick={() => setLight(!light)}
      className="rounded-lg p-2 text-muted hover:bg-raised hover:text-text"
      aria-label={light ? "Use dark theme" : "Use light theme"}
    >
      {light ? <Moon className="size-4" /> : <Sun className="size-4" />}
    </button>
  );
}

/** App frame: navigation, header controls, and the live status stream. */
export function Shell() {
  useStatusStream();
  const player = usePlayer();
  const [menuOpen, setMenuOpen] = useState(false);
  return (
    <div className="flex min-h-full">
      <aside className="sticky top-0 hidden h-screen w-56 shrink-0 flex-col gap-6 border-r border-line bg-surface px-3 py-5 md:flex">
        <Brand />
        <NavItems />
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-10 flex items-center justify-between gap-3 border-b border-line bg-bg/90 px-4 py-3 backdrop-blur md:px-8">
          <Dialog.Root open={menuOpen} onOpenChange={setMenuOpen}>
            <Dialog.Trigger className="rounded-lg p-2 text-muted hover:bg-raised md:hidden" aria-label="Open menu">
              <Menu className="size-5" />
            </Dialog.Trigger>
            <Dialog.Portal>
              <Dialog.Overlay className="fixed inset-0 z-40 bg-black/50" />
              <Dialog.Content className="fixed inset-y-0 left-0 z-50 flex w-64 flex-col gap-6 bg-surface px-3 py-5">
                <Dialog.Title asChild>
                  <div>
                    <Brand />
                  </div>
                </Dialog.Title>
                <NavItems onNavigate={() => setMenuOpen(false)} />
              </Dialog.Content>
            </Dialog.Portal>
          </Dialog.Root>
          <div className="md:hidden">
            <Brand compact />
          </div>
          <div className="ml-auto flex items-center gap-2">
            <ModeSwitch />
            <ThemeToggle />
          </div>
        </header>
        <main
          className={cn("mx-auto w-full max-w-5xl flex-1 px-4 py-6 md:px-8 md:py-8", player.song && "pb-24 md:pb-24")}
        >
          <Suspense fallback={<div className="p-8 text-sm text-faint">Loading…</div>}>
            <Outlet />
          </Suspense>
        </main>
        <PlayerBar />
      </div>
    </div>
  );
}
