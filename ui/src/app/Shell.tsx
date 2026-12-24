import { Moon, Settings as SettingsIcon, Sun } from "lucide-react";
import { Suspense } from "react";
import { NavLink, Outlet } from "react-router";

import { AREAS } from "@/copy/areas";
import { homeHeadline } from "@/copy/pipeline";
import { cn } from "@/lib/cn";
import { usePlayer } from "@/lib/player";
import { useLibraries } from "@/lib/libraries";
import { usePipeline } from "@/lib/pipeline";
import { useConnection, useStatus, useStatusStream } from "@/lib/status";
import { THEMES, useTheme } from "@/lib/theme";
import { NomarrMark } from "@/ui/NomarrMark";
import { ModeControl } from "@/ui/ModeControl";
import { Status } from "@/ui/Status";

import { describeActivity, needsText } from "./activity";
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

/**
 * The phone's bottom bar: the five areas with an icon each (Settings and the mode switch stay in the top bar).
 * It sits at the very bottom; the player bar rides above it and the page leaves room for both.
 */
function BottomBar() {
  return (
    <nav
      aria-label="Areas"
      className="fixed inset-x-0 bottom-0 z-30 flex bg-surface pb-[env(safe-area-inset-bottom)] shadow-player md:hidden"
    >
      {AREAS.filter((a) => a.key !== "settings").map(({ path, label, icon: Icon }) => (
        <NavLink
          key={path}
          to={path}
          end={path === "/"}
          className={({ isActive }) =>
            cn(
              "flex min-h-16 flex-1 flex-col items-center justify-center gap-1 text-xs font-medium",
              isActive ? "text-accent" : "text-muted hover:text-text",
            )
          }
        >
          <Icon aria-hidden="true" className="size-5" />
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
      <span className="max-sm:hidden md:max-lg:hidden">Nomarr</span>
    </NavLink>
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
 * What Nomarr is doing now, or that something needs you, or that all is well; it links to Home, where the
 * pipeline is. Between md and xl the area tabs need the room, so there only the dot shows and the words stay for
 * screen readers.
 */
function ActivityLine() {
  const connection = useConnection();
  const snapshot = useStatus();
  const libraries = useLibraries();
  const { attention, busyStep, unscanned } = usePipeline();
  // The live description has counts per library; steps it does not know (Prepare search) are named as Home names them.
  const busy =
    connection === "live"
      ? (describeActivity(libraries.data, snapshot) ?? (busyStep ? homeHeadline.working[busyStep.key] : null))
      : null;
  const needs = attention.length;
  const text = busy
    ? busy
    : connection === "live"
      ? libraries.data?.length === 0
        ? "No library yet"
        : needs > 0
          ? needsText(needs)
          : unscanned.length > 0
            ? "Music not read yet"
            : "Up to date"
      : connection === "reconnecting"
        ? "Reconnecting: status may be out of date"
        : "Connecting";
  return (
    <NavLink
      to="/"
      end
      title={text}
      className="inline-flex min-w-0 items-center gap-2 rounded-lg px-1 py-2 text-xs text-muted hover:text-text"
    >
      <span
        aria-hidden="true"
        className={cn(
          "size-2 shrink-0 rounded-full",
          connection === "live" &&
            (busy
              ? "bg-accent"
              : needs > 0
                ? "bg-alert"
                : libraries.data?.length === 0 || unscanned.length > 0
                  ? "bg-edge"
                  : "bg-calm"),
          connection === "reconnecting" && "bg-alert",
          connection === "connecting" && "bg-edge",
        )}
      />
      <span
        role="status"
        aria-live="polite"
        className="max-w-72 tabular-nums max-md:line-clamp-2 max-md:leading-tight md:max-xl:sr-only xl:truncate"
      >
        {text}
      </span>
    </NavLink>
  );
}

/** App frame: one top bar (areas on desktop, activity, mode, theme, Settings), the phone's bottom bar, the page, and the live status stream. */
export function Shell() {
  useStatusStream();
  const player = usePlayer();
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
          <ModeControl />
          <ThemeToggle />
          <NavLink
            to="/settings"
            aria-label="Settings"
            title="Settings"
            className={({ isActive }) =>
              cn(
                "grid size-10 place-items-center rounded-lg hover:bg-raised hover:text-text",
                isActive ? "bg-raised text-text" : "text-muted",
              )
            }
          >
            <SettingsIcon className="size-4" />
          </NavLink>
        </div>
      </header>
      <main
        id="content"
        tabIndex={-1}
        className={cn(
          "mx-auto w-full max-w-7xl flex-1 px-4 py-6 outline-none md:px-8 md:py-8",
          // Room under the content for the phone's bottom bar, and for the player bar riding above it.
          "max-md:pb-[calc(6rem+env(safe-area-inset-bottom))]",
          player.song && "pb-24 max-md:pb-[calc(10rem+env(safe-area-inset-bottom))]",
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
      <BottomBar />
    </div>
  );
}
